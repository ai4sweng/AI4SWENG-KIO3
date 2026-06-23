from anyio import to_thread
from loguru import logger

from src.core.schemas import KioRequest, KioResponse
from src.features.wireframe.engine.services import execute_pipeline
from src.features.wireframe.schemas import GenerateWireframesIn, GenerateWireframesOut


class WireframeController:
    async def post_generate_wireframes(
        self,
        request: KioRequest[GenerateWireframesIn],
    ) -> KioResponse[GenerateWireframesOut]:
        logger.trace("generating wireframes")
        payload = request.payload

        artifacts = await to_thread.run_sync(execute_pipeline, payload)
        data = GenerateWireframesOut.model_validate(artifacts)
        return KioResponse(data=data)
