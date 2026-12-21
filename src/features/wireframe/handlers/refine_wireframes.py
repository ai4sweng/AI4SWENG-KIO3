"""Refinement of a run: from user feedback to a new run that points to it.

The handler rebuilds the domain models from the saved run, has the LLM apply the
feedback, validates the result and saves it as a new run.
"""

from collections.abc import Sequence
from dataclasses import asdict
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
from src.features.wireframe.domain_models.feedback import FeedbackRequest
from src.features.wireframe.domain_models.requirements import FormalRequirement
from src.features.wireframe.domain_models.user_stories import FormalUserStory
from src.features.wireframe.handlers.get_wireframe import GetWireframeHandler
from src.features.wireframe.models import Wireframe
from src.features.wireframe.services.integrity_validation import (
    validate_skeleton_integrity,
)
from src.features.wireframe.services.feedback_refinement import refine_from_feedback
from src.features.wireframe.structured_output import WireframeSkeletonSpec
from src.services.interfaces import ILLM, IWireframeRepository


class RefineWireframesHandler:
    """Applies user feedback to a saved run and saves the result as a new run."""

    def __init__(self, llm: ILLM, wireframe_repo: IWireframeRepository) -> None:
        """Initialize refinement with the LLM that revises the skeleton."""
        self.llm = llm
        self.wireframe_repo = wireframe_repo

    async def handle(self, run_id: str, feedback: str) -> Wireframe:
        """Revise a saved skeleton from user feedback and save it as a new run.

        The run that is refined is never modified: the result is a new run that
        points to it.
        """
        started = perf_counter()

        # -------------------------
        # Preparation: load the run and rebuild what it was generated from
        # -------------------------
        parent = await GetWireframeHandler(self.wireframe_repo).handle(run_id)

        skeleton = WireframeSkeletonSpec.model_validate(parent.skeleton)
        requirements = [
            FormalRequirement.model_validate(requirement)
            for requirement in parent.input_requirements
        ]
        user_stories = [
            FormalUserStory.model_validate(user_story)
            for user_story in parent.input_user_stories
        ]
        previous_requests = [
            FeedbackRequest.model_validate(request)
            for request in parent.feedback_requests or []
        ]
        logger.info(
            "Refinement of run {} started: {} earlier requests",
            run_id,
            len(previous_requests),
        )

        # -------------------------
        # Refinement: extract the requests and apply them in one call
        # -------------------------
        try:
            answer = await refine_from_feedback(
                self.llm,
                skeleton,
                feedback,
                previous_requests,
                requirements,
                user_stories,
            )
        except openai.APIError as exc:
            raise ServiceUnavailableException(
                message="The LLM provider could not refine the wireframe skeleton.",
                details={"provider_error": type(exc).__name__, "message": str(exc)},
            ) from exc
        except ValidationError as exc:
            raise KioException(
                message=(
                    "The LLM returned a wireframe refinement that does not match "
                    "the schema."
                ),
                details={"errors": exc.errors(include_url=False)},
            ) from exc

        # Feedback that asks for nothing, such as a plain approval.
        if not answer.requests:
            raise ValidationException(
                message="The feedback does not ask for any change to the wireframe.",
                details={"run_id": run_id},
            )

        # The model numbers the requests and its trace links cite those numbers,
        # so they are kept as they come. They must not repeat one another or an
        # earlier request, or a trace link would be ambiguous.
        new_requests = answer.requests
        _check_request_ids(previous_requests, new_requests)

        # A skeleton that already does everything asked gets no new version. The
        # requests say where it already does it.
        if answer.skeleton == skeleton:
            raise ValidationException(
                message="The wireframe already does what the feedback asks for.",
                details={
                    "run_id": run_id,
                    "feedback_requests": [
                        request.model_dump(mode="json") for request in new_requests
                    ],
                },
            )

        # -------------------------
        # Integrity validation, with the requests as inputs that trace links may
        # cite. Nothing is repaired or judged automatically yet: both steps only
        # know requirements and user stories, and would undo what the user asked
        # for.
        # -------------------------
        all_requests = [*previous_requests, *new_requests]
        issues = validate_skeleton_integrity(
            answer.skeleton,
            requirements,
            user_stories,
            feedback_request_ids=[request.id for request in all_requests],
        )

        # -------------------------
        # Persistence: a new run that points to the one it was refined from
        # -------------------------
        wireframe = await self.wireframe_repo.save(
            Wireframe(
                run_id=str(uuid4()),
                input_requirements=parent.input_requirements,
                input_user_stories=parent.input_user_stories,
                skeleton=answer.skeleton.model_dump(mode="json"),
                validation_issues=[asdict(issue) for issue in issues],
                judgement=None,
                parent_run_id=parent.run_id,
                feedback=feedback,
                feedback_requests=[
                    request.model_dump(mode="json") for request in all_requests
                ],
            )
        )

        logger.info(
            "Refinement of run {} done in {:.0f} s: new run {}, {} requests, "
            "{} screens, {} flows, {} errors, {} warnings",
            run_id,
            perf_counter() - started,
            wireframe.run_id,
            len(new_requests),
            len(answer.skeleton.screens),
            len(answer.skeleton.flows),
            sum(issue.severity == "error" for issue in issues),
            sum(issue.severity == "warning" for issue in issues),
        )
        return wireframe


def _check_request_ids(
    previous_requests: Sequence[FeedbackRequest],
    new_requests: Sequence[FeedbackRequest],
) -> None:
    """Fail when the new requests repeat an identifier, theirs or an earlier one."""
    new_ids = [request.id for request in new_requests]
    previous_ids = {request.id for request in previous_requests}
    if len(set(new_ids)) == len(new_ids) and not previous_ids & set(new_ids):
        expected = [
            f"FB-{number}"
            for number in range(
                len(previous_ids) + 1, len(previous_ids) + len(new_ids) + 1
            )
        ]
        if new_ids != expected:
            # Unexpected but harmless: the identifiers are still unique.
            logger.warning(
                "Feedback requests numbered {} instead of {}", new_ids, expected
            )
        return

    raise KioException(
        message="The LLM gave the same identifier to more than one feedback request.",
        details={
            "previous_request_ids": sorted(previous_ids),
            "new_request_ids": new_ids,
        },
    )
