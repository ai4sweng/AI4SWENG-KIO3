from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any

import pytest
from fastapi import status
from fastapi.testclient import TestClient

from main import app
from src.core.exceptions.base import ValidationException
from src.features.nf_requirement.schemas import NFRequirementsOut
from src.features.wireframe.schemas import GenerateWireframesOut
from src.kiotool import ToolDependencies
from src.kiotool import controller as agent_controller
from src.kiotool.agent import TOOL_MAP, AsyncFunc, Tool
from src.services.llm_factory import LLMFactory
from src.services.repositories.nf_requirement_repository import NFRequirementRepository
from src.services.repositories.requirement_repository import RequirementRepository
from src.services.repositories.user_story_repository import UserStoryRepository
from src.services.repositories.wireframe_repository import WireframeRepository
from tests.features.wireframe.factories import ARTIFACTS

ToolFn = AsyncFunc[[ToolDependencies, str], Any]


@dataclass
class _PlanResult:
    output: list[str]


class _FakePlanAgent:
    def __init__(self, plan: list[str]) -> None:
        self.plan = plan

    async def run(self, prompt: str) -> _PlanResult:
        return _PlanResult(self.plan)


async def _requirements_without_stories(
    deps: ToolDependencies, session_id: str
) -> None:
    raise ValidationException(
        message="No user stories in session.",
        details={"missing": "user_stories"},
    )


async def _wireframes_provider_down(deps: ToolDependencies, session_id: str) -> None:
    raise RuntimeError("provider down")


async def _nf_requirements(
    deps: ToolDependencies, session_id: str
) -> NFRequirementsOut:
    return NFRequirementsOut(nf_requirements=[])


async def _wireframes(deps: ToolDependencies, session_id: str) -> GenerateWireframesOut:
    return GenerateWireframesOut(**ARTIFACTS)


@pytest.fixture
def client() -> Iterator[TestClient]:
    # The fake tools never touch the LLM or the database.
    for dependency in (
        LLMFactory,
        UserStoryRepository,
        RequirementRepository,
        NFRequirementRepository,
        WireframeRepository,
    ):
        app.dependency_overrides[dependency] = lambda: None

    with TestClient(app) as c:
        yield c

    app.dependency_overrides.clear()


def _use_plan(monkeypatch: pytest.MonkeyPatch, steps: dict[str, ToolFn]) -> None:
    """Make the planner return `steps`, run by the given tool functions."""
    for name, fn in steps.items():
        monkeypatch.setitem(TOOL_MAP, name, Tool(name=name, description=name, fn=fn))
    monkeypatch.setattr(
        agent_controller, "get_plan_agent", lambda: _FakePlanAgent(list(steps))
    )


def test_failed_steps_are_reported_and_the_plan_goes_on(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    _use_plan(
        monkeypatch,
        {
            "generate_requirements": _requirements_without_stories,
            "generate_wireframes": _wireframes_provider_down,
            "generate_nf_requirements": _nf_requirements,
        },
    )

    response = client.post("/agent/", json={"payload": {"prompt": "Do it all."}})

    assert response.status_code == status.HTTP_200_OK
    data = response.json()["data"]
    assert data["nf_requirements"] == {"nf_requirements": []}
    assert data["requirements"] is None
    assert data["wireframes"] is None
    assert data["errors"] == [
        {
            "tool": "generate_requirements",
            "type": "validation.error",
            "message": "No user stories in session.",
            "details": {"missing": "user_stories"},
        },
        {
            "tool": "generate_wireframes",
            "type": "internal.server_error",
            "message": "RuntimeError: provider down",
            "details": {},
        },
    ]


def test_wireframes_are_returned(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    _use_plan(monkeypatch, {"generate_wireframes": _wireframes})

    response = client.post("/agent/", json={"payload": {"prompt": "Wireframes."}})

    assert response.status_code == status.HTTP_200_OK
    data = response.json()["data"]
    assert data["wireframes"] == ARTIFACTS
    assert data["errors"] == []
