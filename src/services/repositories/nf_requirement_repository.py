from loguru import logger
from sqlalchemy import insert

from src.core.database import AsyncSessionDep
from src.features.nf_requirement.models import NFRequirement
from src.services.interfaces import INFRequirementRepository


class NFRequirementRepository(INFRequirementRepository):
    def __init__(self, session: AsyncSessionDep) -> None:
        self.session = session

    async def save(self, nf_requirements: list[NFRequirement]) -> list[NFRequirement]:
        if not nf_requirements:
            logger.debug("no non-functional requirements to save", len(nf_requirements))
            return []

        logger.debug("saving {} nf requirements", len(nf_requirements))
        query = insert(NFRequirement).returning(NFRequirement)
        params = [nfr.as_dict() for nfr in nf_requirements]
        result = await self.session.execute(query, params)
        await self.session.flush()

        return list(result.scalars().all())
