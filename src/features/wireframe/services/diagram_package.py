"""The images of the diagrams of a run, one at a time or all together in a ZIP.

Every image is drawn from the stored skeleton when it is asked for. The drawing is
deterministic, so the same run always gives the same bytes and nothing is stored.
"""

import json
import zipfile
from io import BytesIO

from src.features.wireframe.domain_models.diagram_manifest import (
    DiagramManifest,
    ManifestEntry,
)
from src.features.wireframe.services.diagram_catalog import DiagramEntry, list_diagrams
from src.features.wireframe.services.rendering import render_png
from src.features.wireframe.structured_output import WireframeSkeletonSpec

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
