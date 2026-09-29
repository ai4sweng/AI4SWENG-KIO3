import time
from dataclasses import dataclass

from loguru import logger

from src.core import tracing
from src.core.dependencies import (
    LLMFactoryDep,
    NFRequirementRepositoryDep,
    RequirementRepositoryDep,
    SessionDep,
    UserStoryRepositoryDep,
)
from src.core.exceptions.base import ValidationException
from src.core.schemas import KioRequest, KioResponse
from src.kiotool.agent import (
    _TOOL_REGISTRY,
    PLANNER_MODEL,
    TOOL_MAP,
    ToolDependencies,
    discover_tools,
    get_plan_agent,
)
from src.kiotool.schemas import (
    AgentExecutionIn,
    AgentExecutionOut,
    AgentPlanExecutionIn,
)
from src.services.interfaces import SessionKeyError


@dataclass
class MissingToolInput(Exception):
    """A tool of the plan needs a session value that no earlier tool produced."""

    tool: str
    key: str


class AgentController:
    def __init__(
        self,
        session: SessionDep,
        llm_factory: LLMFactoryDep,
        user_story_repo: UserStoryRepositoryDep,
        requirement_repo: RequirementRepositoryDep,
        nf_requirement_repo: NFRequirementRepositoryDep,
    ) -> None:
        self.session = session
        self.llm_factory = llm_factory
        self.user_story_repo = user_story_repo
        self.requirement_repo = requirement_repo
        self.nf_requirement_repo = nf_requirement_repo

    async def post_execute(
        self,
        request: KioRequest[AgentExecutionIn],
    ) -> KioResponse[AgentExecutionOut]:
        # initialize deps, session and unpack input payload
        deps = ToolDependencies(
            self.session,
            self.llm_factory,
            self.user_story_repo,
            self.requirement_repo,
            self.nf_requirement_repo,
        )
        session_id = self.session.init_session()
        with tracing.run_scope(session_id):
            tracing.emit(
                "run_start", session_id=session_id, prompt=request.payload.prompt
            )
            self._unpack_into_session(request.payload, session_id)
            plan = await self._plan(request.payload.prompt)
            execution_result = await self._execute(plan, deps, session_id)
            tracing.emit("run_end", session_id=session_id)

        return KioResponse(data=execution_result)

    async def post_execute_plan(
        self,
        request: KioRequest[AgentPlanExecutionIn],
    ) -> KioResponse[AgentExecutionOut]:
        """Run the plan confirmed by the user (human in the loop), without planning."""
        plan = request.payload.plan
        discover_tools()  # the registry may be empty if nothing was planned yet
        unknown = [name for name in plan if name not in TOOL_MAP]
        if unknown:
            raise ValidationException(
                message="The plan names unknown tools",
                details={"unknown": unknown, "allowed": sorted(TOOL_MAP)},
            )

        deps = ToolDependencies(
            self.session,
            self.llm_factory,
            self.user_story_repo,
            self.requirement_repo,
            self.nf_requirement_repo,
        )
        session_id = self.session.init_session()
        with tracing.run_scope(session_id):
            tracing.emit(
                "run_start", session_id=session_id, prompt=request.payload.prompt
            )
            self._unpack_into_session(request.payload, session_id)
            tracing.emit("plan_end", plan=plan, confirmed=True)
            try:
                execution_result = await self._execute(plan, deps, session_id)
            except MissingToolInput as exc:
                raise ValidationException(
                    message=f"{exc.tool} needs '{exc.key}', which neither the "
                    "request nor an earlier step of the plan provides",
                    details={"tool": exc.tool, "missing": exc.key},
                ) from exc
            tracing.emit("run_end", session_id=session_id)

        return KioResponse(data=execution_result)

    async def _plan(self, prompt: str) -> list[str]:
        tracing.emit("plan_start", model=PLANNER_MODEL)
        started = time.perf_counter()
        result = await get_plan_agent().run(prompt)
        plan = result.output
        usage = result.usage()
        tracing.emit(
            "plan_end",
            plan=plan,
            seconds=round(time.perf_counter() - started, 3),
            input_tokens=usage.input_tokens,
            output_tokens=usage.output_tokens,
        )
        logger.debug(f"agent plan: {plan}")
        return plan  # type: ignore

    async def _execute(
        self,
        plan: list[str],
        deps: ToolDependencies,
        session_id: str,
    ) -> AgentExecutionOut:
        execution_result = AgentExecutionOut()

        for tool_name in plan:
            tool = TOOL_MAP[tool_name]
            with tracing.tool_scope(tool_name):
                tracing.emit("tool_start")
                started = time.perf_counter()
                try:
                    tool_result = await tool.fn(deps, session_id)
                except SessionKeyError as exc:
                    raise MissingToolInput(tool_name, str(exc.args[0])) from exc
                tracing.emit(
                    "tool_end",
                    seconds=round(time.perf_counter() - started, 3),
                    result=tracing.to_jsonable(tool_result),
                )

            match tool_name:
                case "generate_user_stories":
                    execution_result.user_stories = tool_result
                case "evaluate_user_stories":
                    execution_result.evaluation = tool_result
                case "generate_acceptance_criteria":
                    execution_result.acceptance_criteria = tool_result
                case "generate_requirements":
                    execution_result.requirements = tool_result
                case "generate_nf_requirements":
                    execution_result.nf_requirements = tool_result
                case _:
                    pass

        return execution_result

    async def post_plan(self, request: KioRequest[AgentExecutionIn]) -> list[str]:
        agent = get_plan_agent()  # ensures all feature tools are discovered
        logger.info("\n".join([f"{t.name}: {t.description}" for t in _TOOL_REGISTRY]))
        prompt = request.payload.prompt
        result = await agent.run(prompt)
        return result.output  # type: ignore

    def _unpack_into_session(
        self,
        payload: AgentExecutionIn,
        session_id: str,
    ) -> None:
        if payload.text is not None:
            self.session.store_value(session_id, "text", payload.text)

        if payload.user_stories is not None:
            self.session.store_value(
                session_id,
                "user_stories",
                [us.as_user_story() for us in payload.user_stories],
            )
