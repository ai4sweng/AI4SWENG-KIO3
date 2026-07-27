from loguru import logger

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
        self._unpack_into_session(request, session_id)

        # plan
        prompt = request.payload.prompt
        result = await get_plan_agent().run(prompt)
        plan = result.output
        logger.debug(f"agent plan: {plan}")

        # execute
        execution_result = AgentExecutionOut()

        for tool_name in plan:
            tool = TOOL_MAP[tool_name]  # type: ignore
            logger.debug(f"executing tool: {tool_name}")
            tool_result = await tool.fn(deps, session_id)
            logger.debug(f"tool executed: {tool_name}")

            match tool_name:
                case "generate_user_stories":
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

    def _unpack_into_session(
        self,
        request: KioRequest[AgentExecutionIn],
        session_id: str,
    ) -> None:
        # Just in case a retrieve tool is called before its generate counterpart
        # TODO: this runs on every request and would wipe state from a reused session.
        # When sessions become persistent across requests, seed only on session creation
        self.session.store_value(session_id, "requirements", [])
        self.session.store_value(session_id, "nf_requirements", [])

        if request.payload.text is not None:
            self.session.store_value(session_id, "text", request.payload.text)

        if request.payload.user_stories is not None:
            self.session.store_value(
                session_id,
                "user_stories",
                [us.as_user_story() for us in request.payload.user_stories],
            )
