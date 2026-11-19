from loguru import logger

from src.core.dependencies import (
    LLMFactoryDep,
    NFRequirementRepositoryDep,
    RequirementRepositoryDep,
    SessionDep,
    UserStoryRepositoryDep,
    WireframeRepositoryDep,
)
from src.core.exceptions.base import ErrorType, KioException, NotFoundException
from src.core.schemas import KioRequest, KioResponse
from src.kiotool.agent import (
    _TOOL_REGISTRY,
    TOOL_MAP,
    ToolDependencies,
    get_plan_agent,
)
from src.kiotool.schemas import AgentExecutionIn, AgentExecutionOut, ToolErrorOut


class AgentController:
    def __init__(
        self,
        session: SessionDep,
        llm_factory: LLMFactoryDep,
        user_story_repo: UserStoryRepositoryDep,
        requirement_repo: RequirementRepositoryDep,
        nf_requirement_repo: NFRequirementRepositoryDep,
        wireframe_repo: WireframeRepositoryDep,
    ) -> None:
        self.session = session
        self.llm_factory = llm_factory
        self.user_story_repo = user_story_repo
        self.requirement_repo = requirement_repo
        self.nf_requirement_repo = nf_requirement_repo
        self.wireframe_repo = wireframe_repo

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
            self.wireframe_repo,
        )
        session_id = self._resolve_session_id(request)
        self._unpack_into_session(request, session_id)

        # plan
        prompt = request.payload.prompt
        result = await get_plan_agent().run(prompt)
        plan = result.output
        logger.debug(f"agent plan: {plan}")

        # execute
        execution_result = AgentExecutionOut(session_id=session_id)

        for tool_name in plan:
            tool = TOOL_MAP[tool_name]  # type: ignore
            try:
                tool_result = await tool.fn(deps, session_id)
            except Exception as exc:
                # Report the failed step and go on, so the results of the
                # other steps are not lost.
                logger.opt(exception=exc).error("tool {} failed", tool_name)
                execution_result.errors.append(_tool_error(tool_name, exc))
                continue

            match tool_name:
                case "generate_user_stories" | "refine_user_stories":
                    execution_result.user_stories = tool_result
                case "evaluate_user_stories":
                    execution_result.evaluation = tool_result
                case "generate_user_story_acceptance_criteria":
                    execution_result.acceptance_criteria = tool_result
                case (
                    "generate_requirements"
                    | "retrieve_functional_requirements"
                    | "refine_functional_requirements"
                ):
                    execution_result.requirements = tool_result
                case "generate_requirements_acceptance_criteria":
                    execution_result.requirements_acceptance_criteria = tool_result
                case (
                    "generate_nf_requirements"
                    | "retrieve_non_functional_requirements"
                    | "refine_non_functional_requirements"
                ):
                    execution_result.nf_requirements = tool_result
                case "generate_wireframes" | "refine_wireframes":
                    execution_result.wireframes = tool_result
                case _:
                    pass

        logger.info(f"agent execution finished, executed plan: {plan}")
        return KioResponse(data=execution_result)

    async def post_plan(self, request: KioRequest[AgentExecutionIn]) -> list[str]:
        agent = get_plan_agent()  # ensures all feature tools are discovered
        logger.info("\n".join([f"{t.name}: {t.description}" for t in _TOOL_REGISTRY]))
        prompt = request.payload.prompt
        result = await agent.run(prompt)
        return result.output  # type: ignore

    def _resolve_session_id(self, request: KioRequest[AgentExecutionIn]) -> str:
        session_id = request.payload.session_id
        if session_id is None:
            session_id = self.session.init_session()
            # Just in case a retrieve tool is called before its generate
            # counterpart. Seeded only on creation so a reused session keeps
            # the state of previous requests.
            self.session.store_value(session_id, "requirements", [])
            self.session.store_value(session_id, "nf_requirements", [])
            return session_id

        if not self.session.has_session(session_id):
            raise NotFoundException(
                message="Session not found!",
                details={"session_id": session_id},
            )
        return session_id

    def _unpack_into_session(
        self,
        request: KioRequest[AgentExecutionIn],
        session_id: str,
    ) -> None:
        self.session.store_value(session_id, "prompt", request.payload.prompt)

        if request.payload.text is not None:
            self.session.store_value(session_id, "text", request.payload.text)

        if request.payload.user_stories is not None:
            self.session.store_value(
                session_id,
                "user_stories",
                [us.as_user_story() for us in request.payload.user_stories],
            )


def _tool_error(tool_name: str, exc: Exception) -> ToolErrorOut:
    if isinstance(exc, KioException):
        return ToolErrorOut(
            tool=tool_name,
            type=exc.type,
            message=exc.message,
            details=exc.details,
        )
    return ToolErrorOut(
        tool=tool_name,
        type=ErrorType.INTERNAL_ERROR,
        message=f"{type(exc).__name__}: {exc}",
    )
