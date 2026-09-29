import time

from loguru import logger

from src.core import tracing
from src.core.dependencies import (
    LLMFactoryDep,
    NFRequirementRepositoryDep,
    RequirementRepositoryDep,
    SessionDep,
    UserStoryRepositoryDep,
)
from src.core.schemas import KioRequest, KioResponse
from src.kiotool.agent import (
    _TOOL_REGISTRY,
    PLANNER_MODEL,
    TOOL_MAP,
    ToolDependencies,
    get_plan_agent,
)
from src.kiotool.schemas import AgentExecutionIn, AgentExecutionOut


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
            self._unpack_into_session(request, session_id)
            execution_result = await self._plan_and_execute(
                request.payload.prompt, deps, session_id
            )
            tracing.emit("run_end", session_id=session_id)

        return KioResponse(data=execution_result)

    async def _plan_and_execute(
        self,
        prompt: str,
        deps: ToolDependencies,
        session_id: str,
    ) -> AgentExecutionOut:
        # plan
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

        # execute
        execution_result = AgentExecutionOut()

        for tool_name in plan:
            tool = TOOL_MAP[tool_name]  # type: ignore
            with tracing.tool_scope(tool_name):
                tracing.emit("tool_start")
                started = time.perf_counter()
                tool_result = await tool.fn(deps, session_id)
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
        request: KioRequest[AgentExecutionIn],
        session_id: str,
    ) -> None:
        if request.payload.text is not None:
            self.session.store_value(session_id, "text", request.payload.text)

        if request.payload.user_stories is not None:
            self.session.store_value(
                session_id,
                "user_stories",
                [us.as_user_story() for us in request.payload.user_stories],
            )
