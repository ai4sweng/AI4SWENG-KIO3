"""The controller of the wireframe routes: runs each handler and shapes its answer."""

from fastapi import Response
from loguru import logger

from src.core.dependencies import LLMFactoryDep, WireframeRepositoryDep
from src.core.schemas import KioRequest, KioResponse
from src.features.wireframe.handlers.generate_wireframes import (
    GenerateWireframesHandler,
)
from src.features.wireframe.handlers.get_wireframe import GetWireframeHandler
from src.features.wireframe.handlers.get_wireframe_diagrams import (
    GetWireframeDiagramHandler,
    GetWireframeDiagramsHandler,
)
from src.features.wireframe.handlers.refine_wireframes import RefineWireframesHandler
from src.features.wireframe.schemas import (
    GenerateWireframesIn,
    GenerateWireframesOut,
    RefineWireframesIn,
    RefineWireframesOut,
    WireframeDetail,
    WireframeDetailOut,
    WireframeOut,
)


class WireframeController:
    """Runs the handler of each wireframe route and wraps its result for the API."""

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
        """Generate and save a run with the LLM the request names."""
        logger.trace("generating wireframes")
        payload = request.payload

        llm = self.llm_factory.get(payload.llm.provider, payload.llm.model)
        handler = GenerateWireframesHandler(llm, self.wireframe_repo)
        wireframe = await handler.handle(payload.requirements, payload.user_stories)

        data = GenerateWireframesOut.from_wireframe(wireframe)
        return KioResponse(data=data)

    async def get_wireframe(
        self, run_id: str, detail: WireframeDetail
    ) -> KioResponse[WireframeDetailOut | WireframeOut]:
        """Return a saved run at the level of detail asked for."""
        logger.trace("fetching wireframe run {} ({})", run_id, detail.value)

        handler = GetWireframeHandler(self.wireframe_repo)
        wireframe = await handler.handle(run_id)

        if detail is WireframeDetail.full:
            return KioResponse(data=WireframeDetailOut.from_wireframe(wireframe))
        return KioResponse(data=WireframeOut.from_wireframe(wireframe))

    async def post_refine_wireframes(
        self,
        run_id: str,
        request: KioRequest[RefineWireframesIn],
    ) -> KioResponse[RefineWireframesOut]:
        """Refine a saved run with the feedback and the LLM the request names."""
        logger.trace("refining wireframe run {}", run_id)
        payload = request.payload

        llm = self.llm_factory.get(payload.llm.provider, payload.llm.model)
        handler = RefineWireframesHandler(llm, self.wireframe_repo)
        wireframe = await handler.handle(run_id, payload.feedback)

        return KioResponse(data=RefineWireframesOut.from_wireframe(wireframe))

    # The diagram routes answer with the file itself, not a KioResponse: there is
    # no JSON to wrap. Errors, such as an unknown run, still answer in JSON.

    async def get_wireframe_diagrams(self, run_id: str) -> Response:
        """Answer with a ZIP of every diagram of a saved run."""
        logger.trace("packing the diagrams of wireframe run {}", run_id)

        handler = GetWireframeDiagramsHandler(self.wireframe_repo)
        content = await handler.handle(run_id)

        return Response(
            content=content,
            media_type="application/zip",
            headers={
                "Content-Disposition": (
                    f'attachment; filename="wireframe-{run_id}-diagrams.zip"'
                )
            },
        )

    async def get_wireframe_diagram(self, run_id: str, diagram_id: str) -> Response:
        """Answer with one diagram of a saved run as a PNG image."""
        logger.trace("drawing diagram {} of wireframe run {}", diagram_id, run_id)

        handler = GetWireframeDiagramHandler(self.wireframe_repo)
        content = await handler.handle(run_id, diagram_id)

        return Response(
            content=content,
            media_type="image/png",
            headers={
                "Content-Disposition": (
                    f'inline; filename="wireframe-{run_id}-{diagram_id}.png"'
                )
            },
        )
