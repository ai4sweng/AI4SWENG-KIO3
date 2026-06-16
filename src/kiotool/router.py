from typing import Annotated

from fastapi import APIRouter, Depends, status

from src.kiotool.controller import AgentController
from src.kiotool.schemas import AgentExecutionIn, AgentExecutionOut
from src.core.schemas import KioRequest, KioResponse

router = APIRouter(prefix="/agent", tags=["Agent planning and execution"])
AgentControllerDep = Annotated[AgentController, Depends(AgentController)]


@router.post(
    "/",
    response_model=KioResponse[AgentExecutionOut],
    status_code=status.HTTP_200_OK,
)
async def post_execute(
    request: KioRequest[AgentExecutionIn],
    agent_controller: AgentControllerDep,
):
    return await agent_controller.post_execute(request)


@router.post(
    "/plan",
    response_model=list[str],
    status_code=status.HTTP_200_OK,
)
async def post_plan(
    request: KioRequest[AgentExecutionIn],
    agent_controller: AgentControllerDep,
):
    return await agent_controller.post_plan(request)
