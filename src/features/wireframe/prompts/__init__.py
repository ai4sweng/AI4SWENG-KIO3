"""The prompt templates of the pipeline, and the function that renders them."""

from pathlib import Path
from typing import Literal

from src.core.prompts import get_prompt_render

SKELETON_GENERATION_PROMPT = "wireframe_skeleton_prompt.md"
SKELETON_REPAIR_PROMPT = "wireframe_skeleton_repair_prompt.md"
SKELETON_JUDGEMENT_PROMPT = "wireframe_skeleton_judgement_prompt.md"
SKELETON_JUDGEMENT_CORRECTION_PROMPT = (
    "wireframe_skeleton_judgement_correction_prompt.md"
)
SKELETON_FUNCTIONAL_REFINEMENT_PROMPT = (
    "wireframe_skeleton_functional_refinement_prompt.md"
)
SKELETON_FEEDBACK_REFINEMENT_PROMPT = "wireframe_skeleton_feedback_refinement_prompt.md"

render = get_prompt_render(Path(__file__).parent)

TemplateName = Literal[
    "skeleton_generation",
    "skeleton_repair",
    "skeleton_judgement",
    "skeleton_judgement_correction",
    "skeleton_functional_refinement",
    "skeleton_feedback_refinement",
]

TEMPLATES: dict[TemplateName, str] = {
    "skeleton_generation": SKELETON_GENERATION_PROMPT,
    "skeleton_repair": SKELETON_REPAIR_PROMPT,
    "skeleton_judgement": SKELETON_JUDGEMENT_PROMPT,
    "skeleton_judgement_correction": SKELETON_JUDGEMENT_CORRECTION_PROMPT,
    "skeleton_functional_refinement": SKELETON_FUNCTIONAL_REFINEMENT_PROMPT,
    "skeleton_feedback_refinement": SKELETON_FEEDBACK_REFINEMENT_PROMPT,
}
