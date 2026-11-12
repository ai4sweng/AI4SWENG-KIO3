import json
from collections.abc import Sequence
from dataclasses import asdict
from pathlib import Path
from time import perf_counter
from uuid import uuid4

import openai
from loguru import logger
from pydantic import ValidationError

from src.core.exceptions.base import (
    KioException,
    ServiceUnavailableException,
    ValidationException,
)
from src.features.wireframe.domain_models.judgement import WireframeJudgement
from src.features.wireframe.domain_models.validation import WireframeValidationIssue
from src.features.wireframe.models import Wireframe
from src.features.wireframe.schemas import RequirementIn, UserStoryIn
from src.features.wireframe.services.functional_refinement import (
    refine_functionally_until_improved,
    select_required_findings,
)
from src.features.wireframe.services.integrity_refinement import (
    validate_and_refine_skeleton_integrity,
)
from src.features.wireframe.services.judgement import judge_skeleton
from src.features.wireframe.services.layout import build_flow_diagram
from src.features.wireframe.services.rendering import render_png
from src.features.wireframe.services.retrieval import retrieve
from src.features.wireframe.services.setup import (
    load_knowledge_base,
    prepare_requirements,
    prepare_user_stories,
    serialize_requirements,
    serialize_user_stories,
)
from src.features.wireframe.services.skeleton import generate_skeleton
from src.features.wireframe.structured_output import WireframeSkeletonSpec
from src.services.interfaces import ILLM, IWireframeRepository

FEATURE_ROOT = Path(__file__).resolve().parents[1]
UIKB_DIR = FEATURE_ROOT / "data" / "uikb"


class GenerateWireframesHandler:
    def __init__(self, llm: ILLM, wireframe_repo: IWireframeRepository) -> None:
        """Initialize generation with the LLM used by every pipeline stage."""
        self.llm = llm
        self.wireframe_repo = wireframe_repo

    async def handle(
        self,
        requirements: Sequence[RequirementIn],
        user_stories: Sequence[UserStoryIn],
    ) -> Wireframe:
        """Generate, validate, refine, judge, and save one wireframe skeleton.

        Only the first of the two stages exists so far: the skeleton (screens,
        navigation flows and trace links). The screen detail stage will take the
        accepted skeleton from here.
        """
        run_id = str(uuid4())
        run_started = perf_counter()
        logger.info(
            "Run {} started: {} requirements, {} user stories",
            run_id,
            len(requirements),
            len(user_stories),
        )

        # -------------------------
        # Preparation: validate the input against the domain models and retrieve
        # the relevant UI knowledge
        # -------------------------
        try:
            formal_requirements = prepare_requirements(requirements)
            formal_user_stories = prepare_user_stories(user_stories)
        except ValidationError as exc:
            raise ValidationException(
                message="Invalid requirements or user stories for wireframe generation!",
                details={"errors": exc.errors(include_url=False)},
            ) from exc

        uikb_entries = load_knowledge_base(UIKB_DIR)
        hits = retrieve(formal_requirements, uikb_entries)

        # =========================
        # Stage 1: Skeleton
        # =========================

        # -------------------------
        # 1.a Generation
        # -------------------------
        # The only LLM call whose failure ends the run: every later step keeps the
        # best result so far when its own call fails.
        logger.info("Run {} - 1.a generation started", run_id)
        step_started = perf_counter()
        try:
            skeleton = await generate_skeleton(
                self.llm,
                formal_requirements,
                formal_user_stories,
                hits,
            )
        except openai.APIError as exc:
            # Every litellm error derives from it: connection, timeout, rate limit,
            # provider errors, and a rejected key or model.
            raise ServiceUnavailableException(
                message="The LLM provider could not generate the wireframe skeleton.",
                details={"provider_error": type(exc).__name__, "message": str(exc)},
            ) from exc
        except ValidationError as exc:
            raise KioException(
                message=(
                    "The LLM returned a wireframe skeleton that does not match "
                    "the schema."
                ),
                details={"errors": exc.errors(include_url=False)},
            ) from exc
        logger.info(
            "Run {} - 1.a generation done in {:.0f} s: {} screens, {} flows, "
            "{} trace links",
            run_id,
            _seconds_since(step_started),
            len(skeleton.screens),
            len(skeleton.flows),
            len(skeleton.trace_links),
        )

        # -------------------------
        # 1.b Integrity validation and bounded structural repair
        # -------------------------
        logger.info("Run {} - 1.b integrity validation and repair started", run_id)
        step_started = perf_counter()
        skeleton, issues = await validate_and_refine_skeleton_integrity(
            self.llm,
            skeleton,
            formal_requirements,
            formal_user_stories,
        )
        logger.info(
            "Run {} - 1.b integrity done in {:.0f} s: {} errors, {} warnings",
            run_id,
            _seconds_since(step_started),
            _count(issues, "error"),
            _count(issues, "warning"),
        )

        # -------------------------
        # 1.c Judgement and functional refinement of the necessary findings
        # -------------------------
        judgement: WireframeJudgement | None = None
        if _count(issues, "error"):
            logger.info("Run {} - 1.c skipped: structural errors remain", run_id)
        else:
            logger.info("Run {} - 1.c judgement started", run_id)
            step_started = perf_counter()
            try:
                judgement = await judge_skeleton(
                    self.llm,
                    skeleton,
                    formal_requirements,
                    formal_user_stories,
                )
            except Exception as exc:
                logger.warning("Wireframe judgement failed: {}", exc)
            else:
                logger.info(
                    "Run {} - 1.c judgement done in {:.0f} s: {} findings, "
                    "{} necessary",
                    run_id,
                    _seconds_since(step_started),
                    len(judgement.findings),
                    len(select_required_findings(judgement)),
                )

        # Refinement acts on the judgement, so it runs only when one exists, and its
        # own failure is reported as itself rather than discarding that judgement.
        if judgement is not None and select_required_findings(judgement):
            logger.info("Run {} - 1.c functional refinement started", run_id)
            step_started = perf_counter()
            try:
                skeleton, issues, judgement = await refine_functionally_until_improved(
                    self.llm,
                    skeleton,
                    issues,
                    judgement,
                    formal_requirements,
                    formal_user_stories,
                )
            except Exception as exc:
                logger.warning("Wireframe functional refinement failed: {}", exc)
            else:
                logger.info(
                    "Run {} - 1.c functional refinement done in {:.0f} s: "
                    "{} necessary findings left",
                    run_id,
                    _seconds_since(step_started),
                    len(select_required_findings(judgement)),
                )

        # =========================
        # Stage 2: Screen detail (not implemented yet)
        # =========================

        # -------------------------
        # Persistence: the accepted skeleton with what it was generated from
        # -------------------------
        wireframe = await self.wireframe_repo.save(
            Wireframe(
                run_id=run_id,
                input_requirements=serialize_requirements(formal_requirements),
                input_user_stories=serialize_user_stories(formal_user_stories),
                skeleton=skeleton.model_dump(mode="json"),
                validation_issues=[asdict(issue) for issue in issues],
                judgement=(
                    judgement.model_dump(mode="json") if judgement is not None else None
                ),
            )
        )

        _save_development_output(wireframe, skeleton)

        logger.info(
            "Run {} done in {:.0f} s: {} screens, {} flows, {} trace links, "
            "{} errors, {} warnings, judgement={}",
            run_id,
            _seconds_since(run_started),
            len(skeleton.screens),
            len(skeleton.flows),
            len(skeleton.trace_links),
            _count(issues, "error"),
            _count(issues, "warning"),
            "available" if judgement is not None else "unavailable",
        )
        return wireframe


def _seconds_since(started: float) -> float:
    """Seconds elapsed since a perf_counter reading."""
    return perf_counter() - started


def _count(issues: Sequence[WireframeValidationIssue], severity: str) -> int:
    """Number of validation issues of one severity."""
    return sum(issue.severity == severity for issue in issues)


# TEMPORARY. Development and validation aid, not the delivery mechanism: the final
# way of handing wireframes to clients is still to be decided. Each run writes its
# input, skeleton, result and flow diagram under DEVELOPMENT_OUTPUT_DIR/<run_id>/.
# `var/` is already ignored by git. To drop the feature, delete
# `_save_development_output`, its call site and this constant.
DEVELOPMENT_OUTPUT_DIR = Path("var") / "wireframes"


def _save_development_output(
    wireframe: Wireframe,
    skeleton: WireframeSkeletonSpec,
) -> None:
    """Write one run to disk for offline inspection. Must never affect the run."""
    try:
        target = DEVELOPMENT_OUTPUT_DIR / wireframe.run_id
        target.mkdir(parents=True, exist_ok=True)

        _write_json(
            target / "input.json",
            {
                "requirements": wireframe.input_requirements,
                "user_stories": wireframe.input_user_stories,
            },
        )
        _write_json(target / "skeleton.json", wireframe.skeleton)
        _write_json(
            target / "result.json",
            {
                "run_id": wireframe.run_id,
                "issues": wireframe.validation_issues,
                "judgement": wireframe.judgement,
            },
        )
        (target / "flow.png").write_bytes(_render_flow_png(skeleton))
    except Exception as exc:
        logger.warning("Development output could not be written: {}", exc)


def _render_flow_png(skeleton: WireframeSkeletonSpec) -> bytes:
    """Render the deterministic flow diagram of a skeleton."""
    return render_png(build_flow_diagram(skeleton))


def _write_json(path: Path, payload: object) -> None:
    """Write one indented JSON document."""
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
