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


def generate(client: TestClient) -> str:
    body = {
        "payload": {
            "requirements": [make_requirement_payload()],
            "user_stories": [make_user_story_payload()],
            "llm": {"provider": "openai", "model": "gpt-5.4-mini"},
        }
    }
    return client.post("/wireframes/", json=body).json()["data"]["run_id"]


def test_get_wireframe_returns_a_saved_run(
    make_client: Callable[..., TestClient],
    wireframe_repo: InMemoryWireframeRepository,
) -> None:
    client = make_client(llm=FakeWireframeLLM())
    run_id = generate(client)

    response = client.get(f"/wireframes/{run_id}")

    assert response.status_code == 200
    data = response.json()["data"]
    assert set(data) == {
        "run_id",
        "parent_run_id",
        "errors_total",
        "feedback_requests",
        "summary",
        "diagrams",
        "suggestions",
        "skeleton",
    }
    assert data["run_id"] == run_id
    assert data["parent_run_id"] is None
    assert data["errors_total"] == 0
    assert data["summary"]["app_name"] == "Shop"
    assert data["skeleton"] == make_skeleton().model_dump(mode="json")


def test_get_wireframe_in_full_adds_what_serves_to_audit_the_run(
    make_client: Callable[..., TestClient],
    wireframe_repo: InMemoryWireframeRepository,
) -> None:
    client = make_client(llm=FakeWireframeLLM())
    run_id = generate(client)

    response = client.get(f"/wireframes/{run_id}", params={"detail": "full"})

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["skeleton"] == make_skeleton().model_dump(mode="json")
    assert data["feedback"] is None
    assert data["validation_issues"] == []
    assert data["judgement"] == make_judgement().model_dump(mode="json")
    assert data["navigation"]["reachable_without_sign_in"] == ["SCR-001", "SCR-002"]
    assert [journey["id"] for journey in data["navigation"]["journeys"]] == ["JRN-1"]


def test_get_wireframe_rejects_an_unknown_detail(
    make_client: Callable[..., TestClient],
    wireframe_repo: InMemoryWireframeRepository,
) -> None:
    client = make_client(llm=FakeWireframeLLM())
    run_id = generate(client)

    response = client.get(f"/wireframes/{run_id}", params={"detail": "everything"})

    assert response.status_code == 422


def test_get_wireframe_of_an_unknown_run_is_not_found(
    make_client: Callable[..., TestClient],
    wireframe_repo: InMemoryWireframeRepository,
) -> None:
    client = make_client()

    response = client.get("/wireframes/does-not-exist")

    assert response.status_code == 404
    assert response.json()["details"] == {"run_id": "does-not-exist"}
