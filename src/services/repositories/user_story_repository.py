from loguru import logger
from sqlalchemy import delete, insert, select, update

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

    async def update(self, user_story_id: int, data: dict) -> UserStory | None:
        logger.debug("updating user story {}", user_story_id)
        query = (
            update(UserStory)
            .where(UserStory.id == user_story_id)
            .values(**data)
            .returning(UserStory)
        )
        result = await self.session.execute(query)
        await self.session.flush()
        return result.scalars().first()

    async def get(self, user_story_id: int) -> UserStory | None:
        logger.debug("fetching user story {}", user_story_id)
        query = select(UserStory).where(UserStory.id == user_story_id)
        result = await self.session.execute(query)
        return result.scalars().first()

    async def delete(self, user_story_ids: list[int]) -> None:
        if not user_story_ids:
            return

        logger.debug("deleting {} user stories", len(user_story_ids))
        query = delete(UserStory).where(UserStory.id.in_(user_story_ids))
        await self.session.execute(query)
        await self.session.flush()
