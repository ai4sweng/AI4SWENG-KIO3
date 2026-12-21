"""Reading of a saved run by its id."""

from src.core.exceptions.base import NotFoundException
from src.features.wireframe.models import Wireframe
from src.services.interfaces import IWireframeRepository


class GetWireframeHandler:
    """Reads one saved run."""

    def __init__(self, wireframe_repo: IWireframeRepository) -> None:
        self.wireframe_repo = wireframe_repo

    async def handle(self, run_id: str) -> Wireframe:
        """Return one saved run, or fail when it does not exist."""
        wireframe = await self.wireframe_repo.get_by_run_id(run_id)
        if wireframe is None:
            raise NotFoundException(
                message="Wireframe run not found!",
                details={"run_id": run_id},
            )
        return wireframe
