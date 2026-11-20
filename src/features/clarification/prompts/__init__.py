from pathlib import Path

from src.core.prompts import get_prompt_render

ANALYZE_PROMPT = "analyze_prompt.md"
render = get_prompt_render(Path(__file__).parent)
