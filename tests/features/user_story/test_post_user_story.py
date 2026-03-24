from fastapi import status
from fastapi.testclient import TestClient

from main import app


def test_post_user_story_success(client: TestClient) -> None:
    """POST /user-story/ with a valid payload returns 201 and user stories."""
    payload = {"text": "As a user, I want to log in so that I can access my account."}

    response = client.post("/user-story/", json=payload)

    assert response.status_code == status.HTTP_201_CREATED
    body = response.json()
    assert "user_stories" in body
    assert len(body["user_stories"]) == 1
    story = body["user_stories"][0]
    assert story["id"] == "0"  # enumerate-based mock: first item gets index 0
    assert payload["text"] in story["text"]


def test_post_user_story_missing_field(client: TestClient) -> None:
    """POST /user-story/ without the required `text` field returns 422."""
    response = client.post("/user-story/", json={})
    assert response.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT


def test_post_user_story_unauthorized() -> None:
    """POST /user-story/ without a valid API key returns 401."""
    # Use a client where the auth dependency is NOT overridden.
    # The real _with_authentication will reject any request missing the key.
    app.dependency_overrides.clear()
    with TestClient(app, raise_server_exceptions=False) as c:
        response = c.post("/user-story/", json={"text": "some feature"})

    assert response.status_code == status.HTTP_401_UNAUTHORIZED
