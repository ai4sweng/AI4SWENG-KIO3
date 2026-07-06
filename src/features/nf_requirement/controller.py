from loguru import logger

from src.core.dependencies import LLMFactoryDep, NFRequirementRepositoryDep
from src.core.schemas import KioRequest, KioResponse
from src.features.nf_requirement.generate_nf_requirements import (
    GenerateNFRequirementsHandler,
)
from src.features.nf_requirement.schemas import (
    GenerateNFRequirementsIn,
    GenerateNFRequirementsOut,
    NFRequirementOut,
)


class NFRequirementController:
    def __init__(
        self,
        llm_factory: LLMFactoryDep,
        nf_requirement_repo: NFRequirementRepositoryDep,
    ) -> None:
        self.llm_factory = llm_factory
        self.nf_requirement_repo = nf_requirement_repo

    async def post_generate_nf_requirements(
        self,
        request: KioRequest[GenerateNFRequirementsIn],
    ) -> KioResponse[GenerateNFRequirementsOut]:
        logger.trace("generating non-functional requirements")
        payload = request.payload

        llm = self.llm_factory.get(payload.llm.provider, payload.llm.model)
        handler = GenerateNFRequirementsHandler(llm, self.nf_requirement_repo)

        nf_requirements = await handler.handle(payload.text)

        nf_requirements_out = [
            NFRequirementOut.model_validate(req) for req in nf_requirements
        ]

        data = GenerateNFRequirementsOut(nf_requirements=nf_requirements_out)
        return KioResponse(data=data)
