import pytest
from fastapi.testclient import TestClient

from main import app
from src.core.authentication import _with_authentication
from src.core.dependencies import LLMFactoryDep, UserStoryRepositoryDep
from src.features.user_story.models import UserStory


class MockLLM:
    async def generate(self, prompt: str) -> str:
        return f"Mock story for: {prompt}"


class MockUserStoryRepository:
    async def save(self, user_stories: list[UserStory]) -> list[UserStory]:
        return [
            UserStory(id=str(idx), text=us.text) for idx, us in enumerate(user_stories)
        ]


def _mock_auth() -> None:
    """No-op replacement for the API key authentication dependency."""
    return None


@pytest.fixture
def client() -> TestClient:
    """TestClient with LLM, repository, and auth dependencies overridden."""
    app.dependency_overrides[LLMFactoryDep] = MockLLM
    app.dependency_overrides[UserStoryRepositoryDep] = MockUserStoryRepository
    app.dependency_overrides[_with_authentication] = _mock_auth

    with TestClient(app) as c:
        yield c

    app.dependency_overrides.clear()
