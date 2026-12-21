from loguru import logger
from sqlalchemy import insert, select

from src.core.database import AsyncSessionDep
from src.features.wireframe.models import Wireframe
from src.services.interfaces import IWireframeRepository


class WireframeRepository(IWireframeRepository):
    def __init__(self, session: AsyncSessionDep) -> None:
        self.session = session

    async def save(self, wireframe: Wireframe) -> Wireframe:
        logger.debug("saving wireframe run {}", wireframe.run_id)
        query = insert(Wireframe).returning(Wireframe)
        result = await self.session.execute(query, [wireframe.as_dict()])
        await self.session.flush()

        return result.scalars().one()

    async def get_by_run_id(self, run_id: str) -> Wireframe | None:
        logger.debug("fetching wireframe run {}", run_id)
        query = select(Wireframe).where(Wireframe.run_id == run_id)
        result = await self.session.execute(query)
        return result.scalars().first()
