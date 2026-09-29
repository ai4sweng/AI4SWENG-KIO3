"""POST /agent/execute: run the plan confirmed by the user (human in the loop)."""

import asyncio
from typing import Any

import pytest

from src.core import tracing
from src.kiotool import controller
from src.services.interfaces import SessionKeyError
from src.services.session.in_memory_session import InMemorySession
from tests.kiotool.fakes import TEXT, agent_client, agent_dependencies


def _no_planning() -> Any:
    raise AssertionError("a confirmed plan must not be planned again")


async def _execute(payload: dict[str, Any]) -> Any:
    with agent_dependencies():
        async with agent_client() as client:
            return await client.post("/agent/execute", json={"payload": payload})


@pytest.mark.asyncio
async def test_runs_exactly_the_confirmed_plan(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(controller, "get_plan_agent", _no_planning)
    plan = ["generate_user_stories", "evaluate_user_stories"]

    with tracing.subscription() as queue:
        response = await _execute({"prompt": "p", "text": TEXT, "plan": plan})
        await asyncio.sleep(0)

    assert response.status_code == 200
    data = response.json()["data"]
    assert len(data["user_stories"]["user_stories"]) == 2
    assert data["evaluation"] is not None
    assert data["acceptance_criteria"] is None

    events: list[tracing.TraceEvent] = []
    while not queue.empty():
        events.append(queue.get_nowait())
    names = [e["event"] for e in events]
    assert "plan_start" not in names
    plan_end = next(e for e in events if e["event"] == "plan_end")
    assert plan_end["plan"] == plan and plan_end["confirmed"] is True
    ran = [e["tool"] for e in events if e["event"] == "tool_start"]
    assert ran == plan


@pytest.mark.asyncio
async def test_rejects_unknown_tools() -> None:
    response = await _execute(
        {"prompt": "p", "text": TEXT, "plan": ["generate_user_stories", "make_coffee"]}
    )

    assert response.status_code == 422
    details = response.json()["details"]
    assert details["unknown"] == ["make_coffee"]
    assert "generate_user_stories" in details["allowed"]


@pytest.mark.asyncio
async def test_reports_a_step_whose_input_is_missing() -> None:
    # requirements are derived from user stories, which nothing produces here
    response = await _execute(
        {"prompt": "p", "text": TEXT, "plan": ["generate_requirements"]}
    )

    assert response.status_code == 422
    body = response.json()
    assert body["details"] == {
        "tool": "generate_requirements",
        "missing": "user_stories",
    }
    assert "user_stories" in body["message"]


@pytest.mark.asyncio
async def test_requires_a_plan() -> None:
    response = await _execute({"prompt": "p", "text": TEXT, "plan": []})
    assert response.status_code == 422


def test_session_raises_a_key_error_subclass_for_missing_values() -> None:
    session = InMemorySession()
    session_id = session.init_session()

    with pytest.raises(SessionKeyError) as raised:
        session.get_value(session_id, "text", str)

    assert isinstance(raised.value, KeyError)  # tools catching KeyError still work
