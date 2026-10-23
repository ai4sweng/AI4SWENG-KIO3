from loguru import logger

from src.core.config import ConfigDep
from src.core.schemas import KioRequest, KioResponse
from src.features.wireframe.generate_wireframes import GenerateWireframesHandler
from src.features.wireframe.schemas import GenerateWireframesIn, GenerateWireframesOut


class WireframeController:
    def __init__(self, config: ConfigDep) -> None:
        self.config = config

    async def post_generate_wireframes(
        self,
        request: KioRequest[GenerateWireframesIn],
    ) -> KioResponse[GenerateWireframesOut]:
        logger.trace("generating wireframes")
        handler = GenerateWireframesHandler(self.config)

        data = await handler.handle(request.payload)
        return KioResponse(data=data)
