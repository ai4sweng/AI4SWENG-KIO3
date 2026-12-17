from collections.abc import Callable

import pytest
from fastapi.testclient import TestClient

from tests.features.wireframe.factories import (
    FakeWireframeLLM,
    InMemoryWireframeRepository,
    make_requirement_payload,
    make_user_story_payload,
)


pytestmark = pytest.mark.usefixtures("wireframe_repo")


def request_body(**overrides) -> dict:
    payload = {
        "requirements": [make_requirement_payload()],
        "user_stories": [make_user_story_payload()],
        "llm": {"provider": "openai", "model": "gpt-5.4-mini"},
    }
    return {"payload": {**payload, **overrides}}


def test_post_wireframes_returns_the_run_and_its_error_count(
    make_client: Callable[..., TestClient],
    wireframe_repo: InMemoryWireframeRepository,
) -> None:
    client = make_client(llm=FakeWireframeLLM())

    response = client.post("/wireframes/", json=request_body())

    assert response.status_code == 201
    data = response.json()["data"]
    assert set(data) == {
        "run_id",
        "errors_total",
        "summary",
        "diagrams",
        "suggestions",
    }
    assert data["errors_total"] == 0
    assert data["summary"]["app_name"] == "Shop"
    assert (
        data["diagrams"][0]["url"] == f"/wireframes/{data['run_id']}/diagrams/site-map"
    )
    assert data["suggestions"] == []
    assert [w.run_id for w in wireframe_repo.saved] == [data["run_id"]]


def test_post_wireframes_rejects_a_requirement_without_ref(
    make_client: Callable[..., TestClient],
) -> None:
    client = make_client(llm=FakeWireframeLLM())
    requirement = make_requirement_payload()
    del requirement["ref"]

    response = client.post(
        "/wireframes/", json=request_body(requirements=[requirement])
    )

    assert response.status_code == 422


def test_post_wireframes_rejects_a_blank_title(
    make_client: Callable[..., TestClient],
) -> None:
    client = make_client(llm=FakeWireframeLLM())

    response = client.post(
        "/wireframes/",
        json=request_body(requirements=[make_requirement_payload(title="  ")]),
    )

    assert response.status_code == 422
    assert response.json()["type"] == "validation.error"
