from loguru import logger

from src.core.dependencies import LLMFactoryDep, UserStoryRepositoryDep
from src.core.schemas import KioRequest, KioResponse
from src.features.user_story.handlers.evaluate_stories import EvaluateUserStoriesHandler
from src.features.user_story.handlers.generate_stories import GenerateUserStoriesHandler
from src.features.user_story.schemas import (
    EvaluateUserStoriesAggregateOut,
    EvaluateUserStoriesIn,
    GenerateAcceptanceCriteriaIn,
    GenerateAcceptanceCriteriaOut,
    GenerateUserStoriesIn,
    GenerateUserStoriesOut,
    UserStoryOut,
)


class UserStoryController:
    def __init__(
        self,
        llm_factory: LLMFactoryDep,
        user_story_repo: UserStoryRepositoryDep,
    ) -> None:
        self.llm_factory = llm_factory
        self.user_story_repo = user_story_repo

    async def post_generate_user_stories(
        self,
        request: KioRequest[GenerateUserStoriesIn],
    ) -> KioResponse[GenerateUserStoriesOut]:
        logger.trace("generating user stories")

        llm = self.llm_factory.get("openai", "gpt-5-mini")
        handler = GenerateUserStoriesHandler(llm, self.user_story_repo)
        user_stories = await handler.handle(request.payload.text)

        user_stories_out = [UserStoryOut.from_user_story(us) for us in user_stories]
        data = GenerateUserStoriesOut(user_stories=user_stories_out)
        return KioResponse(data=data)

    async def post_generate_acceptance_criteria(
        self,
        user_story_id: int,
        request: KioRequest[GenerateAcceptanceCriteriaIn],
    ) -> KioResponse[GenerateAcceptanceCriteriaOut]:
        logger.trace(
            "generating acceptance criteria for the user story {}".format(user_story_id)
        )

        payload = request.payload
        llm = self.llm_factory.get(payload.llm.provider, payload.llm.model)
        handler = GenerateUserStoriesHandler(llm, self.user_story_repo)
        user_story = await handler.handle_acceptance_criteria(user_story_id)

        if user_story is None:
            raise ValueError(f"User story {user_story_id} not found.")

        data = GenerateAcceptanceCriteriaOut(
            acceptance_criteria=user_story.acceptance_criteria or []
        )
        return KioResponse(data=data)

    async def post_evaluate_user_stories(
        self,
        request: KioRequest[EvaluateUserStoriesIn],
    ) -> KioResponse[EvaluateUserStoriesAggregateOut]:
        logger.trace("evaluating user stories")

        llm = self.llm_factory.get("openai", "gpt-5-mini")
        handler = EvaluateUserStoriesHandler(llm)

        coverage, correctness, matches, qus_results, qus = await handler.handle(
            text=request.payload.text,
            user_stories=[us.as_user_story() for us in request.payload.user_stories],
            chunking_strategy=request.payload.chunking_strategy,
        )

        data = EvaluateUserStoriesAggregateOut(
            id=request.payload.id,
            coverage=coverage,
            correctness=correctness,
            matches=matches,
            qus_results=qus_results,
            qus=qus,
        )
        return KioResponse(data=data)
