from loguru import logger

from src.core import tracing
from src.features.nf_requirement import prompts, structured_output
from src.features.nf_requirement.models import NFRequirement
from src.services.interfaces import ILLM, INFRequirementRepository


class GenerateNFRequirementsHandler:
    def __init__(
        self, llm: ILLM, nf_requirement_repo: INFRequirementRepository
    ) -> None:
        self.llm = llm
        self.nf_requirement_repo = nf_requirement_repo

    async def handle(
        self,
        text: str,
    ) -> list[NFRequirement]:
        prompt = prompts.render(prompts.TEMPLATES["base"], user_input=text)
        llm_response = await self.llm.generate_structured(
            prompt, structured_output.GeneratedNFRequirements
        )
        logger.debug("nf requirements rationale: {}", llm_response.rationale)
        tracing.emit("nfr_rationale", rationale=llm_response.rationale)

        nf_requirements = [
            NFRequirement(text=req.strip())
            for req in llm_response.nf_requirements
            if req.strip()
        ]

        return await self.nf_requirement_repo.save(nf_requirements)
