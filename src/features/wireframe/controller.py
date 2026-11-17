from loguru import logger

from src.core.dependencies import LLMFactoryDep, WireframeRepositoryDep
from src.core.schemas import KioRequest, KioResponse
from src.features.wireframe.handlers.generate_wireframes import (
    GenerateWireframesHandler,
)
from src.features.wireframe.handlers.get_wireframe import GetWireframeHandler
from src.features.wireframe.handlers.refine_wireframes import RefineWireframesHandler
from src.features.wireframe.schemas import (
    GenerateWireframesIn,
    GenerateWireframesOut,
    RefineWireframesIn,
    RefineWireframesOut,
    WireframeOut,
)


class WireframeController:
    def __init__(
        self,
        llm_factory: LLMFactoryDep,
        wireframe_repo: WireframeRepositoryDep,
    ) -> None:
        self.llm_factory = llm_factory
        self.wireframe_repo = wireframe_repo

    async def post_generate_wireframes(
        self,
        request: KioRequest[GenerateWireframesIn],
    ) -> KioResponse[GenerateWireframesOut]:
        logger.trace("generating wireframes")
        payload = request.payload

        llm = self.llm_factory.get(payload.llm.provider, payload.llm.model)
        handler = GenerateWireframesHandler(llm, self.wireframe_repo)
        wireframe = await handler.handle(payload.requirements, payload.user_stories)

        data = GenerateWireframesOut.from_wireframe(wireframe)
        return KioResponse(data=data)

    async def get_wireframe(self, run_id: str) -> KioResponse[WireframeOut]:
        logger.trace("fetching wireframe run {}", run_id)

        handler = GetWireframeHandler(self.wireframe_repo)
        wireframe = await handler.handle(run_id)

        return KioResponse(data=WireframeOut.from_wireframe(wireframe))

    async def post_refine_wireframes(
        self,
        run_id: str,
        request: KioRequest[RefineWireframesIn],
    ) -> KioResponse[RefineWireframesOut]:
        logger.trace("refining wireframe run {}", run_id)
        payload = request.payload

        llm = self.llm_factory.get(payload.llm.provider, payload.llm.model)
        handler = RefineWireframesHandler(llm, self.wireframe_repo)
        wireframe = await handler.handle(run_id, payload.feedback)

        return KioResponse(data=RefineWireframesOut.from_wireframe(wireframe))
