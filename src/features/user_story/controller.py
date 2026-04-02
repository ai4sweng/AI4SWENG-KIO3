import json

from loguru import logger

from src.core.dependencies import LLMFactoryDep, UserStoryRepositoryDep
from src.features.user_story.handlers import EvaluateUserStoriesHandler
from src.features.user_story.models import UserStory
from src.features.user_story.prompt import GENERATE_USER_STORIES_TEMPLATE
from src.features.user_story.schemas import (
    EvaluateUserStoriesAggregateOut,
    EvaluateUserStoriesIn,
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
        request: GenerateUserStoriesIn,
    ) -> GenerateUserStoriesOut:
        logger.trace("generating user stories")

        llm = self.llm_factory.get("openai", "gpt-5-mini")
        prompt = GENERATE_USER_STORIES_TEMPLATE.format(text=request.text)
        llm_response = await llm.generate(prompt)

        json_list = json.loads(llm_response)
        user_stories = [UserStory(None, us) for us in json_list]
        user_stories = await self.user_story_repo.save(user_stories)

        user_stories_out = [UserStoryOut.from_user_story(us) for us in user_stories]
        return GenerateUserStoriesOut(user_stories=user_stories_out)

    async def post_evaluate_user_stories(
        self,
        request: EvaluateUserStoriesIn,
    ) -> EvaluateUserStoriesAggregateOut:
        logger.trace("evaluating user stories")

        llm = self.llm_factory.get("openai", "gpt-5-mini")
        handler = EvaluateUserStoriesHandler(llm)
        coverage, correctness, qus = await handler.handle(
            text=request.text,
            user_stories=request.user_stories,
            chunking_strategy=request.chunking_strategy,
        )

        return EvaluateUserStoriesAggregateOut(
            id=request.id,
            coverage=coverage,
            correctness=correctness,
            qus=qus,
        )
