from pathlib import Path
from typing import Literal

from src.core.prompts import get_prompt_render

ACCEPTANCE_CRITERIA_PROMPT = "acceptance_criteria_prompt.md"
REFINE_USER_STORIES_PROMPT = "refine_user_stories_prompt.md"

render = get_prompt_render(Path(__file__).parent)

# TODO Now this Literal has little sense, but was thought to...\
# ... be useful for future templates and have a better type hinting.
TEMPLATES: dict[Literal["acceptance_criteria", "refine_user_stories"], str] = {
    "acceptance_criteria": ACCEPTANCE_CRITERIA_PROMPT,
    "refine_user_stories": REFINE_USER_STORIES_PROMPT,
}
