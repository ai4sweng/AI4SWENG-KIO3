from loguru import logger

from src.features.user_story import prompts, structured_output
from src.features.user_story.models import UserStory
from src.services.interfaces import ILLM, IUserStoryRepository


class RefineUserStoriesHandler:
    def __init__(self, llm: ILLM, user_story_repo: IUserStoryRepository) -> None:
        self.llm = llm
        self.user_story_repo = user_story_repo

    async def handle(
        self,
        instruction: str,
        user_stories: list[UserStory],
    ) -> list[UserStory]:
        prompt = prompts.render(
            prompts.TEMPLATES["refine_user_stories"],
            user_stories=user_stories,
            instruction=instruction,
        )
        llm_response = await self.llm.generate_structured(
            prompt, structured_output.RefinedUserStories
        )

        existing_by_id = {us.id: us for us in user_stories}
        refined: list[UserStory] = []
        kept_ids: set[int] = set()

        for revised in llm_response.user_stories:
            current = existing_by_id.get(revised.id) if revised.id is not None else None
            if current is None:
                # New story (or an id we don't know about — treat it as new).
                saved = await self.user_story_repo.save([UserStory(text=revised.text)])
                refined.extend(saved)
                continue

            kept_ids.add(current.id)
            if revised.text != current.text:
                updated = await self.user_story_repo.update(
                    current.id, {"text": revised.text}
                )
                refined.append(updated if updated is not None else current)
            else:
                refined.append(current)

        deleted_ids = [us.id for us in user_stories if us.id not in kept_ids]
        await self.user_story_repo.delete(deleted_ids)

        logger.debug(
            "refined user stories: {} kept, {} added, {} deleted",
            len(kept_ids),
            len(refined) - len(kept_ids),
            len(deleted_ids),
        )
        return refined
