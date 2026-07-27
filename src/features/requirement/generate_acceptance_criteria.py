from loguru import logger

from src.features.requirement import prompts, structured_output
from src.features.requirement.models import Requirement
from src.services.interfaces import ILLM, IRequirementRepository


class GenerateAcceptanceCriteriaHandler:
    """Derives acceptance criteria for an existing functional requirement."""

    def __init__(self, llm: ILLM, requirement_repo: IRequirementRepository) -> None:
        self.llm = llm
        self.requirement_repo = requirement_repo

    async def handle(
        self,
        requirement: Requirement,
        context: dict | None = None,
    ) -> Requirement | None:
        prompt = prompts.render(
            prompts.ACCEPTANCE_CRITERIA_PROMPT,
            requirement=requirement.text,
            **(context or {}),
        )

        llm_response = await self.llm.generate_structured(
            prompt, structured_output.RequirementAcceptanceCriteria
        )

        data_to_update = {"acceptance_criteria": llm_response.criteria}
        requirement_with_acceptance_criteria = await self.requirement_repo.update(
            requirement.id, data_to_update
        )
        if requirement_with_acceptance_criteria is None:
            logger.warning(
                "requirement {} vanished before acceptance criteria update",
                requirement.id,
            )
            return None

        return requirement_with_acceptance_criteria
