from loguru import logger
from sqlalchemy import insert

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
