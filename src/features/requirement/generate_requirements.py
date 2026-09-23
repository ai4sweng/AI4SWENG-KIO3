from src.core.schemas import UseCasesType
from src.features.requirement import prompts, structured_output
from src.features.requirement.models import Requirement
from src.services.interfaces import ILLM, IRequirementRepository


class GenerateRequirementsHandler:
    def __init__(self, llm: ILLM, requirement_repo: IRequirementRepository) -> None:
        self.llm = llm
        self.requirement_repo = requirement_repo

    async def handle(
        self,
        text: str,
        *,
        domain: UseCasesType,
        context: dict | None = None,
    ) -> list[Requirement]:
        # TODO. There should be previous verification that checks... \
        # ... the context is valid for the prompt use case
        prompt = prompts.render(prompts.TEMPLATES[domain], text=text, **(context or {}))
        llm_response = await self.llm.generate_structured(
            prompt, structured_output.GeneratedRequirements
        )

        requirements = [
            Requirement(**req.model_dump(), text=req.description, extra={})
            for req in llm_response.requirements
        ]

        return await self.requirement_repo.save(requirements)
