import asyncio

from src.features.wireframe.domain_models.judgement import (
    JudgementFinding,
    RequirementAssessment,
    UserStoryAssessment,
    WireframeJudgement,
)
from src.features.wireframe.domain_models.requirements import FormalRequirement
from src.features.wireframe.domain_models.user_stories import FormalUserStory
from src.features.wireframe.domain_models.wireframe import UIScreenBase
from src.features.wireframe.services import functional_refinement
from src.features.wireframe.services.prompting import build_functional_refinement_prompt
from src.features.wireframe.structured_output import WireframeSkeletonSpec
from tests.features.wireframe.factories import Shop, make_shop_skeleton


def make_context():
    screen = UIScreenBase(
        id="SCR-001",
        name="Project workspace",
        description="Project work area.",
        route="/projects/:id",
        purpose="workspace",
        section_id="SEC-1",
        is_public=True,
    )
    skeleton = WireframeSkeletonSpec(app_name="Test application", screens=[screen])
    requirements = [
        FormalRequirement(
            ref="REQ-001",
            title="Project settings",
            description="Managers configure project settings.",
        )
    ]
    user_stories = [FormalUserStory(id="US-001", text="Users work on projects.")]
    return skeleton, requirements, user_stories


def make_judgement(*, finding: JudgementFinding | None) -> WireframeJudgement:
    return WireframeJudgement(
        user_story_assessments=[
            UserStoryAssessment(
                user_story_id="US-001",
                status="covered",
                supporting_screen_ids=["SCR-001"],
                rationale="The workspace supports project work.",
            )
        ],
        requirement_assessments=[
            RequirementAssessment(
                requirement_id="REQ-001",
                status="missing" if finding else "covered",
                supporting_screen_ids=[] if finding else ["SCR-001"],
                gaps=["Project settings are not represented."] if finding else [],
                rationale=(
                    "Project settings are not represented."
                    if finding
                    else "The workspace supports project settings."
                ),
            )
        ],
        findings=[finding] if finding else [],
    )


def make_finding(strength: str = "necessary") -> JudgementFinding:
    return JudgementFinding(
        code="JFIND-001",
        severity="critical",
        message="Project settings are missing.",
        from_requirement_ids=["REQ-001"],
        recommendation="Add project settings management.",
        recommendation_strength=strength,
    )


def test_select_required_findings_excludes_optional_recommendations():
    necessary = make_finding()
    optional = make_finding("optional").model_copy(update={"code": "JFIND-002"})
    judgement = make_judgement(finding=necessary).model_copy(
        update={"findings": [necessary, optional]}
    )

    findings = functional_refinement.select_required_findings(judgement)

    assert findings == [necessary]


def test_functional_refinement_prompt_includes_only_selected_findings():
    skeleton, requirements, user_stories = make_context()
    necessary = make_finding()
    prompt = build_functional_refinement_prompt(
        skeleton,
        [necessary],
        requirements,
        user_stories,
    )

    assert "Project settings are missing." in prompt
    assert "Add project settings management." in prompt
    assert "Test application" in prompt
    assert "REQ-001" in prompt
    assert "US-001" in prompt
    assert "WireframeSkeletonSpec" in prompt


def test_functional_refinement_skips_optional_findings(monkeypatch):
    skeleton, requirements, user_stories = make_context()
    optional_judgement = make_judgement(finding=make_finding("optional"))

    async def refine_candidate(*_args):
        raise AssertionError("Optional findings must not trigger functional refinement")

    monkeypatch.setattr(
        functional_refinement, "refine_from_judgement", refine_candidate
    )

    refined_skeleton, issues, judgement = asyncio.run(
        functional_refinement.refine_functionally_until_improved(
            object(),
            skeleton,
            [],
            optional_judgement,
            requirements,
            user_stories,
        )
    )

    assert refined_skeleton == skeleton
    assert issues == []
    assert judgement == optional_judgement


def test_judgement_score_prioritizes_critical_findings():
    critical_judgement = make_judgement(finding=make_finding())
    warning_judgement = make_judgement(
        finding=make_finding("necessary").model_copy(update={"severity": "warning"})
    )

    assert functional_refinement.judgement_score(
        warning_judgement
    ) < functional_refinement.judgement_score(critical_judgement)


def test_functional_refinement_accepts_an_improved_candidate(monkeypatch):
    skeleton, requirements, user_stories = make_context()
    initial_judgement = make_judgement(finding=make_finding())
    improved_judgement = make_judgement(finding=None)
    candidate = skeleton.model_copy(
        update={"description": "Refined settings workspace."}
    )
    prompts: list[str] = []

    async def refine_candidate(_llm, prompt):
        prompts.append(prompt)
        return candidate

    async def validate_candidate(_llm, candidate_skeleton, *_args):
        return candidate_skeleton, []

    async def judge_candidate(_llm, *_args):
        return improved_judgement

    monkeypatch.setattr(
        functional_refinement, "refine_from_judgement", refine_candidate
    )
    monkeypatch.setattr(
        functional_refinement,
        "validate_and_refine_skeleton_integrity",
        validate_candidate,
    )
    monkeypatch.setattr(functional_refinement, "judge_skeleton", judge_candidate)

    result = asyncio.run(
        functional_refinement.refine_functionally_until_improved(
            object(),
            skeleton,
            [],
            initial_judgement,
            requirements,
            user_stories,
        )
    )

    refined_skeleton, issues, judgement = result
    assert refined_skeleton == candidate
    assert issues == []
    assert judgement == improved_judgement
    assert len(prompts) == 1


def test_functional_refinement_retries_after_a_non_improving_candidate(monkeypatch):
    skeleton, requirements, user_stories = make_context()
    initial_judgement = make_judgement(finding=make_finding())
    improved_judgement = make_judgement(finding=None)
    first_candidate = skeleton.model_copy(update={"description": "First candidate."})
    second_candidate = skeleton.model_copy(update={"description": "Second candidate."})
    candidates = [first_candidate, second_candidate]
    judgements = [initial_judgement, improved_judgement]

    async def refine_candidate(*_args):
        return candidates.pop(0)

    async def validate_candidate(_llm, candidate_skeleton, *_args):
        return candidate_skeleton, []

    async def judge_candidate(*_args):
        return judgements.pop(0)

    monkeypatch.setattr(
        functional_refinement, "refine_from_judgement", refine_candidate
    )
    monkeypatch.setattr(
        functional_refinement,
        "validate_and_refine_skeleton_integrity",
        validate_candidate,
    )
    monkeypatch.setattr(functional_refinement, "judge_skeleton", judge_candidate)

    refined_skeleton, issues, judgement = asyncio.run(
        functional_refinement.refine_functionally_until_improved(
            object(),
            skeleton,
            [],
            initial_judgement,
            requirements,
            user_stories,
        )
    )

    assert candidates == []
    assert refined_skeleton == second_candidate
    assert issues == []
    assert judgement == improved_judgement


def test_functional_refinement_retries_after_a_provider_failure(monkeypatch):
    skeleton, requirements, user_stories = make_context()
    initial_judgement = make_judgement(finding=make_finding())
    improved_judgement = make_judgement(finding=None)
    attempts = 0

    async def refine_candidate(*_args):
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            raise RuntimeError("provider unavailable")
        return skeleton

    async def validate_candidate(_llm, candidate_skeleton, *_args):
        return candidate_skeleton, []

    async def judge_candidate(*_args):
        return improved_judgement

    monkeypatch.setattr(
        functional_refinement, "refine_from_judgement", refine_candidate
    )
    monkeypatch.setattr(
        functional_refinement,
        "validate_and_refine_skeleton_integrity",
        validate_candidate,
    )
    monkeypatch.setattr(functional_refinement, "judge_skeleton", judge_candidate)

    _refined_skeleton, _issues, judgement = asyncio.run(
        functional_refinement.refine_functionally_until_improved(
            object(),
            skeleton,
            [],
            initial_judgement,
            requirements,
            user_stories,
        )
    )

    assert attempts == 2
    assert judgement == improved_judgement


def test_the_refinement_sees_the_navigation_the_judge_counted():
    prompt = build_functional_refinement_prompt(make_shop_skeleton(), [], [], [])

    assert "# Derived Navigation" in prompt
    assert f"goes through {Shop.SIGN_IN} and then on to the requested screen" in prompt
