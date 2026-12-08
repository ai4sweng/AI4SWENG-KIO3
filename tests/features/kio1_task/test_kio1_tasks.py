import hashlib
import json
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

import pytest
from fastapi import status
from fastapi.testclient import TestClient

from main import app
from src.core.config import Config, read_config
from src.core.exceptions.base import ValidationException
from src.features.kio1_task import controller as kio1_controller_module
from src.features.kio1_task.models import Kio1TaskExecution
from src.features.requirement.models import Requirement
from src.features.requirement.schemas import RequirementOut, RequirementsOut
from src.features.user_story.models import UserStory
from src.features.user_story.schemas import (
    AcceptanceCriteriaForStoryOut,
    GenerateAcceptanceCriteriaAggregateOut,
    GenerateUserStoriesOut,
    UserStoryOut,
)
from src.kiotool.agent import TOOL_MAP, AsyncFunc, Tool, ToolDependencies
from src.services.llm_factory import LLMFactory
from src.services.repositories.kio1_task_repository import Kio1TaskRepository
from src.services.repositories.nf_requirement_repository import NFRequirementRepository
from src.services.repositories.requirement_repository import RequirementRepository
from src.services.repositories.user_story_repository import UserStoryRepository
from src.services.session.in_memory_session import _IN_MEMORY_SESSION

ToolFn = AsyncFunc[[ToolDependencies, str], Any]


class InMemoryKio1TaskRepository:
    """Test double mimicking atomic Postgres idempotency reservation."""

    def __init__(self) -> None:
        self.records: dict[str, Kio1TaskExecution] = {}

    async def reserve(
        self, execution: Kio1TaskExecution
    ) -> tuple[bool, Kio1TaskExecution]:
        existing = self.records.get(execution.idempotency_key)
        if existing is not None:
            return False, existing
        self.records[execution.idempotency_key] = execution
        return True, execution

    async def complete(
        self,
        idempotency_key: str,
        status: str,
        response_payload: dict[str, Any],
    ) -> None:
        record = self.records[idempotency_key]
        record.status = status
        record.response_payload = response_payload

    async def get(self, idempotency_key: str) -> Kio1TaskExecution | None:
        return self.records.get(idempotency_key)


@dataclass
class _PlanResult:
    output: list[str]


class _FakePlanAgent:
    def __init__(self, plan: list[str]) -> None:
        self.plan = plan
        self.prompts: list[str] = []

    async def run(self, prompt: str) -> _PlanResult:
        self.prompts.append(prompt)
        return _PlanResult(self.plan)


def _future_deadline(seconds: int = 60) -> str:
    return (datetime.now(timezone.utc) + timedelta(seconds=seconds)).isoformat()


def _make_payload(
    *,
    workflow_id: str = "wf-123",
    step_id: str = "s1",
    agent_id: str = "KIO3",
    capability: str = "generate_user_stories",
    capabilities: list[str] | None = None,
    task: str = "Build a library book reservation system.",
    data: dict[str, Any] | None = None,
    dependency_results: dict[str, Any] | None = None,
    deadline_at: str | None = None,
    idempotency_key: str | None = None,
) -> dict[str, Any]:
    semantic: dict[str, Any] = {
        "workflow_id": workflow_id,
        "step_id": step_id,
        "agent_id": agent_id,
        "capability": capability,
        "task": task,
        "data": data if data is not None else {},
        "dependency_results": dependency_results
        if dependency_results is not None
        else {},
    }
    if capabilities is not None:
        semantic["capabilities"] = capabilities

    computed_key = (
        idempotency_key
        if idempotency_key is not None
        else hashlib.sha256(
            json.dumps(semantic, sort_keys=True, allow_nan=False).encode("utf-8")
        ).hexdigest()
    )
    return {
        "schema_version": "1.0",
        **semantic,
        "idempotency_key": computed_key,
        "deadline_at": deadline_at or _future_deadline(),
    }


def _headers(payload: dict[str, Any], token: str | None = None) -> dict[str, str]:
    headers = {
        "Content-Type": "application/json",
        "Idempotency-Key": str(payload.get("idempotency_key", "")),
    }
    if token is not None:
        headers["Authorization"] = f"Bearer {token}"
    return headers


@pytest.fixture
def task_repo() -> InMemoryKio1TaskRepository:
    return InMemoryKio1TaskRepository()


@pytest.fixture
def client(task_repo: InMemoryKio1TaskRepository) -> Iterator[TestClient]:
    _IN_MEMORY_SESSION.clear()
    for dependency in (
        LLMFactory,
        UserStoryRepository,
        RequirementRepository,
        NFRequirementRepository,
    ):
        app.dependency_overrides[dependency] = lambda: None
    app.dependency_overrides[Kio1TaskRepository] = lambda: task_repo

    with TestClient(app) as c:
        yield c

    app.dependency_overrides.clear()
    _IN_MEMORY_SESSION.clear()


def _use_plan(
    monkeypatch: pytest.MonkeyPatch, steps: dict[str, ToolFn]
) -> _FakePlanAgent:
    for name, fn in steps.items():
        monkeypatch.setitem(TOOL_MAP, name, Tool(name=name, description=name, fn=fn))
    agent = _FakePlanAgent(list(steps))
    monkeypatch.setattr(kio1_controller_module, "get_plan_agent", lambda: agent)
    return agent


def test_health_endpoint_returns_200_without_redirect(client: TestClient) -> None:
    response = client.get("/health", follow_redirects=False)
    assert response.status_code == status.HTTP_200_OK
    assert response.json() == {"status": "ok", "agent_id": "KIO3"}


def test_kio1_task_repository_has_no_fastapi_query_params() -> None:
    import inspect

    sig = inspect.signature(Kio1TaskRepository.__init__)
    assert list(sig.parameters) == ["self"]


def test_tasks_protocol_framing_checks(client: TestClient) -> None:
    payload = _make_payload()

    # Non-JSON Content-Type -> 415
    res = client.post(
        "/tasks",
        content=json.dumps(payload),
        headers={
            "Content-Type": "text/plain",
            "Idempotency-Key": payload["idempotency_key"],
        },
        follow_redirects=False,
    )
    assert res.status_code == status.HTTP_415_UNSUPPORTED_MEDIA_TYPE

    # Empty body -> 400
    res = client.post(
        "/tasks",
        content=b"",
        headers=_headers(payload),
        follow_redirects=False,
    )
    assert res.status_code == status.HTTP_400_BAD_REQUEST

    # Oversized body (> 1 MiB) -> 413
    oversized = b" " * (1024 * 1024 + 1)
    res = client.post(
        "/tasks",
        content=oversized,
        headers=_headers(payload),
        follow_redirects=False,
    )
    assert res.status_code == status.HTTP_413_CONTENT_TOO_LARGE

    # Mismatched Idempotency-Key header -> 400
    res = client.post(
        "/tasks",
        json=payload,
        headers={"Content-Type": "application/json", "Idempotency-Key": "wrong-key"},
        follow_redirects=False,
    )
    assert res.status_code == status.HTTP_400_BAD_REQUEST

    # Wrong agent_id -> 400
    wrong_agent = _make_payload(agent_id="KIO7")
    res = client.post(
        "/tasks",
        json=wrong_agent,
        headers=_headers(wrong_agent),
        follow_redirects=False,
    )
    assert res.status_code == status.HTTP_400_BAD_REQUEST

    # Unsupported schema_version -> 400
    wrong_version = {**_make_payload(), "schema_version": "2.0"}
    res = client.post(
        "/tasks",
        json=wrong_version,
        headers=_headers(wrong_version),
        follow_redirects=False,
    )
    assert res.status_code == status.HTTP_400_BAD_REQUEST

    # Forbidden `endpoint` field in payload -> 400
    with_endpoint = {**_make_payload(), "endpoint": "http://evil.local/tasks"}
    res = client.post(
        "/tasks",
        json=with_endpoint,
        headers=_headers(with_endpoint),
        follow_redirects=False,
    )
    assert res.status_code == status.HTTP_400_BAD_REQUEST


def test_optional_bearer_token_enforcement(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    base_config = read_config()
    secured_config = Config(
        **{**base_config.model_dump(), "KIO1_BEARER_TOKEN": "super-secret-token"}
    )
    app.dependency_overrides[read_config] = lambda: secured_config

    async def _gen_stories(
        deps: ToolDependencies, session_id: str
    ) -> GenerateUserStoriesOut:
        stories = [UserStory(id=1, text="As a user, I want to reserve books.")]
        deps.session.store_value(session_id, "user_stories", stories)
        return GenerateUserStoriesOut.from_user_stories(stories)

    _use_plan(monkeypatch, {"generate_user_stories": _gen_stories})
    payload = _make_payload()

    # Missing token -> 401
    res = client.post("/tasks", json=payload, headers=_headers(payload))
    assert res.status_code == status.HTTP_401_UNAUTHORIZED

    # Wrong token -> 401
    res = client.post("/tasks", json=payload, headers=_headers(payload, token="wrong"))
    assert res.status_code == status.HTTP_401_UNAUTHORIZED

    # Valid token -> 200
    res = client.post(
        "/tasks", json=payload, headers=_headers(payload, token="super-secret-token")
    )
    assert res.status_code == status.HTTP_200_OK
    assert res.json()["status"] == "succeeded"


def test_workflow_id_reused_as_session_id_across_steps(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen_sessions: list[str] = []

    async def _gen_stories(
        deps: ToolDependencies, session_id: str
    ) -> GenerateUserStoriesOut:
        seen_sessions.append(session_id)
        text = deps.session.get_value(session_id, "text", str)
        stories = [UserStory(id=1, text=f"As a user, I want: {text}")]
        deps.session.store_value(session_id, "user_stories", stories)
        return GenerateUserStoriesOut.from_user_stories(stories)

    async def _gen_reqs(deps: ToolDependencies, session_id: str) -> RequirementsOut:
        seen_sessions.append(session_id)
        stories = deps.session.get_value(session_id, "user_stories", list[UserStory])
        assert len(stories) == 1
        req = Requirement(
            id=10,
            ref="SW-FUNC-001",
            title="Reserve book",
            description=f"Derived from {stories[0].text}",
            goal="Allow reservation",
            stakeholders="Member",
            preconditions="Logged in",
            postconditions="Reserved",
            expected_behavior="Book marked reserved",
            trigger="Click reserve",
            inputs="book_id",
            outputs="confirmation",
            extra={},
            text=f"Derived from {stories[0].text}",
        )
        deps.session.store_value(session_id, "requirements", [req])
        return RequirementsOut(requirements=[RequirementOut.model_validate(req)])

    # Step 1: generate_user_stories under wf-shared-42
    _use_plan(monkeypatch, {"generate_user_stories": _gen_stories})
    step1 = _make_payload(
        workflow_id="wf-shared-42",
        step_id="s1",
        capability="generate_user_stories",
        task="Library reservation system",
    )
    res1 = client.post(
        "/tasks", json=step1, headers=_headers(step1), follow_redirects=False
    )
    assert res1.status_code == status.HTTP_200_OK
    body1 = res1.json()
    assert body1["status"] == "succeeded"
    assert body1["workflow_id"] == "wf-shared-42"
    assert body1["step_id"] == "s1"
    assert body1["agent_id"] == "KIO3"
    assert body1["idempotency_key"] == step1["idempotency_key"]
    assert body1["result"]["session_id"] == "wf-shared-42"
    assert len(body1["result"]["user_stories"]) == 1

    # Step 2: generate_requirements under the SAME workflow_id -> reuses session!
    _use_plan(monkeypatch, {"generate_requirements": _gen_reqs})
    step2 = _make_payload(
        workflow_id="wf-shared-42",
        step_id="s2",
        capability="generate_requirements",
        task="Derive functional requirements from the generated user stories.",
    )
    res2 = client.post(
        "/tasks", json=step2, headers=_headers(step2), follow_redirects=False
    )
    assert res2.status_code == status.HTTP_200_OK
    body2 = res2.json()
    assert body2["status"] == "succeeded"
    assert body2["result"]["session_id"] == "wf-shared-42"
    assert body2["result"]["requirements"][0]["ref"] == "SW-FUNC-001"
    assert seen_sessions == ["wf-shared-42", "wf-shared-42"]


def test_context_aware_acceptance_criteria_and_multi_capabilities(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def _gen_stories(
        deps: ToolDependencies, session_id: str
    ) -> GenerateUserStoriesOut:
        stories = [UserStory(id=1, text="As a reader, I want to search books.")]
        deps.session.store_value(session_id, "user_stories", stories)
        return GenerateUserStoriesOut.from_user_stories(stories)

    async def _gen_story_ac(
        deps: ToolDependencies, session_id: str
    ) -> GenerateAcceptanceCriteriaAggregateOut:
        stories = deps.session.get_value(session_id, "user_stories", list[UserStory])
        return GenerateAcceptanceCriteriaAggregateOut(
            results=[
                AcceptanceCriteriaForStoryOut(
                    user_story=UserStoryOut.from_user_story(stories[0]),
                    acceptance_criteria=[
                        "Given a title, when I search, then matching books appear."
                    ],
                )
            ]
        )

    agent = _use_plan(
        monkeypatch,
        {
            "generate_user_stories": _gen_stories,
            "generate_user_story_acceptance_criteria": _gen_story_ac,
        },
    )

    payload = _make_payload(
        workflow_id="wf-multi",
        step_id="s1",
        capability="generate_user_stories",
        capabilities=["generate_user_stories", "generate_acceptance_criteria"],
        task="Create user stories and acceptance criteria for book search.",
    )
    res = client.post("/tasks", json=payload, headers=_headers(payload))
    assert res.status_code == status.HTTP_200_OK
    body = res.json()
    assert body["status"] == "succeeded"
    assert body["result"]["executed_plan"] == [
        "generate_user_stories",
        "generate_user_story_acceptance_criteria",
    ]
    assert "acceptance_criteria" in body["result"]
    assert "`generate_acceptance_criteria` maps to" in agent.prompts[0]


def test_idempotency_replay_conflict_and_in_progress(
    client: TestClient,
    task_repo: InMemoryKio1TaskRepository,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    call_count = 0

    async def _gen_stories(
        deps: ToolDependencies, session_id: str
    ) -> GenerateUserStoriesOut:
        nonlocal call_count
        call_count += 1
        stories = [UserStory(id=1, text="As a user, I want to log in.")]
        return GenerateUserStoriesOut.from_user_stories(stories)

    _use_plan(monkeypatch, {"generate_user_stories": _gen_stories})
    payload = _make_payload(workflow_id="wf-idem", step_id="s1")

    # First call executes once.
    first = client.post("/tasks", json=payload, headers=_headers(payload))
    assert first.status_code == status.HTTP_200_OK
    assert first.json()["status"] == "succeeded"
    assert call_count == 1

    # Duplicate call with a later deadline_at replays stored response without re-running.
    duplicate = {**payload, "deadline_at": _future_deadline(seconds=120)}
    second = client.post("/tasks", json=duplicate, headers=_headers(duplicate))
    assert second.status_code == status.HTTP_200_OK
    assert second.json() == first.json()
    assert call_count == 1

    # Same idempotency_key but different task text -> IDEMPOTENCY_CONFLICT.
    conflicting = {**payload, "task": "Completely different task"}
    conflict_res = client.post(
        "/tasks", json=conflicting, headers=_headers(conflicting)
    )
    assert conflict_res.status_code == status.HTTP_200_OK
    assert conflict_res.json()["status"] == "failed"
    assert conflict_res.json()["error"]["code"] == "IDEMPOTENCY_CONFLICT"

    # Concurrent in-progress duplicate -> 409 Conflict.
    inflight_payload = _make_payload(workflow_id="wf-inflight", step_id="s1")
    task_repo.records[inflight_payload["idempotency_key"]] = Kio1TaskExecution(
        idempotency_key=inflight_payload["idempotency_key"],
        workflow_id="wf-inflight",
        step_id="s1",
        agent_id="KIO3",
        request_hash=hashlib.sha256(
            json.dumps(
                {
                    "workflow_id": "wf-inflight",
                    "step_id": "s1",
                    "agent_id": "KIO3",
                    "capability": "generate_user_stories",
                    "task": inflight_payload["task"],
                    "data": {},
                    "dependency_results": {},
                },
                sort_keys=True,
                allow_nan=False,
            ).encode("utf-8")
        ).hexdigest(),
        status="in_progress",
        response_payload=None,
    )
    inflight_res = client.post(
        "/tasks", json=inflight_payload, headers=_headers(inflight_payload)
    )
    assert inflight_res.status_code == status.HTTP_409_CONFLICT


def test_capability_validation_expired_deadline_and_tool_failure(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Unsupported / disabled demo capabilities -> HTTP 200 status="failed"
    for disabled_cap in (
        "generate_code",
        "generate_wireframes",
        "refine_user_stories",
        "refine_functional_requirements",
        "refine_non_functional_requirements",
    ):
        bad_cap = _make_payload(capability=disabled_cap)
        res = client.post("/tasks", json=bad_cap, headers=_headers(bad_cap))
        assert res.status_code == status.HTTP_200_OK
        assert res.json()["status"] == "failed"
        assert res.json()["error"]["code"] == "UNSUPPORTED_CAPABILITY"

    # Expired deadline_at -> HTTP 200 status="failed" (retryable=True)
    expired = _make_payload(
        step_id="s-expired",
        deadline_at=(datetime.now(timezone.utc) - timedelta(seconds=5)).isoformat(),
    )
    res = client.post("/tasks", json=expired, headers=_headers(expired))
    assert res.status_code == status.HTTP_200_OK
    assert res.json()["status"] == "failed"
    assert res.json()["error"]["code"] == "DEADLINE_EXCEEDED"
    assert res.json()["error"]["retryable"] is True

    # Tool raises ValidationException -> HTTP 200 status="failed"
    async def _failing_tool(deps: ToolDependencies, session_id: str) -> None:
        raise ValidationException(message="Missing user stories in session.")

    _use_plan(monkeypatch, {"generate_requirements": _failing_tool})
    fail_payload = _make_payload(
        workflow_id="wf-fail",
        step_id="s1",
        capability="generate_requirements",
        task="Generate functional requirements",
    )
    res = client.post("/tasks", json=fail_payload, headers=_headers(fail_payload))
    assert res.status_code == status.HTTP_200_OK
    body = res.json()
    assert body["status"] == "failed"
    assert body["error"]["code"] == "VALIDATION_ERROR"
    assert body["error"]["retryable"] is False


def test_data_and_dependency_results_are_accepted_but_ignored(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def _gen_stories(
        deps: ToolDependencies, session_id: str
    ) -> GenerateUserStoriesOut:
        text = deps.session.get_value(session_id, "text", str)
        assert text == "Create user stories for an audit log feature."
        return GenerateUserStoriesOut.from_user_stories(
            [UserStory(id=1, text="As an admin, I want to view audit logs.")]
        )

    agent = _use_plan(monkeypatch, {"generate_user_stories": _gen_stories})
    payload = _make_payload(
        workflow_id="wf-simple",
        step_id="s1",
        capability="generate_user_stories",
        task="Create user stories for an audit log feature.",
        data={"unagreed_field": "ignored"},
        dependency_results={"s0": {"anything": "ignored"}},
    )
    res = client.post("/tasks", json=payload, headers=_headers(payload))
    assert res.status_code == status.HTTP_200_OK
    assert res.json()["status"] == "succeeded"
    assert "unagreed_field" not in agent.prompts[0]
