from collections.abc import Callable

from fastapi.testclient import TestClient

from tests.features.wireframe.factories import (
    FakeWireframeLLM,
    InMemoryWireframeRepository,
    make_judgement,
    make_requirement_payload,
    make_skeleton,
    make_user_story_payload,
)


def test_get_wireframe_returns_a_saved_run(
    make_client: Callable[..., TestClient],
    wireframe_repo: InMemoryWireframeRepository,
) -> None:
    client = make_client(llm=FakeWireframeLLM())
    body = {
        "payload": {
            "requirements": [make_requirement_payload()],
            "user_stories": [make_user_story_payload()],
            "llm": {"provider": "openai", "model": "gpt-5.4-mini"},
        }
    }
    run_id = client.post("/wireframes/", json=body).json()["data"]["run_id"]

    response = client.get(f"/wireframes/{run_id}")

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["run_id"] == run_id
    assert data["errors_total"] == 0
    assert data["skeleton"] == make_skeleton().model_dump(mode="json")
    assert data["validation_issues"] == []
    assert data["judgement"] == make_judgement().model_dump(mode="json")


def test_get_wireframe_of_an_unknown_run_is_not_found(
    make_client: Callable[..., TestClient],
    wireframe_repo: InMemoryWireframeRepository,
) -> None:
    client = make_client()

    response = client.get("/wireframes/does-not-exist")

    assert response.status_code == 404
    assert response.json()["details"] == {"run_id": "does-not-exist"}
