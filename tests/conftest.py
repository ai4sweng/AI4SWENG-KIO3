from collections.abc import Callable
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic import BaseModel

from main import app
from src.core.authentication import _with_authentication
from src.features.user_story.models import UserStory
from src.services.interfaces import ILLM
from src.services.llm_factory import LLMFactory
from src.services.repositories.user_story_repository import UserStoryRepository


class MockLLM:
    async def generate(self, prompt: str) -> str:
        return '["As a user, I want to log in so that I can access my account."]'

    async def generate_structured[T: BaseModel](
        self,
        prompt: str,
        response_format: type[T],
    ) -> T:
        # Serve whichever structured schema the caller asked for: user-story
        # generation (GeneratedUserStories) or acceptance criteria.
        if "user_stories" in response_format.model_fields:
            return response_format(
                user_stories=[
                    "As a user, I want to log in so that I can access my account."
                ]
            )
        return response_format(
            user_story="As a user, I want to log in so that I can access my account.",
            criteria=[
                "Given valid credentials, when I log in, then I can access my account."
            ],
        )


class MockLLMFactory:
    def __init__(self, llm: ILLM | None = None) -> None:
        self._llm = llm if llm is not None else MockLLM()

    def get(self, provider: str, model: str) -> ILLM:
        return self._llm


class MockUserStoryRepository:
    async def save(self, user_stories: list[UserStory]) -> list[UserStory]:
        return [
            UserStory(id=idx + 1, text=us.text) for idx, us in enumerate(user_stories)
        ]

    async def get(self, user_story_id: int) -> UserStory | None:
        return UserStory(
            id=user_story_id,
            text="As a user, I want to log in so that I can access my account.",
        )

    async def update(self, user_story_id: int, data: dict) -> UserStory | None:
        return UserStory(
            id=user_story_id,
            text="As a user, I want to log in so that I can access my account.",
            acceptance_criteria=data["acceptance_criteria"],
        )


def _mock_auth() -> None:
    """No-op replacement for the API key authentication dependency."""
    return None


@pytest.fixture
def make_client() -> Callable[..., TestClient]:
    """Factory: build a TestClient with injectable LLM and repository mocks.

    Usage:
        def test_something(make_client):
            client = make_client(llm=MyCustomLLM(), repo=MyCustomRepo())
            ...
    """
    entered: list[TestClient] = []

    def _make(
        llm: ILLM | None = None,
        repo: Any | None = None,
    ) -> TestClient:
        llm_instance = llm if llm is not None else MockLLM()
        repo_instance = repo if repo is not None else MockUserStoryRepository()

        app.dependency_overrides[LLMFactory] = lambda: MockLLMFactory(llm_instance)
        app.dependency_overrides[UserStoryRepository] = lambda: repo_instance
        app.dependency_overrides[_with_authentication] = _mock_auth

        c = TestClient(app)
        c.__enter__()
        entered.append(c)
        return c

    yield _make

    for c in entered:
        c.__exit__(None, None, None)
    app.dependency_overrides.clear()


@pytest.fixture
def client(make_client: Callable[..., TestClient]) -> TestClient:
    """Default TestClient with the standard mocks (preserves existing behaviour)."""
    return make_client()
