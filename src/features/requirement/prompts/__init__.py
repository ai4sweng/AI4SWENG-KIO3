from pathlib import Path

from src.core.prompts import get_prompt_render
from src.core.schemas import UseCasesType

BASE_PROMPT = "base_prompt.md"
FPGA_PROMPT = "fpga_prompt.md"
REFINE_PROMPT = "refine_prompt.md"
ACCEPTANCE_CRITERIA_PROMPT = "acceptance_criteria_prompt.md"

render = get_prompt_render(Path(__file__).parent)

TEMPLATES: dict[UseCasesType, str] = {
    "base": BASE_PROMPT,
    "fpga": FPGA_PROMPT,
}
