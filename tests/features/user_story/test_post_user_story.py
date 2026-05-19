from collections.abc import Callable

from fastapi import status
from fastapi.testclient import TestClient
from pydantic import BaseModel

from main import app
from src.features.user_story.models import UserStory

_VALID_PAYLOAD = {
    "payload": {
        "text": "As a user, I want to log in so that I can access my account.",
        "llm": {"provider": "openai", "model": "gpt-4o"},
    }
}


def test_post_user_story_success(client: TestClient) -> None:
    """POST /user-stories/ with a valid payload returns 201 and user stories."""
    response = client.post("/user-stories/", json=_VALID_PAYLOAD)

    assert response.status_code == status.HTTP_201_CREATED
    body = response.json()
    assert "data" in body
    assert len(body["data"]["user_stories"]) == 1
    story = body["data"]["user_stories"][0]
    assert story["id"] == 1
    assert _VALID_PAYLOAD["payload"]["text"] == story["text"]
    assert story["acceptance_criteria"] == [
        "Given valid credentials, when I log in, then I can access my account."
    ]


def test_post_user_story_missing_field(client: TestClient) -> None:
    """POST /user-stories/ without the required payload returns 422."""
    response = client.post("/user-stories/", json={})
    assert response.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT


def test_post_user_story_unauthorized() -> None:
    """POST /user-stories/ without a valid API key returns 401."""
    # Use a client where the auth dependency is NOT overridden.
    # The real _with_authentication will reject any request missing the key.
    app.dependency_overrides.clear()
    with TestClient(app, raise_server_exceptions=False) as c:
        response = c.post("/user-stories/", json=_VALID_PAYLOAD)

    assert response.status_code == status.HTTP_401_UNAUTHORIZED


# ---------------------------------------------------------------------------
# Acceptance criteria integration tests (A1-A6)
# ---------------------------------------------------------------------------


def test_response_includes_acceptance_criteria_list(client: TestClient) -> None:
    """A1: every story in the response has acceptance_criteria as a non-empty list of strings."""
    response = client.post("/user-stories/", json=_VALID_PAYLOAD)

    assert response.status_code == status.HTTP_201_CREATED
    stories = response.json()["data"]["user_stories"]
    assert len(stories) >= 1
    for story in stories:
        assert isinstance(story["acceptance_criteria"], list)
        assert len(story["acceptance_criteria"]) > 0
        assert all(isinstance(c, str) for c in story["acceptance_criteria"])


def test_acceptance_criteria_match_llm_structured_output(
    make_client: Callable[..., TestClient],
) -> None:
    """A2: the criteria list returned by the LLM is propagated verbatim into the response."""
    expected_criteria = [
        "The user can enter valid credentials.",
        "The system rejects empty passwords.",
        "The session persists for at least 30 minutes.",
    ]

    class CustomLLM:
        async def generate(self, prompt: str) -> str:
            return '["As a user, I want to log in so that I can access my account."]'

        async def generate_structured[T: BaseModel](
            self, prompt: str, response_format: type[T]
        ) -> T:
            return response_format(
                user_story="As a user, I want to log in so that I can access my account.",
                criteria=expected_criteria,
            )

    client = make_client(llm=CustomLLM())
    response = client.post("/user-stories/", json=_VALID_PAYLOAD)

    assert response.status_code == status.HTTP_201_CREATED
    stories = response.json()["data"]["user_stories"]
    assert stories[0]["acceptance_criteria"] == expected_criteria


def test_multiple_user_stories_each_get_their_own_criteria(
    make_client: Callable[..., TestClient],
) -> None:
    """A3: with N stories, generate_structured is invoked N times and each story keeps its own criteria."""
    stories_texts = [
        "As a user, I want feature A.",
        "As a user, I want feature B.",
        "As a user, I want feature C.",
    ]

    class MultiStoryLLM:
        def __init__(self) -> None:
            self.structured_calls = 0

        async def generate(self, prompt: str) -> str:
            import json as _json

            return _json.dumps(stories_texts)

        async def generate_structured[T: BaseModel](
            self, prompt: str, response_format: type[T]
        ) -> T:
            self.structured_calls += 1
            return response_format(
                user_story=f"story-{self.structured_calls}",
                criteria=[f"criterion-for-{self.structured_calls}"],
            )

    class MultiStoryRepo:
        async def save(self, user_stories: list[UserStory]) -> list[UserStory]:
            return [
                UserStory(id=idx + 1, text=us.text)
                for idx, us in enumerate(user_stories)
            ]

        async def update(self, user_story_id: int, data: dict) -> UserStory | None:
            return UserStory(
                id=user_story_id,
                text=stories_texts[user_story_id - 1],
                acceptance_criteria=data["acceptance_criteria"],
            )

    llm = MultiStoryLLM()
    client = make_client(llm=llm, repo=MultiStoryRepo())

    response = client.post("/user-stories/", json=_VALID_PAYLOAD)

    assert response.status_code == status.HTTP_201_CREATED
    stories = response.json()["data"]["user_stories"]
    assert len(stories) == 3
    assert llm.structured_calls == 3
    assert stories[0]["acceptance_criteria"] == ["criterion-for-1"]
    assert stories[1]["acceptance_criteria"] == ["criterion-for-2"]
    assert stories[2]["acceptance_criteria"] == ["criterion-for-3"]


def test_user_story_skipped_when_repository_update_returns_none(
    make_client: Callable[..., TestClient],
) -> None:
    """A4: documents the current TODO behaviour — stories whose update() returns None are dropped."""

    class TwoStoryLLM:
        async def generate(self, prompt: str) -> str:
            return '["Story one.", "Story two."]'

        async def generate_structured[T: BaseModel](
            self, prompt: str, response_format: type[T]
        ) -> T:
            return response_format(user_story="x", criteria=["c"])

    class PartialUpdateRepo:
        async def save(self, user_stories: list[UserStory]) -> list[UserStory]:
            return [
                UserStory(id=idx + 1, text=us.text)
                for idx, us in enumerate(user_stories)
            ]

        async def update(self, user_story_id: int, data: dict) -> UserStory | None:
            if user_story_id == 2:
                return None
            return UserStory(
                id=user_story_id,
                text="Story one.",
                acceptance_criteria=data["acceptance_criteria"],
            )

    client = make_client(llm=TwoStoryLLM(), repo=PartialUpdateRepo())

    response = client.post("/user-stories/", json=_VALID_PAYLOAD)

    assert response.status_code == status.HTTP_201_CREATED
    stories = response.json()["data"]["user_stories"]
    assert len(stories) == 1
    assert stories[0]["id"] == 1


def test_empty_criteria_list_is_returned_as_empty_array(
    make_client: Callable[..., TestClient],
) -> None:
    """A5: when the LLM returns criteria=[], the response carries [], not null."""

    class EmptyCriteriaLLM:
        async def generate(self, prompt: str) -> str:
            return '["As a user, I want to log in so that I can access my account."]'

        async def generate_structured[T: BaseModel](
            self, prompt: str, response_format: type[T]
        ) -> T:
            return response_format(
                user_story="As a user, I want to log in so that I can access my account.",
                criteria=[],
            )

    client = make_client(llm=EmptyCriteriaLLM())
    response = client.post("/user-stories/", json=_VALID_PAYLOAD)

    assert response.status_code == status.HTTP_201_CREATED
    stories = response.json()["data"]["user_stories"]
    assert stories[0]["acceptance_criteria"] == []


def test_no_acceptance_criteria_calls_when_no_user_stories(
    make_client: Callable[..., TestClient],
) -> None:
    """A6: an empty story list short-circuits — generate_structured and update are never called."""

    class EmptyStoriesLLM:
        def __init__(self) -> None:
            self.structured_calls = 0

        async def generate(self, prompt: str) -> str:
            return "[]"

        async def generate_structured[T: BaseModel](
            self, prompt: str, response_format: type[T]
        ) -> T:
            self.structured_calls += 1
            return response_format(user_story="x", criteria=["c"])

    class CountingRepo:
        def __init__(self) -> None:
            self.update_calls = 0

        async def save(self, user_stories: list[UserStory]) -> list[UserStory]:
            return []

        async def update(self, user_story_id: int, data: dict) -> UserStory | None:
            self.update_calls += 1
            return None

    llm = EmptyStoriesLLM()
    repo = CountingRepo()
    client = make_client(llm=llm, repo=repo)

    response = client.post("/user-stories/", json=_VALID_PAYLOAD)

    assert response.status_code == status.HTTP_201_CREATED
    assert response.json()["data"]["user_stories"] == []
    assert llm.structured_calls == 0
    assert repo.update_calls == 0
