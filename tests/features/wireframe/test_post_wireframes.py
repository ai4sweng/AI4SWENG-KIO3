from collections.abc import Iterator

import pytest
from fastapi import status
from fastapi.testclient import TestClient

from main import app
from src.core.authentication import _with_authentication
from src.core.config import read_config
from src.features.wireframe.schemas import GenerateWireframesIn
from tests.features.wireframe.factories import ARTIFACTS, make_config

_REQUIREMENTS = [
    {
        "id": "REQ-1",
        "summary": "Log in",
        "description": "The system shall let customers log in with email and password.",
    }
]


@pytest.fixture
def client(pipeline_calls: list[GenerateWireframesIn]) -> Iterator[TestClient]:
    app.dependency_overrides[read_config] = lambda: make_config()
    app.dependency_overrides[_with_authentication] = lambda: None

    with TestClient(app) as c:
        yield c

    app.dependency_overrides.clear()


def test_post_wireframes_returns_201_with_the_run_summary(
    client: TestClient,
    pipeline_calls: list[GenerateWireframesIn],
) -> None:
    response = client.post(
        "/wireframes/", json={"payload": {"requirements": _REQUIREMENTS}}
    )

    assert response.status_code == status.HTTP_201_CREATED
    assert response.json()["data"] == ARTIFACTS
    [call] = pipeline_calls
    assert (call.provider, call.model, call.api_key) == (
        "openai",
        "gpt-5.4-mini",
        "sk-openai",
    )


def test_post_wireframes_passes_the_generation_settings(
    client: TestClient,
    pipeline_calls: list[GenerateWireframesIn],
) -> None:
    payload = {
        "requirements": _REQUIREMENTS,
        "temperature": 0.2,
        "n_candidates": 2,
        "use_constraints": False,
        "max_refinement_rounds": 0,
    }

    response = client.post("/wireframes/", json={"payload": payload})

    assert response.status_code == status.HTTP_201_CREATED
    [call] = pipeline_calls
    assert (call.temperature, call.n_candidates) == (0.2, 2)
    assert (call.use_constraints, call.max_refinement_rounds) == (False, 0)


def test_post_wireframes_gemini_without_key_returns_422(
    client: TestClient,
    pipeline_calls: list[GenerateWireframesIn],
) -> None:
    payload = {"requirements": _REQUIREMENTS, "provider": "gemini"}

    response = client.post("/wireframes/", json={"payload": payload})

    assert response.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
    assert "GEMINI_API_KEY" in response.json()["message"]
    assert pipeline_calls == []


def test_post_wireframes_unknown_provider_returns_422(
    client: TestClient,
    pipeline_calls: list[GenerateWireframesIn],
) -> None:
    payload = {"requirements": _REQUIREMENTS, "provider": "mistral"}

    response = client.post("/wireframes/", json={"payload": payload})

    assert response.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
    assert pipeline_calls == []


@pytest.mark.parametrize(
    "invalid",
    [
        {"id": "12"},
        {"summary": "  "},
        {"type": "feature"},
        {"priority": "high"},
    ],
    ids=["id-without-REQ-prefix", "blank-summary", "unknown-type", "unknown-priority"],
)
def test_post_wireframes_invalid_requirement_returns_422(
    client: TestClient,
    pipeline_calls: list[GenerateWireframesIn],
    invalid: dict[str, str],
) -> None:
    requirement = {**_REQUIREMENTS[0], **invalid}

    response = client.post(
        "/wireframes/", json={"payload": {"requirements": [requirement]}}
    )

    assert response.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
    assert pipeline_calls == []
