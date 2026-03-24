from loguru import logger

from src.core.dependencies import LLMDep, UserStoryRepositoryDep
from src.features.user_story.models import UserStory
from src.features.user_story.schemas import (
    GenerateUserStoriesIn,
    GenerateUserStoriesOut,
    UserStoryOut,
)


class UserStoryController:
    def __init__(self, llm: LLMDep, user_story_repo: UserStoryRepositoryDep) -> None:
        self.llm = llm
        self.user_story_repo = user_story_repo

    async def post_generate_user_stories(
        self,
        request: GenerateUserStoriesIn,
    ) -> GenerateUserStoriesOut:
        logger.debug("generating a mock user story")

        prompt = request.text
        llm_response = await self.llm.generate(prompt)
        user_stories = [UserStory(id=None, text=llm_response)]
        user_stories = await self.user_story_repo.save(user_stories)

        user_stories_out = [UserStoryOut.from_user_story(us) for us in user_stories]
        return GenerateUserStoriesOut(user_stories=user_stories_out)
