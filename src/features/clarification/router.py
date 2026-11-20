from typing import Annotated

from fastapi import APIRouter, Depends, status

from src.core.schemas import KioRequest, KioResponse
from src.features.clarification.controller import ClarificationController
from src.features.clarification.schemas import (
    BriefIn,
    BriefOut,
    ClarifyIn,
    ClarifyOut,
)

router = APIRouter(prefix="/clarification", tags=["Input prompt enrichment"])
ClarificationControllerDep = Annotated[
    ClarificationController, Depends(ClarificationController)
]


@router.post(
    "/",
    response_model=KioResponse[ClarifyOut],
    status_code=status.HTTP_200_OK,
    summary="Find the gaps of a prompt and the questions to ask (input required)",
)
async def post_clarify(
    request: KioRequest[ClarifyIn],
    clarification_controller: ClarificationControllerDep,
) -> KioResponse[ClarifyOut]:
    return await clarification_controller.post_clarify(request)


@router.post(
    "/brief",
    response_model=KioResponse[BriefOut],
    status_code=status.HTTP_200_OK,
    summary="Compose the enriched brief from the clarification and the answers",
)
async def post_brief(
    request: KioRequest[BriefIn],
    clarification_controller: ClarificationControllerDep,
) -> KioResponse[BriefOut]:
    return await clarification_controller.post_brief(request)
