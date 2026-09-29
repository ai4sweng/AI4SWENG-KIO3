import asyncio
import json
from collections.abc import AsyncIterator

from fastapi import APIRouter, status
from fastapi.responses import StreamingResponse

from src.core import tracing
from src.core.schemas import KioResponse
from src.kiotool.agent import (
    _TOOL_REGISTRY,
    PLANNER_MODEL,
    discover_tools,
    planner_system_prompt,
)
from src.kiotool.schemas import AgentToolOut, AgentToolsOut

router = APIRouter(prefix="/agent", tags=["Agent tracing (demo)"])

_HEARTBEAT_SECONDS = 15.0


@router.get(
    "/tools",
    response_model=KioResponse[AgentToolsOut],
    status_code=status.HTTP_200_OK,
)
async def get_tools() -> KioResponse[AgentToolsOut]:
    discover_tools()
    tools = [
        AgentToolOut(
            name=tool.name,
            description=tool.description,
            # e.g. "src.features.user_story.tools" -> "user_story"
            feature=tool.fn.__module__.split(".")[-2],
        )
        for tool in _TOOL_REGISTRY
    ]
    return KioResponse(
        data=AgentToolsOut(
            planner_model=PLANNER_MODEL,
            system_prompt=planner_system_prompt(),
            tools=tools,
        )
    )


@router.get("/trace", status_code=status.HTTP_200_OK)
async def get_trace() -> StreamingResponse:
    """Server-sent events stream of the agent internals, live."""
    return StreamingResponse(
        _event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache"},
    )


async def _event_stream() -> AsyncIterator[str]:
    with tracing.subscription() as queue:
        # tells the client the subscription is active, so no event is missed
        yield ": connected\n\n"
        while True:
            try:
                event = await asyncio.wait_for(queue.get(), _HEARTBEAT_SECONDS)
            except TimeoutError:
                yield ": heartbeat\n\n"
                continue
            yield f"data: {json.dumps(event, default=str)}\n\n"
