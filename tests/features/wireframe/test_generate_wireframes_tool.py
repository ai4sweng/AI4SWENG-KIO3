import pytest

from src.core.exceptions.base import ValidationException
from src.features.requirement.models import Requirement
from src.features.user_story.models import UserStory
from src.features.user_story.schemas import UserStoryIn as AgentUserStoryIn
from src.features.wireframe import tools
from src.features.wireframe.handlers.generate_wireframes import (
    GenerateWireframesHandler,
)
from src.features.wireframe.models import Wireframe
from src.features.wireframe.schemas import GenerateWireframesOut, UserStoryIn
from src.kiotool import ToolDependencies
from src.services.session.in_memory_session import InMemorySession
from tests.features.wireframe.factories import (
    FakeWireframeLLM,
    InMemoryWireframeRepository,
    RecordingLLMFactory,
    make_requirement_payload,
    make_user_story_payload,
)


def make_deps(
    session: InMemorySession, factory: RecordingLLMFactory
) -> ToolDependencies:
    # The tool only uses the session, the LLM factory and the wireframe repository.
    return ToolDependencies(
        session,
        factory,  # type: ignore[arg-type]
        None,  # type: ignore[arg-type]
        None,  # type: ignore[arg-type]
        None,  # type: ignore[arg-type]
        InMemoryWireframeRepository(),
    )


def session_with(**values: object) -> tuple[InMemorySession, str]:
    session = InMemorySession()
    session_id = session.init_session()
    for key, value in values.items():
        session.store_value(session_id, key, value)
    return session, session_id


@pytest.mark.asyncio
async def test_tool_generates_from_session_requirements_and_user_stories() -> None:
    requirement = Requirement(**make_requirement_payload(), text="legacy")
    story = UserStory(**make_user_story_payload(acceptance_criteria=None))
    session, session_id = session_with(requirements=[requirement], user_stories=[story])
    factory = RecordingLLMFactory(FakeWireframeLLM())

    result = await tools.generate_wireframes(make_deps(session, factory), session_id)

    assert isinstance(result, GenerateWireframesOut)
    assert result.errors_total == 0
    assert [diagram.id for diagram in result.diagrams] == [
        "site-map",
        "journey-jrn-1",
    ]
    stored = session.get_value(session_id, "wireframes", Wireframe)
    assert stored.run_id == result.run_id
    assert factory.requested == [("openai", "gpt-6-luna")]


@pytest.mark.asyncio
async def test_tool_requires_user_stories_in_session() -> None:
    requirement = Requirement(**make_requirement_payload(), text="legacy")
    session, session_id = session_with(requirements=[requirement])

    with pytest.raises(ValidationException) as exc_info:
        await tools.generate_wireframes(
            make_deps(session, RecordingLLMFactory(FakeWireframeLLM())), session_id
        )

    assert (
        exc_info.value.details["missing_tool_prerequisite"] == "generate_user_stories"
    )


@pytest.mark.asyncio
async def test_tool_requires_requirements_in_session() -> None:
    story = UserStory(**make_user_story_payload())
    session, session_id = session_with(user_stories=[story])

    with pytest.raises(ValidationException) as exc_info:
        await tools.generate_wireframes(
            make_deps(session, RecordingLLMFactory(FakeWireframeLLM())), session_id
        )

    assert (
        exc_info.value.details["missing_tool_prerequisite"] == "generate_requirements"
    )


@pytest.mark.asyncio
async def test_stories_sent_in_the_agent_request_keep_or_get_an_id(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # The agent stores request stories without saving them, so their id is the
    # caller's text or absent.
    stories = [
        AgentUserStoryIn(
            id="US-A", text="As a customer, I want to pay."
        ).as_user_story(),
        AgentUserStoryIn(text="As a customer, I want to log in.").as_user_story(),
    ]
    requirement = Requirement(**make_requirement_payload(), text="legacy")
    session, session_id = session_with(requirements=[requirement], user_stories=stories)
    received: list[UserStoryIn] = []

    class RecordingHandler(GenerateWireframesHandler):
        async def handle(self, requirements, user_stories):  # type: ignore[override]
            received.extend(user_stories)
            return await super().handle(requirements, user_stories)

    monkeypatch.setattr(tools, "GenerateWireframesHandler", RecordingHandler)

    await tools.generate_wireframes(
        make_deps(session, RecordingLLMFactory(FakeWireframeLLM())), session_id
    )

    assert [story.id for story in received] == ["US-A", "US-2"]
