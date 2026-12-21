"""The diagram images of a saved run, all together or one at a time."""

from src.core.exceptions.base import NotFoundException
from src.features.wireframe.handlers.get_wireframe import GetWireframeHandler
from src.features.wireframe.services.diagram_catalog import (
    find_diagram,
    pack_diagrams,
    render_diagram,
)
from src.features.wireframe.structured_output import WireframeSkeletonSpec
from src.services.interfaces import IWireframeRepository


class GetWireframeDiagramsHandler:
    """Draws every diagram of a saved run and packs them in a ZIP."""

    def __init__(self, wireframe_repo: IWireframeRepository) -> None:
        self.wireframe_repo = wireframe_repo

    async def handle(self, run_id: str) -> bytes:
        """Return a ZIP with every diagram of a saved run."""
        skeleton = await _skeleton_of(self.wireframe_repo, run_id)
        return pack_diagrams(run_id, skeleton)


class GetWireframeDiagramHandler:
    """Draws one diagram of a saved run."""

    def __init__(self, wireframe_repo: IWireframeRepository) -> None:
        self.wireframe_repo = wireframe_repo

    async def handle(self, run_id: str, diagram_id: str) -> bytes:
        """Return one diagram of a saved run as a PNG image."""
        skeleton = await _skeleton_of(self.wireframe_repo, run_id)
        entry = find_diagram(skeleton, diagram_id)
        if entry is None:
            raise NotFoundException(
                message="Diagram not found!",
                details={"run_id": run_id, "diagram_id": diagram_id},
            )
        return render_diagram(entry)


async def _skeleton_of(
    wireframe_repo: IWireframeRepository, run_id: str
) -> WireframeSkeletonSpec:
    """The skeleton of a saved run, or fail when the run does not exist."""
    wireframe = await GetWireframeHandler(wireframe_repo).handle(run_id)
    return WireframeSkeletonSpec.model_validate(wireframe.skeleton)
