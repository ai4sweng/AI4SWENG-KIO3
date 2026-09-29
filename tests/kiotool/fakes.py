"""Doubles for driving the agent endpoints without OpenAI or PostgreSQL."""

from collections.abc import Iterator
from contextlib import contextmanager

from httpx import ASGITransport, AsyncClient
from pydantic import BaseModel

from main import app
from src.core.database import get_db_session
from src.features.user_story.structured_output import GeneratedUserStories
from src.services.llm_factory import LLMFactory
from src.services.repositories.user_story_repository import UserStoryRepository
from tests.conftest import MockLLMFactory, MockUserStoryRepository

TEXT = "Users can create notes.\n\nUsers can share a note with a colleague."


class FakeUsage:
    input_tokens = 120
    output_tokens = 8


class FakeRunResult:
    def __init__(self, plan: list[str]) -> None:
        self.output = plan

    def usage(self) -> FakeUsage:
        return FakeUsage()


class FakePlanner:
    def __init__(self, plan: list[str]) -> None:
        self.plan = plan

    async def run(self, prompt: str) -> FakeRunResult:
        return FakeRunResult(self.plan)


class FakeLLM:
    async def generate(self, prompt: str) -> str:
        return "1"

    async def generate_structured[T: BaseModel](
        self, prompt: str, response_format: type[T]
    ) -> T:
        if response_format is GeneratedUserStories:
            return response_format(
                user_stories=[
                    "As a user, I want to create notes so that I remember things.",
                    "As a user, I want to share a note so that a colleague can read it.",
                ]
            )
        # QUS evaluation: every criterion satisfied
        return response_format(
            **{field: True for field in response_format.model_fields}
        )


@contextmanager
def agent_dependencies() -> Iterator[None]:
    """Fake LLM, in-memory user story repository, no database session."""
    app.dependency_overrides[LLMFactory] = lambda: MockLLMFactory(FakeLLM())
    app.dependency_overrides[UserStoryRepository] = MockUserStoryRepository
    app.dependency_overrides[get_db_session] = lambda: None
    try:
        yield
    finally:
        app.dependency_overrides.clear()


def agent_client() -> AsyncClient:
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")
