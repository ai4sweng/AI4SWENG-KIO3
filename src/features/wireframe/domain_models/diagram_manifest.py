"""The index that travels with the diagrams of a run: which file is which diagram."""

from src.features.wireframe.domain_models.common import StrictModel
from src.features.wireframe.domain_models.flow_diagram import DiagramView


class ManifestEntry(StrictModel):
    """One diagram of a run and the file that holds its image."""

    id: str
    view: DiagramView
    title: str
    description: str
    file: str


class DiagramManifest(StrictModel):
    """The diagrams of one run, in the order the run lists them."""

    run_id: str
    diagrams: list[ManifestEntry]
