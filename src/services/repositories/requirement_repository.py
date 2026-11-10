from loguru import logger
from sqlalchemy import delete, insert, update

from src.core.database import AsyncSessionDep
from src.features.requirement.models import Requirement
from src.services.interfaces import IRequirementRepository


class RequirementRepository(IRequirementRepository):
    def __init__(self, session: AsyncSessionDep) -> None:
        self.session = session

    async def save(self, requirements: list[Requirement]) -> list[Requirement]:
        if not requirements:
            logger.debug("no requirements to save", len(requirements))
            return []

        logger.debug("saving {} requirements", len(requirements))
        query = insert(Requirement).returning(Requirement)
        params = [r.as_dict() for r in requirements]
        result = await self.session.execute(query, params)
        await self.session.flush()

        return list(result.scalars().all())

    async def update(self, requirement_id: int, data: dict) -> Requirement | None:
        logger.debug("updating requirement {}", requirement_id)
        query = (
            update(Requirement)
            .where(Requirement.id == requirement_id)
            .values(**data)
            .returning(Requirement)
        )
        result = await self.session.execute(query)
        await self.session.flush()
        return result.scalars().first()

    async def delete(self, requirement_id: int) -> bool:
        logger.debug("deleting requirement {}", requirement_id)
        query = delete(Requirement).where(Requirement.id == requirement_id)
        result = await self.session.execute(query)
        await self.session.flush()
        return result.rowcount > 0
