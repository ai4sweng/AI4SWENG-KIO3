from loguru import logger
from sqlalchemy import insert

from src.core.database import AsyncSessionDep
from src.features.user_story.models import UserStory
from src.services.interfaces import IUserStoryRepository


class UserStoryRepository(IUserStoryRepository):
    def __init__(self, session: AsyncSessionDep) -> None:
        self.session = session

    async def save(self, user_stories: list[UserStory]) -> list[UserStory]:
        if not user_stories:
            logger.debug("no user stories to save", len(user_stories))
            return []

        logger.debug("saving {} user stories", len(user_stories))
        query = insert(UserStory).returning(UserStory)
        params = [us.as_dict() for us in user_stories]
        result = await self.session.execute(query, params)
        await self.session.flush()

        return list(result.scalars().all())
