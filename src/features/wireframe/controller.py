from loguru import logger

from src.core.dependencies import LLMFactoryDep
from src.core.schemas import KioRequest, KioResponse
from src.features.wireframe.handlers.generate_wireframes import (
    GenerateWireframesHandler,
)
from src.features.wireframe.schemas import GenerateWireframesIn, GenerateWireframesOut


class WireframeController:
    def __init__(self, llm_factory: LLMFactoryDep) -> None:
        self.llm_factory = llm_factory

    async def post_generate_wireframes(
        self,
        request: KioRequest[GenerateWireframesIn],
    ) -> KioResponse[GenerateWireframesOut]:
        logger.trace("generating wireframes")
        payload = request.payload

        llm = self.llm_factory.get(payload.llm.provider, payload.llm.model)
        handler = GenerateWireframesHandler(llm)
        result = await handler.handle(payload.requirements, payload.user_stories)

        data = GenerateWireframesOut(
            run_id=result.run_id,
            errors_total=result.errors_total,
        )
        return KioResponse(data=data)
