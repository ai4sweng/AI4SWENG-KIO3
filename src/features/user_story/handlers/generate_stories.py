from loguru import logger

from src.features.user_story import prompts, structured_output
from src.features.user_story.models import UserStory
from src.features.user_story.prompt import GENERATE_USER_STORIES_TEMPLATE
from src.services.interfaces import ILLM, IUserStoryRepository


class GenerateUserStoriesHandler:
    def __init__(self, llm: ILLM, user_story_repo: IUserStoryRepository) -> None:
        self.llm = llm
        self.user_story_repo = user_story_repo

    async def handle(self, text: str) -> list[UserStory]:
        prompt = GENERATE_USER_STORIES_TEMPLATE.format(text=text)
        llm_response = await self.llm.generate_structured(
            prompt, structured_output.GeneratedUserStories
        )

        user_stories = [UserStory(text=us) for us in llm_response.user_stories]
        user_stories = await self.user_story_repo.save(user_stories)

        return user_stories

    async def handle_acceptance_criteria(
        self,
        user_story_id: int,
        context: dict | None = None,
    ) -> UserStory | None:

        user_story = await self.user_story_repo.get(user_story_id)
        if user_story is None:
            logger.warning("user story {} not found", user_story_id)
            return None

        prompt = prompts.render(
            prompts.TEMPLATES["acceptance_criteria"],
            user_story=user_story.text,
            **(context or {}),
        )

        llm_response = await self.llm.generate_structured(
            prompt, structured_output.AcceptanceCriteria
        )
        data_to_update = {"acceptance_criteria": llm_response.criteria}
        user_story_with_acceptance_criteria = await self.user_story_repo.update(
            user_story.id, data_to_update
        )
        if user_story_with_acceptance_criteria is None:
            logger.warning(
                "user story {} vanished before acceptance criteria update",
                user_story_id,
            )
            return None

        return user_story_with_acceptance_criteria
