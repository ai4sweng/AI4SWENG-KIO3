from collections.abc import Iterator
from dataclasses import dataclass

import pytest
from fastapi.testclient import TestClient

from main import app
from src.core.authentication import _with_authentication
from src.core.exceptions.base import ValidationException
from src.features.wireframe import tools
from src.features.wireframe.handlers.generate_wireframes import (
    GenerateWireframesHandler,
)
from src.features.wireframe.models import Wireframe
from src.features.wireframe.schemas import (
    RefineWireframesOut,
    RequirementIn,
    UserStoryIn,
)
from src.features.wireframe.structured_output import WireframeFeedbackRefinement
from src.kiotool import ToolDependencies
from src.kiotool import controller as agent_controller
from src.kiotool.agent import TOOL_MAP, Tool
from src.services.llm_factory import LLMFactory
from src.services.repositories.nf_requirement_repository import NFRequirementRepository
from src.services.repositories.requirement_repository import RequirementRepository
from src.services.repositories.user_story_repository import UserStoryRepository
from src.services.repositories.wireframe_repository import WireframeRepository
from src.services.session.in_memory_session import InMemorySession
from tests.features.wireframe.factories import (
    FakeWireframeLLM,
    InMemoryWireframeRepository,
    RecordingLLMFactory,
    ARTIFACTS,
    make_feedback_request,
    make_requirement_payload,
    make_skeleton,
    make_user_story_payload,
)

FEEDBACK = "Rename the application to Storefront."


def refining_llm() -> FakeWireframeLLM:
    return FakeWireframeLLM(
        refinement=WireframeFeedbackRefinement(
            requests=[make_feedback_request("FB-1", FEEDBACK)],
            skeleton=make_skeleton().model_copy(update={"app_name": "Storefront"}),
        )
    )


def make_deps(
    session: InMemorySession,
    factory: RecordingLLMFactory,
    repo: InMemoryWireframeRepository,
) -> ToolDependencies:
    # The tool only uses the session, the LLM factory and the wireframe repository.
    return ToolDependencies(
        session,
        factory,  # type: ignore[arg-type]
        None,  # type: ignore[arg-type]
        None,  # type: ignore[arg-type]
        None,  # type: ignore[arg-type]
        repo,
    )


async def session_with_a_wireframe(
    repo: InMemoryWireframeRepository,
) -> tuple[InMemorySession, str, Wireframe]:
    wireframe = await GenerateWireframesHandler(FakeWireframeLLM(), repo).handle(
        [RequirementIn.model_validate(make_requirement_payload())],
        [UserStoryIn.model_validate(make_user_story_payload())],
    )
    session = InMemorySession()
    session_id = session.init_session()
    session.store_value(session_id, "wireframes", wireframe)
    session.store_value(session_id, "prompt", FEEDBACK)
    return session, session_id, wireframe


# -------------------------
# The tool
# -------------------------


@pytest.mark.asyncio
async def test_tool_refines_the_wireframe_in_session_with_the_request_prompt() -> None:
    repo = InMemoryWireframeRepository()
    session, session_id, parent = await session_with_a_wireframe(repo)
    factory = RecordingLLMFactory(refining_llm())

    result = await tools.refine_wireframes(
        make_deps(session, factory, repo), session_id
    )

    assert result.parent_run_id == parent.run_id
    assert result.feedback_requests[0].text == FEEDBACK
    # The session now holds the refined version, for the next refinement.
    stored = session.get_value(session_id, "wireframes", Wireframe)
    assert stored.run_id == result.run_id
    assert stored.feedback == FEEDBACK
    assert factory.requested == [("openai", "gpt-6-luna")]


@pytest.mark.asyncio
async def test_tool_requires_a_wireframe_in_session() -> None:
    session = InMemorySession()
    session_id = session.init_session()
    session.store_value(session_id, "prompt", FEEDBACK)
    factory = RecordingLLMFactory(refining_llm())

    with pytest.raises(ValidationException) as exc_info:
        await tools.refine_wireframes(
            make_deps(session, factory, InMemoryWireframeRepository()), session_id
        )

    assert exc_info.value.details["missing_tool_prerequisite"] == "generate_wireframes"


# -------------------------
# The agent response
# -------------------------


@dataclass
class _PlanResult:
    output: list[str]


class _FakePlanAgent:
    def __init__(self, plan: list[str]) -> None:
        self.plan = plan

    async def run(self, prompt: str) -> _PlanResult:
        return _PlanResult(self.plan)


@pytest.fixture
def agent_client() -> Iterator[TestClient]:
    # The fake tool never touches the LLM or the database.
    for dependency in (
        LLMFactory,
        UserStoryRepository,
        RequirementRepository,
        NFRequirementRepository,
        WireframeRepository,
    ):
        app.dependency_overrides[dependency] = lambda: None
    app.dependency_overrides[_with_authentication] = lambda: None

    with TestClient(app) as client:
        yield client

    app.dependency_overrides.clear()


def test_the_agent_returns_the_refinement_in_the_wireframes_field(
    agent_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    refinement = RefineWireframesOut(
        run_id="b2",
        parent_run_id="a1",
        errors_total=0,
        feedback_requests=[make_feedback_request("FB-1", FEEDBACK)],
        summary=ARTIFACTS["summary"],
        diagrams=ARTIFACTS["diagrams"],
    )

    async def fake_refine(deps: ToolDependencies, session_id: str):
        return refinement

    monkeypatch.setitem(
        TOOL_MAP,
        "refine_wireframes",
        Tool(name="refine_wireframes", description="", fn=fake_refine),
    )
    monkeypatch.setattr(
        agent_controller,
        "get_plan_agent",
        lambda: _FakePlanAgent(["refine_wireframes"]),
    )

    response = agent_client.post("/agent/", json={"payload": {"prompt": FEEDBACK}})

    data = response.json()["data"]
    assert data["errors"] == []
    assert data["wireframes"] == refinement.model_dump(mode="json")
