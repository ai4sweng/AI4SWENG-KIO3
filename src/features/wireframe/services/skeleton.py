"""Generation of the first skeleton by the LLM (step 1 of the pipeline)."""

from collections.abc import Sequence

from src.services.interfaces import ILLM
from src.features.wireframe.domain_models.requirements import FormalRequirement
from src.features.wireframe.domain_models.retrieval import UIRetrievalHit
from src.features.wireframe.domain_models.user_stories import FormalUserStory
from src.features.wireframe.structured_output import WireframeSkeletonSpec
from src.features.wireframe.services.navigation import drop_redundant_flows
from src.features.wireframe.services.prompting import build_skeleton_prompt


async def generate_skeleton(
    llm: ILLM,
    requirements: Sequence[FormalRequirement],
    user_stories: Sequence[FormalUserStory],
    hits: Sequence[UIRetrievalHit],
) -> WireframeSkeletonSpec:
    """Build the initial prompt and generate one skeleton candidate."""
    prompt = build_skeleton_prompt(requirements, user_stories, hits)
    skeleton = await llm.generate_structured(prompt, WireframeSkeletonSpec)
    return drop_redundant_flows(skeleton)
