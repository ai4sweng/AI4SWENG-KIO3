from loguru import logger

from src.core.dependencies import LLMFactoryDep
from src.core.schemas import KioRequest, KioResponse
from src.features.requirement.generate_requirements import (
    GenerateRequirementsHandler,
)
from src.features.requirement.schemas import (
    GenerateRequirementsIn,
    GenerateRequirementsOut,
    RequirementOut,
)


class RequirementController:
    def __init__(
        self,
        llm_factory: LLMFactoryDep,
        # requirement_repo: RequirementRepositoryDep,
    ) -> None:
        self.llm_factory = llm_factory
        # self.requirement_repo = requirement_repo

    async def post_generate_requirements(
        self,
        request: KioRequest[GenerateRequirementsIn],
    ) -> KioResponse[GenerateRequirementsOut]:
        logger.trace("generating requirements")

        llm = self.llm_factory.get("openai", "gpt-5-mini")
        # handler = GenerateRequirementsHandler(llm, self.requirement_repo)
        handler = GenerateRequirementsHandler(llm)
        requirements = await handler.handle(request.payload.text)

        requirements_out = [
            RequirementOut.from_requirement(req) for req in requirements
        ]
        data = GenerateRequirementsOut(requirements=requirements_out)
        return KioResponse(data=data)
