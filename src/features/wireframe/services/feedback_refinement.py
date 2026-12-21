"""Refinement from user feedback: the LLM extracts the requests and applies them."""

from collections.abc import Sequence

from src.features.wireframe.domain_models.feedback import FeedbackRequest
from src.features.wireframe.domain_models.requirements import FormalRequirement
from src.features.wireframe.domain_models.user_stories import FormalUserStory
from src.features.wireframe.services.navigation import drop_redundant_flows
from src.features.wireframe.services.prompting import build_feedback_refinement_prompt
from src.features.wireframe.structured_output import (
    WireframeFeedbackRefinement,
    WireframeSkeletonSpec,
)
from src.services.interfaces import ILLM


async def refine_from_feedback(
    llm: ILLM,
    skeleton: WireframeSkeletonSpec,
    feedback: str,
    previous_requests: Sequence[FeedbackRequest],
    requirements: Sequence[FormalRequirement],
    user_stories: Sequence[FormalUserStory],
) -> WireframeFeedbackRefinement:
    """Extract the requests in the feedback and get the skeleton that applies them."""
    prompt = build_feedback_refinement_prompt(
        skeleton, feedback, previous_requests, requirements, user_stories
    )
    refinement = await llm.generate_structured(prompt, WireframeFeedbackRefinement)
    return refinement.model_copy(
        update={"skeleton": drop_redundant_flows(refinement.skeleton)}
    )
