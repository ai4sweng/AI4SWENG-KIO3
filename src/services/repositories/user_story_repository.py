from loguru import logger

from src.features.user_story.models import UserStory
from src.services.interfaces import IUserStoryRepository


class UserStoryRepository(IUserStoryRepository):
    def __init__(self) -> None:
        pass

    async def save(self, user_stories: list[UserStory]) -> list[UserStory]:
        logger.warning("save is currently unimplemented (mock)")
        return [
            UserStory(id=str(idx), text=us.text) for idx, us in enumerate(user_stories)
        ]
