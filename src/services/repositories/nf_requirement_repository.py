from loguru import logger
from sqlalchemy import delete, insert, update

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

    async def update(self, nf_requirement_id: int, data: dict) -> NFRequirement | None:
        logger.debug("updating nf requirement {}", nf_requirement_id)
        query = (
            update(NFRequirement)
            .where(NFRequirement.id == nf_requirement_id)
            .values(**data)
            .returning(NFRequirement)
        )
        result = await self.session.execute(query)
        await self.session.flush()
        return result.scalars().first()

    async def delete(self, nf_requirement_id: int) -> bool:
        logger.debug("deleting nf requirement {}", nf_requirement_id)
        query = delete(NFRequirement).where(NFRequirement.id == nf_requirement_id)
        result = await self.session.execute(query)
        await self.session.flush()
        return result.rowcount > 0
