import asyncio
import json
import time
from datetime import datetime, timezone
from typing import Any

from loguru import logger

from src.core.dependencies import (
    Kio1TaskRepositoryDep,
    LLMFactoryDep,
    NFRequirementRepositoryDep,
    RequirementRepositoryDep,
    SessionDep,
    UserStoryRepositoryDep,
)
from src.core.exceptions.base import (
    ConflictException,
    KioException,
    ServiceUnavailableException,
)
from src.features.kio1_task.models import Kio1TaskExecution
from src.features.kio1_task.schemas import (
    MAX_PAYLOAD_BYTES,
    SUPPORTED_KIO1_CAPABILITIES,
    Kio1TaskError,
    Kio1TaskRequest,
    Kio1TaskResponse,
)
from src.kiotool.agent import TOOL_MAP, ToolDependencies, get_plan_agent


class Kio1TaskController:
    """Executes KIO1 tasks using only `task`, `capability`/`capabilities`, and `workflow_id`.

    `data` and `dependency_results` are accepted as part of the KIO1 v1 envelope
    and intentionally ignored until cross-KIO schemas are agreed upon.
    """

    def __init__(
        self,
        session: SessionDep,
        llm_factory: LLMFactoryDep,
        user_story_repo: UserStoryRepositoryDep,
        requirement_repo: RequirementRepositoryDep,
        nf_requirement_repo: NFRequirementRepositoryDep,
        task_repo: Kio1TaskRepositoryDep,
    ) -> None:
        self.session = session
        self.llm_factory = llm_factory
        self.user_story_repo = user_story_repo
        self.requirement_repo = requirement_repo
        self.nf_requirement_repo = nf_requirement_repo
        self.task_repo = task_repo

    async def post_task(self, request: Kio1TaskRequest) -> dict[str, Any]:
        started = time.monotonic()
        status_label = "failed"
        try:
            response = await self._handle_task(request)
            status_label = response.status
            return response.to_contract_dict()
        finally:
            duration_ms = int((time.monotonic() - started) * 1000)
            logger.info(
                "KIO1 task finished: workflow_id={} step_id={} agent_id={} status={} duration_ms={}",
                request.workflow_id,
                request.step_id,
                request.agent_id,
                status_label,
                duration_ms,
            )

    async def _handle_task(self, request: Kio1TaskRequest) -> Kio1TaskResponse:
        capabilities_error = self._validate_capabilities(request)
        if capabilities_error is not None:
            return self._failed(request, capabilities_error)

        deadline_utc, deadline_error = self._parse_deadline(request.deadline_at)
        if deadline_error is not None:
            return self._failed(request, deadline_error)
        assert deadline_utc is not None

        request_hash = request.semantic_hash()
        reserved, existing = await self.task_repo.reserve(
            Kio1TaskExecution(
                idempotency_key=request.idempotency_key,
                workflow_id=request.workflow_id,
                step_id=request.step_id,
                agent_id=request.agent_id,
                request_hash=request_hash,
                status="in_progress",
                response_payload=None,
            )
        )

        if not reserved:
            return self._handle_duplicate(request, request_hash, existing)

        if self._remaining_seconds(deadline_utc) <= 0:
            response = self._failed(
                request,
                Kio1TaskError(
                    code="DEADLINE_EXCEEDED",
                    message="Task deadline_at had already passed before execution started.",
                    retryable=True,
                ),
            )
            await self.task_repo.complete(
                request.idempotency_key, response.status, response.to_contract_dict()
            )
            return response

        response = await self._execute_task(request, deadline_utc)
        response = self._enforce_response_size_limit(request, response)
        await self.task_repo.complete(
            request.idempotency_key, response.status, response.to_contract_dict()
        )
        return response

    def _handle_duplicate(
        self,
        request: Kio1TaskRequest,
        request_hash: str,
        existing: Kio1TaskExecution,
    ) -> Kio1TaskResponse:
        if existing.request_hash != request_hash:
            return self._failed(
                request,
                Kio1TaskError(
                    code="IDEMPOTENCY_CONFLICT",
                    message="Idempotency key was already used with different task inputs.",
                    retryable=False,
                ),
            )

        if existing.status == "in_progress":
            raise ConflictException(
                message="A task with this idempotency key is already in progress.",
                details={
                    "workflow_id": request.workflow_id,
                    "step_id": request.step_id,
                },
            )

        if existing.response_payload is not None:
            return Kio1TaskResponse.model_validate(existing.response_payload)

        return self._failed(
            request,
            Kio1TaskError(
                code="INTERNAL_ERROR",
                message="Stored idempotency record is missing its terminal response.",
                retryable=False,
            ),
        )

    async def _execute_task(
        self,
        request: Kio1TaskRequest,
        deadline_utc: datetime,
    ) -> Kio1TaskResponse:
        # Use workflow_id directly as KIO3's session_id.
        session_id = self._ensure_workflow_session(request.workflow_id)
        self.session.store_value(session_id, "prompt", request.task)
        if not self._session_has_key(session_id, "text"):
            self.session.store_value(session_id, "text", request.task)

        deps = ToolDependencies(
            self.session,
            self.llm_factory,
            self.user_story_repo,
            self.requirement_repo,
            self.nf_requirement_repo,
        )

        planner_prompt = self._build_planner_prompt(request)

        try:
            plan_result = await asyncio.wait_for(
                get_plan_agent().run(planner_prompt),
                timeout=max(self._remaining_seconds(deadline_utc), 0.001),
            )
        except TimeoutError:
            return self._failed(
                request,
                Kio1TaskError(
                    code="DEADLINE_EXCEEDED",
                    message="Task exceeded deadline_at during planning.",
                    retryable=True,
                ),
            )
        except Exception as exc:
            logger.opt(exception=exc).error(
                "KIO1 planner failed: workflow_id={} step_id={}",
                request.workflow_id,
                request.step_id,
            )
            return self._failed(
                request,
                Kio1TaskError(
                    code="PLANNING_FAILED",
                    message=f"Planning failed: {type(exc).__name__}: {exc}",
                    retryable=True,
                ),
            )

        effective_plan = [name for name in plan_result.output if name != "unknown_tool"]
        logger.info(
            "KIO1 agent plan: workflow_id={} step_id={} plan={}",
            request.workflow_id,
            request.step_id,
            effective_plan,
        )
        if not effective_plan:
            return self._failed(
                request,
                Kio1TaskError(
                    code="UNSUPPORTED_TASK",
                    message="No suitable KIO3 tools could be planned for this task.",
                    retryable=False,
                ),
            )

        result_payload: dict[str, Any] = {
            "session_id": session_id,
            "executed_plan": effective_plan,
        }

        for tool_name in effective_plan:
            remaining = self._remaining_seconds(deadline_utc)
            if remaining <= 0:
                return self._failed(
                    request,
                    Kio1TaskError(
                        code="DEADLINE_EXCEEDED",
                        message=f"Task exceeded deadline_at before running {tool_name}.",
                        retryable=True,
                    ),
                )

            tool = TOOL_MAP.get(tool_name)
            if tool is None:
                return self._failed(
                    request,
                    Kio1TaskError(
                        code="UNKNOWN_TOOL",
                        message=f"Planned tool '{tool_name}' is not registered.",
                        retryable=False,
                    ),
                )

            try:
                tool_result = await asyncio.wait_for(
                    tool.fn(deps, session_id),
                    timeout=remaining,
                )
            except TimeoutError:
                return self._failed(
                    request,
                    Kio1TaskError(
                        code="DEADLINE_EXCEEDED",
                        message=f"Task exceeded deadline_at while running {tool_name}.",
                        retryable=True,
                    ),
                )
            except KioException as exc:
                logger.opt(exception=exc).error(
                    "KIO1 tool failed: workflow_id={} step_id={} tool={}",
                    request.workflow_id,
                    request.step_id,
                    tool_name,
                )
                return self._failed(
                    request,
                    Kio1TaskError(
                        code=exc.type.name,
                        message=f"{tool_name}: {exc.message}",
                        retryable=isinstance(exc, ServiceUnavailableException),
                    ),
                )
            except Exception as exc:
                logger.opt(exception=exc).error(
                    "KIO1 tool crashed: workflow_id={} step_id={} tool={}",
                    request.workflow_id,
                    request.step_id,
                    tool_name,
                )
                return self._failed(
                    request,
                    Kio1TaskError(
                        code="TOOL_EXECUTION_FAILED",
                        message=f"{tool_name} failed: {type(exc).__name__}: {exc}",
                        retryable=True,
                    ),
                )

            self._record_tool_output(result_payload, tool_name, tool_result)

        return Kio1TaskResponse(
            schema_version=request.schema_version,
            workflow_id=request.workflow_id,
            step_id=request.step_id,
            agent_id=request.agent_id,
            idempotency_key=request.idempotency_key,
            status="succeeded",
            result=result_payload,
        )

    def _build_planner_prompt(self, request: Kio1TaskRequest) -> str:
        requested = request.resolved_capabilities()
        lines = [
            f"Requested capabilities: {', '.join(requested)}",
            f"Task: {request.task}",
        ]
        if "generate_acceptance_criteria" in requested:
            lines.append(
                "Note: `generate_acceptance_criteria` maps to "
                "`generate_user_story_acceptance_criteria` (for user stories) and/or "
                "`generate_requirements_acceptance_criteria` (for functional requirements)."
            )
        return "\n".join(lines)

    def _validate_capabilities(self, request: Kio1TaskRequest) -> Kio1TaskError | None:
        if request.capability not in SUPPORTED_KIO1_CAPABILITIES:
            return Kio1TaskError(
                code="UNSUPPORTED_CAPABILITY",
                message=f"Unsupported capability: '{request.capability}'.",
                retryable=False,
            )

        if request.capabilities is not None:
            if not request.capabilities:
                return Kio1TaskError(
                    code="INVALID_CAPABILITIES",
                    message="capabilities must be a nonempty list when provided.",
                    retryable=False,
                )
            if len(set(request.capabilities)) != len(request.capabilities):
                return Kio1TaskError(
                    code="INVALID_CAPABILITIES",
                    message="capabilities must not contain duplicates.",
                    retryable=False,
                )
            if request.capability not in request.capabilities:
                return Kio1TaskError(
                    code="INVALID_CAPABILITIES",
                    message="capability must be included in capabilities.",
                    retryable=False,
                )
            unsupported = [
                cap
                for cap in request.capabilities
                if cap not in SUPPORTED_KIO1_CAPABILITIES
            ]
            if unsupported:
                return Kio1TaskError(
                    code="UNSUPPORTED_CAPABILITY",
                    message=f"Unsupported capabilities: {', '.join(unsupported)}.",
                    retryable=False,
                )
        return None

    def _parse_deadline(
        self, raw_deadline: str
    ) -> tuple[datetime | None, Kio1TaskError | None]:
        try:
            parsed = datetime.fromisoformat(raw_deadline.replace("Z", "+00:00"))
        except ValueError:
            return None, Kio1TaskError(
                code="INVALID_DEADLINE",
                message="deadline_at must be a valid ISO-8601 UTC timestamp.",
                retryable=False,
            )
        if parsed.tzinfo is None:
            return None, Kio1TaskError(
                code="INVALID_DEADLINE",
                message="deadline_at must include a timezone offset (UTC).",
                retryable=False,
            )
        return parsed.astimezone(timezone.utc), None

    def _remaining_seconds(self, deadline_utc: datetime) -> float:
        return (deadline_utc - datetime.now(timezone.utc)).total_seconds()

    def _ensure_workflow_session(self, workflow_id: str) -> str:
        if not self.session.has_session(workflow_id):
            self.session.init_session(workflow_id)
            self.session.store_value(workflow_id, "requirements", [])
            self.session.store_value(workflow_id, "nf_requirements", [])
        return workflow_id

    def _session_has_key(self, session_id: str, key: str) -> bool:
        try:
            self.session.get_value(session_id, key, object)
            return True
        except KeyError:
            return False

    def _record_tool_output(
        self,
        result_payload: dict[str, Any],
        tool_name: str,
        tool_result: Any,
    ) -> None:
        serialized = (
            tool_result.model_dump(mode="json")
            if hasattr(tool_result, "model_dump")
            else tool_result
        )
        match tool_name:
            case "generate_user_stories" | "refine_user_stories":
                result_payload["user_stories"] = (
                    serialized.get("user_stories", serialized)
                    if isinstance(serialized, dict)
                    else serialized
                )
            case "evaluate_user_stories":
                result_payload["evaluation"] = serialized
            case "generate_user_story_acceptance_criteria":
                if isinstance(serialized, dict) and isinstance(
                    serialized.get("results"), list
                ):
                    result_payload["acceptance_criteria"] = [
                        {
                            "user_story_id": item.get("user_story", {}).get("id"),
                            "user_story": item.get("user_story", {}).get("text"),
                            "criteria": item.get("acceptance_criteria", []),
                        }
                        for item in serialized["results"]
                    ]
                else:
                    result_payload["acceptance_criteria"] = serialized
            case (
                "generate_requirements"
                | "retrieve_functional_requirements"
                | "refine_functional_requirements"
            ):
                result_payload["requirements"] = (
                    serialized.get("requirements", serialized)
                    if isinstance(serialized, dict)
                    else serialized
                )
            case "generate_requirements_acceptance_criteria":
                if isinstance(serialized, dict) and isinstance(
                    serialized.get("results"), list
                ):
                    result_payload["requirements_acceptance_criteria"] = [
                        {
                            "requirement_id": item.get("requirement", {}).get("id"),
                            "ref": item.get("requirement", {}).get("ref"),
                            "title": item.get("requirement", {}).get("title"),
                            "criteria": item.get("acceptance_criteria", []),
                        }
                        for item in serialized["results"]
                    ]
                else:
                    result_payload["requirements_acceptance_criteria"] = serialized
            case (
                "generate_nf_requirements"
                | "retrieve_non_functional_requirements"
                | "refine_non_functional_requirements"
            ):
                result_payload["nf_requirements"] = (
                    serialized.get("nf_requirements", serialized)
                    if isinstance(serialized, dict)
                    else serialized
                )
            case "generate_wireframes":
                result_payload["wireframes"] = serialized
            case _:
                pass

    def _enforce_response_size_limit(
        self,
        request: Kio1TaskRequest,
        response: Kio1TaskResponse,
    ) -> Kio1TaskResponse:
        encoded = json.dumps(response.to_contract_dict(), allow_nan=False).encode(
            "utf-8"
        )
        if len(encoded) <= MAX_PAYLOAD_BYTES:
            return response
        return self._failed(
            request,
            Kio1TaskError(
                code="RESPONSE_TOO_LARGE",
                message="Serialized task response exceeds the 1 MiB KIO1 contract limit.",
                retryable=False,
            ),
        )

    def _failed(
        self, request: Kio1TaskRequest, error: Kio1TaskError
    ) -> Kio1TaskResponse:
        return Kio1TaskResponse(
            schema_version=request.schema_version,
            workflow_id=request.workflow_id,
            step_id=request.step_id,
            agent_id=request.agent_id,
            idempotency_key=request.idempotency_key,
            status="failed",
            error=error,
        )
