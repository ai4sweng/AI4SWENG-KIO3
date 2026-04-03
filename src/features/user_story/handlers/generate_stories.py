import json

from src.features.user_story.models import UserStory
from src.features.user_story.prompt import GENERATE_USER_STORIES_TEMPLATE
from src.services.interfaces import ILLM, IUserStoryRepository


class GenerateUserStoriesHandler:
    def __init__(self, llm: ILLM, user_story_repo: IUserStoryRepository) -> None:
        self.llm = llm
        self.user_story_repo = user_story_repo

    async def handle(self, text: str) -> list[UserStory]:
        prompt = GENERATE_USER_STORIES_TEMPLATE.format(text=text)
        llm_response = await self.llm.generate(prompt)

        json_list = json.loads(llm_response)
        user_stories = [UserStory(text=us) for us in json_list]
        user_stories = await self.user_story_repo.save(user_stories)

        return user_stories
