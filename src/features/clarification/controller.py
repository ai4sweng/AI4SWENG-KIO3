from loguru import logger

from src.core.dependencies import LLMFactoryDep
from src.core.schemas import KioRequest, KioResponse
from src.features.clarification.clarify import (
    AnalyzePromptHandler,
    compose_brief,
    triage,
)
from src.features.clarification.schemas import (
    BriefIn,
    BriefOut,
    ClarifyIn,
    ClarifyOut,
)


class ClarificationController:
    def __init__(self, llm_factory: LLMFactoryDep) -> None:
        self.llm_factory = llm_factory

    async def post_clarify(
        self,
        request: KioRequest[ClarifyIn],
    ) -> KioResponse[ClarifyOut]:
        payload = request.payload
        logger.trace("clarifying a prompt with patience {}", payload.patience)

        llm = self.llm_factory.get(payload.llm.provider, payload.llm.model)
        analysis = await AnalyzePromptHandler(llm).handle(payload.prompt)

        return KioResponse(data=triage(payload.prompt, analysis, payload.patience))

    async def post_brief(
        self,
        request: KioRequest[BriefIn],
    ) -> KioResponse[BriefOut]:
        payload = request.payload
        return KioResponse(data=compose_brief(payload.clarification, payload.answers))
