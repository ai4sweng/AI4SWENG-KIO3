"""The diagrams of a run: which there are, what each one shows, and their images.

The diagram list of the API responses, the manifest of the ZIP and the image routes
all read this catalog, so a diagram keeps the same id, title and description wherever
it appears. Listing costs nothing: a diagram is only drawn when its image is asked
for, one at a time or all together in a ZIP. The drawing is deterministic, so the
same run always gives the same bytes and nothing is stored.
"""

import json
import zipfile
from collections.abc import Callable
from dataclasses import dataclass
from io import BytesIO

from src.features.wireframe.domain_models.diagram_manifest import (
    DiagramManifest,
    ManifestEntry,
)
from src.features.wireframe.domain_models.flow_diagram import DiagramView, FlowDiagram
from src.features.wireframe.domain_models.wireframe import UserJourney
from src.features.wireframe.services.diagram_journey import (
    build_journey_diagram,
    journey_title,
)
from src.features.wireframe.services.diagram_rendering import render_png
from src.features.wireframe.services.diagram_site_map import (
    build_site_map,
    site_map_title,
)
from src.features.wireframe.structured_output import WireframeSkeletonSpec

# -------------------------
# Catalog
# -------------------------


@dataclass(frozen=True)
class DiagramEntry:
    """One diagram of a run, ready to be listed or drawn."""

    id: str
    view: DiagramView
    title: str
    description: str
    draw: Callable[[], FlowDiagram]


def list_diagrams(skeleton: WireframeSkeletonSpec) -> list[DiagramEntry]:
    """Return the site map, then the task flow of each journey."""
    entries = [
        DiagramEntry(
            id="site-map",
            view=DiagramView.site_map,
            title=site_map_title(skeleton),
            description=(
                f"Site map of {skeleton.app_name}: its {len(skeleton.screens)} pages "
                "and the page each one hangs from. A lock marks the pages that need "
                "signing in."
            ),
            draw=lambda: build_site_map(skeleton),
        ),
    ]
    entries += [
        _journey_entry(skeleton, journey)
        for journey in skeleton.information_architecture.journeys
    ]
    return entries


def find_diagram(
    skeleton: WireframeSkeletonSpec, diagram_id: str
) -> DiagramEntry | None:
    """Return the diagram of a skeleton with this id, or None when it has none."""
    return next(
        (entry for entry in list_diagrams(skeleton) if entry.id == diagram_id), None
    )


def _journey_entry(
    skeleton: WireframeSkeletonSpec, journey: UserJourney
) -> DiagramEntry:
    """The task flow of one journey."""
    names = {screen.id: screen.name for screen in skeleton.screens}
    actors = {
        actor.id: actor.name for actor in skeleton.information_architecture.actors
    }
    first, last = journey.steps[0].screen_id, journey.steps[-1].screen_id
    actor = actors.get(journey.actor_id, journey.actor_id)
    return DiagramEntry(
        id=f"journey-{journey.id.lower()}",
        view=DiagramView.journey,
        title=journey_title(skeleton, journey),
        description=(
            f"Journey {journey.id} of the {actor}, {journey.name}: "
            f"{len(journey.steps)} steps from {names.get(first, first)} "
            f"to {names.get(last, last)}."
        ),
        draw=lambda: build_journey_diagram(skeleton, journey),
    )


# -------------------------
# Images
# -------------------------

MANIFEST_FILE = "manifest.json"

# Every file gets the same date, so that the same run always gives the same ZIP.
_FIXED_DATE = (1980, 1, 1, 0, 0, 0)


def render_diagram(entry: DiagramEntry) -> bytes:
    """Draw one diagram as a PNG image."""
    return render_png(entry.draw())


def pack_diagrams(run_id: str, skeleton: WireframeSkeletonSpec) -> bytes:
    """Return a ZIP with one PNG per diagram and a manifest saying which is which."""
    entries = list_diagrams(skeleton)
    manifest = DiagramManifest(
        run_id=run_id,
        diagrams=[
            ManifestEntry(
                id=entry.id,
                view=entry.view,
                title=entry.title,
                description=entry.description,
                file=image_file_name(entry.id),
            )
            for entry in entries
        ],
    )
    buffer = BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        text = json.dumps(
            manifest.model_dump(mode="json"), indent=2, ensure_ascii=False
        )
        _write(archive, MANIFEST_FILE, text.encode("utf-8"))
        for entry in entries:
            _write(archive, image_file_name(entry.id), render_diagram(entry))
    return buffer.getvalue()


def image_file_name(diagram_id: str) -> str:
    """The name of the file that holds the image of a diagram."""
    return f"{diagram_id}.png"


def _write(archive: zipfile.ZipFile, name: str, content: bytes) -> None:
    """Add one file to the ZIP, compressed, with the fixed date."""
    info = zipfile.ZipInfo(name, date_time=_FIXED_DATE)
    info.compress_type = zipfile.ZIP_DEFLATED
    info.external_attr = 0o644 << 16
    archive.writestr(info, content)
