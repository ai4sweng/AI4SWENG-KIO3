from src.core.schemas import UseCasesType
from src.features.requirement.models import Requirement
from src.features.requirement.prompts import build_prompt
from src.services.interfaces import ILLM


class GenerateRequirementsHandler:
    def __init__(self, llm: ILLM) -> None:
        self.llm = llm

    async def handle(
        self,
        text: str,
        *,
        domain: UseCasesType,
        context: dict | None = None,
    ) -> list[Requirement]:
        prompt_context = {"text": text, **(context or {})}
        # TODO. There should be previous verification that checks... \
        # ... the context is valid for the prompt use case
        prompt = build_prompt(domain, prompt_context)
        llm_response = await self.llm.generate(prompt)

        requirements = [
            Requirement(text=line.strip())
            for line in llm_response.splitlines()
            if line.strip()
        ]

        return requirements
