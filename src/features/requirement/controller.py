from loguru import logger

from src.core.dependencies import LLMFactoryDep, RequirementRepositoryDep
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
        requirement_repo: RequirementRepositoryDep,
    ) -> None:
        self.llm_factory = llm_factory
        self.requirement_repo = requirement_repo

    async def post_generate_requirements(
        self,
        request: KioRequest[GenerateRequirementsIn],
    ) -> KioResponse[GenerateRequirementsOut]:
        logger.trace("generating requirements")
        payload = request.payload

        llm = self.llm_factory.get(payload.llm.provider, payload.llm.model)
        handler = GenerateRequirementsHandler(llm)

        # TODO. For now, the context is hardcoded for FPGA use case
        context = (
            {
                "toolchain": "Vitis HLS 2024.2",
                "flow_target": "vivado",
                "part": "xcu200-fsgd2104-2-e",
                "clock": "10ns",
                "top": "vector_adder",
            }
            if payload.use_case == "fpga"
            else None
        )

        requirements = await handler.handle(
            payload.text, domain=payload.use_case, context=context
        )

        # TODO. Should be in the handler or controller?... \
        # ... if within the handler, the LLM inference is coupled to db logic
        requirements = await self.requirement_repo.save(requirements)

        requirements_out = [RequirementOut.model_validate(req) for req in requirements]

        data = GenerateRequirementsOut(requirements=requirements_out)
        return KioResponse(data=data)
