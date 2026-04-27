import json

# from src.features.requirement.models import Requirement
from src.features.requirement.prompts import build_prompt
from src.features.requirement.schemas import RequirementBase
from src.services.interfaces import ILLM


class GenerateRequirementsHandler:
    def __init__(self, llm: ILLM) -> None:
        self.llm = llm
        # self.requirement_repo = requirement_repo

    async def handle(
        self,
        text: str,
        domain: str = "base",
        context: dict | None = None,
    ) -> list[RequirementBase]:
        prompt_context = {"text": text, **(context or {})}
        prompt = build_prompt(domain, prompt_context)
        llm_response = await self.llm.generate(prompt)

        requirements = [
            RequirementBase(text=line.strip())
            for line in llm_response.splitlines()
            if line.strip()
        ]
        # requirements = await self.requirement_repo.save(requirements)

        return requirements
