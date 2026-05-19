import json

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
        llm_response = await self.llm.generate(prompt)

        json_list = json.loads(llm_response)
        user_stories = [UserStory(text=us) for us in json_list]
        user_stories = await self.user_story_repo.save(user_stories)

        return user_stories

    async def handle_acceptance_criteria(
        self,
        user_stories: list[UserStory],
        context: dict | None = None,
    ) -> list[UserStory]:
        user_stories_updated: list[UserStory] = []
        for user_story in user_stories:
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

            # TODO Handle error when user story is not found
            if user_story_with_acceptance_criteria is None:
                continue

            user_stories_updated.append(user_story_with_acceptance_criteria)
        return user_stories_updated
