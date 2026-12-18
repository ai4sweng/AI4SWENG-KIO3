from collections.abc import Callable

import pytest
from fastapi.testclient import TestClient

from src.features.wireframe.domain_models.feedback import FeedbackRequestStatus
from src.features.wireframe.structured_output import WireframeFeedbackRefinement
from tests.features.wireframe.factories import (
    FakeWireframeLLM,
    make_feedback_request,
    make_requirement_payload,
    make_skeleton,
    make_user_story_payload,
)

pytestmark = pytest.mark.usefixtures("wireframe_repo")

LLM = {"provider": "openai", "model": "gpt-5.4-mini"}


def refining_llm(
    *request_texts: str,
    app_name: str = "Storefront",
    status: FeedbackRequestStatus = FeedbackRequestStatus.applied,
) -> FakeWireframeLLM:
    return FakeWireframeLLM(
        refinement=WireframeFeedbackRefinement(
            requests=[
                make_feedback_request(f"FB-{position}", text, status)
                for position, text in enumerate(request_texts, start=1)
            ],
            skeleton=make_skeleton().model_copy(update={"app_name": app_name}),
        )
    )


def generate(client: TestClient) -> str:
    body = {
        "payload": {
            "requirements": [make_requirement_payload()],
            "user_stories": [make_user_story_payload()],
            "llm": LLM,
        }
    }
    return client.post("/wireframes/", json=body).json()["data"]["run_id"]


def refine(client: TestClient, run_id: str, feedback: str):
    body = {"payload": {"feedback": feedback, "llm": LLM}}
    return client.post(f"/wireframes/{run_id}/refinements", json=body)


# -------------------------
# A refinement is a new run
# -------------------------


def test_refining_a_run_returns_the_new_run_and_its_requests(
    make_client: Callable[..., TestClient],
) -> None:
    client = make_client(llm=refining_llm("Rename the application to Storefront."))
    parent_run_id = generate(client)

    response = refine(client, parent_run_id, "Call it Storefront.")

    assert response.status_code == 201
    data = response.json()["data"]
    assert data["run_id"] != parent_run_id
    assert data["parent_run_id"] == parent_run_id
    assert data["errors_total"] == 0
    assert data["feedback_requests"] == [
        {
            "id": "FB-1",
            "text": "Rename the application to Storefront.",
            "status": "applied",
            "explanation": "SCR-001 was changed for it.",
        }
    ]


def test_the_refined_run_can_be_read_with_its_history(
    make_client: Callable[..., TestClient],
) -> None:
    client = make_client(llm=refining_llm("Rename the application to Storefront."))
    parent_run_id = generate(client)
    run_id = refine(client, parent_run_id, "Call it Storefront.").json()["data"][
        "run_id"
    ]

    refined = client.get(f"/wireframes/{run_id}", params={"detail": "full"}).json()[
        "data"
    ]
    parent = client.get(f"/wireframes/{parent_run_id}").json()["data"]

    assert refined["skeleton"]["app_name"] == "Storefront"
    assert refined["summary"]["app_name"] == "Storefront"
    assert refined["parent_run_id"] == parent_run_id
    assert refined["feedback"] == "Call it Storefront."
    assert refined["judgement"] is None
    # The parent is untouched and has no history of its own.
    assert parent["skeleton"]["app_name"] == "Shop"
    assert parent["parent_run_id"] is None
    assert parent["feedback_requests"] == []


# -------------------------
# What is rejected
# -------------------------


def test_refining_an_unknown_run_is_not_found(
    make_client: Callable[..., TestClient],
) -> None:
    client = make_client(llm=refining_llm("Rename the application."))

    response = refine(client, "does-not-exist", "Call it Storefront.")

    assert response.status_code == 404


def test_empty_feedback_is_rejected(
    make_client: Callable[..., TestClient],
) -> None:
    client = make_client(llm=refining_llm("Rename the application."))
    parent_run_id = generate(client)

    response = refine(client, parent_run_id, "")

    assert response.status_code == 422


def test_feedback_that_asks_for_no_change_is_rejected(
    make_client: Callable[..., TestClient],
) -> None:
    client = make_client(llm=refining_llm())
    parent_run_id = generate(client)

    response = refine(client, parent_run_id, "Looks good to me.")

    assert response.status_code == 422
    assert "does not ask for any change" in response.json()["message"]


def test_feedback_the_wireframe_already_satisfies_says_where(
    make_client: Callable[..., TestClient],
) -> None:
    client = make_client(
        llm=refining_llm(
            "Make sign in reachable from the storefront.",
            app_name="Shop",
            status=FeedbackRequestStatus.already_satisfied,
        )
    )
    parent_run_id = generate(client)

    response = refine(client, parent_run_id, "Sign in from the storefront, please.")

    assert response.status_code == 422
    body = response.json()
    assert body["message"] == "The wireframe already does what the feedback asks for."
    assert body["details"]["feedback_requests"][0]["status"] == "already_satisfied"
