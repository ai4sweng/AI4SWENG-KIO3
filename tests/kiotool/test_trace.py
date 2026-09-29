import asyncio
import json
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from httpx import ASGITransport, AsyncClient
from pydantic import BaseModel

from main import app
from src.core import tracing
from src.core.config import read_config
from src.core.database import get_db_session
from src.features.user_story.structured_output import GeneratedUserStories
from src.kiotool import controller, trace_router
from src.services.llm_factory import LLMFactory
from src.services.repositories.user_story_repository import UserStoryRepository
from tests.conftest import MockLLMFactory, MockUserStoryRepository

BRIEF = "The DMA reads n elements from memory.\n\nElements are streamed out via AXI."


class _FakeUsage:
    input_tokens = 120
    output_tokens = 8


class _FakeRunResult:
    def __init__(self, plan: list[str]) -> None:
        self.output = plan

    def usage(self) -> _FakeUsage:
        return _FakeUsage()


class _FakePlanner:
    def __init__(self, plan: list[str]) -> None:
        self.plan = plan

    async def run(self, prompt: str) -> _FakeRunResult:
        return _FakeRunResult(self.plan)


class _FakeLLM:
    async def generate(self, prompt: str) -> str:
        return "1"

    async def generate_structured[T: BaseModel](
        self, prompt: str, response_format: type[T]
    ) -> T:
        if response_format is GeneratedUserStories:
            return response_format(
                user_stories=[
                    "As an engineer, I want to set n so that I control the transfer.",
                    "As an integrator, I want an AXI-Stream output so that I can chain IPs.",
                ]
            )
        # QUS evaluation: every criterion satisfied
        return response_format(
            **{field: True for field in response_format.model_fields}
        )


def _drain(queue: asyncio.Queue[tracing.TraceEvent]) -> list[tracing.TraceEvent]:
    events: list[tracing.TraceEvent] = []
    while not queue.empty():
        events.append(queue.get_nowait())
    return events


def test_get_tools_lists_registry_and_planner_prompt() -> None:
    api = FastAPI()
    api.include_router(trace_router.router)

    response = TestClient(api).get("/agent/tools")

    assert response.status_code == 200
    data = response.json()["data"]
    tools = {tool["name"]: tool for tool in data["tools"]}
    assert tools["generate_user_stories"]["feature"] == "user_story"
    assert tools["generate_nf_requirements"]["feature"] == "nf_requirement"
    assert "unknown_tool" in tools
    assert data["planner_model"]
    for name in tools:
        assert f"{name}: " in data["system_prompt"]


def test_trace_routes_not_mounted_by_default() -> None:
    if read_config().DEMO_TRACE:
        pytest.skip("DEMO_TRACE is enabled in this environment")
    paths = {route.path for route in app.routes}  # type: ignore[attr-defined]
    assert "/agent/trace" not in paths
    assert "/agent/tools" not in paths


@pytest.mark.asyncio
async def test_event_stream_forwards_events_and_unsubscribes() -> None:
    stream = trace_router._event_stream()

    assert await anext(stream) == ": connected\n\n"
    tracing.emit("hello", value=1)
    chunk = await anext(stream)
    await stream.aclose()

    assert chunk.startswith("data: ") and chunk.endswith("\n\n")
    assert json.loads(chunk.removeprefix("data: "))["event"] == "hello"
    assert not tracing._subscribers


@pytest.mark.asyncio
async def test_agent_run_emits_internals(monkeypatch: pytest.MonkeyPatch) -> None:
    plan = ["generate_user_stories", "evaluate_user_stories"]
    monkeypatch.setattr(controller, "get_plan_agent", lambda: _FakePlanner(plan))
    app.dependency_overrides[LLMFactory] = lambda: MockLLMFactory(_FakeLLM())
    app.dependency_overrides[UserStoryRepository] = MockUserStoryRepository
    app.dependency_overrides[get_db_session] = lambda: None

    try:
        with tracing.subscription() as queue:
            async with AsyncClient(
                transport=ASGITransport(app=app), base_url="http://test"
            ) as client:
                response = await client.post(
                    "/agent/",
                    json={
                        "payload": {"prompt": "stories, then evaluate", "text": BRIEF}
                    },
                )
            await asyncio.sleep(0)
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    events = _drain(queue)
    names = [e["event"] for e in events]

    assert names[0] == "run_start"
    assert names[-1] == "run_end"
    assert (
        names.index("plan_start") < names.index("plan_end") < names.index("tool_start")
    )

    plan_end = next(e for e in events if e["event"] == "plan_end")
    assert plan_end["plan"] == plan
    assert plan_end["input_tokens"] == 120

    tool_ends: dict[str, Any] = {
        e["tool"]: e for e in events if e["event"] == "tool_end"
    }
    assert set(tool_ends) == set(plan)
    assert len(tool_ends["generate_user_stories"]["result"]["user_stories"]) == 2

    writes = {e["key"]: e for e in events if e["event"] == "session_write"}
    assert writes["text"]["tool"] is None  # unpacked from the request
    assert writes["user_stories"]["tool"] == "generate_user_stories"
    assert writes["user_stories"]["summary"] == "2 items"

    grid = next(e for e in events if e["event"] == "eval_grid")
    assert len(grid["chunks"]) == 2 and len(grid["stories"]) == 2
    pairs = [e for e in events if e["event"] == "eval_pair"]
    assert len(pairs) == 4 and all(p["match"] for p in pairs)
    assert all(p["tool"] == "evaluate_user_stories" for p in pairs)
    assert len([e for e in events if e["event"] == "eval_qus"]) == 2
