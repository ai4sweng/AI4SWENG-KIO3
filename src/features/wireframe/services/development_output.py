"""TEMPORARY development output of wireframe runs.

Development and validation aid, not the delivery mechanism: the final way of
handing wireframes to clients is still to be decided. Each run writes its input,
skeleton and result, and the same images as the diagrams ZIP (diagrams/<id>.png),
under DEVELOPMENT_OUTPUT_DIR/<run_id>/. `var/` is already ignored by git. To drop
the feature, delete this module and its two call sites in the handlers.
"""

import json
from pathlib import Path

from loguru import logger

from src.features.wireframe.models import Wireframe
from src.features.wireframe.services.diagram_catalog import list_diagrams
from src.features.wireframe.services.diagram_package import (
    image_file_name,
    render_diagram,
)
from src.features.wireframe.structured_output import WireframeSkeletonSpec

DEVELOPMENT_OUTPUT_DIR = Path("var") / "wireframes"


def save_development_output(wireframe: Wireframe) -> None:
    """Write one run to disk for offline inspection. Must never affect the run."""
    try:
        target = DEVELOPMENT_OUTPUT_DIR / wireframe.run_id
        target.mkdir(parents=True, exist_ok=True)

        _write_json(
            target / "input.json",
            {
                "requirements": wireframe.input_requirements,
                "user_stories": wireframe.input_user_stories,
            },
        )
        _write_json(target / "skeleton.json", wireframe.skeleton)
        _write_json(
            target / "result.json",
            {
                "run_id": wireframe.run_id,
                "issues": wireframe.validation_issues,
                "judgement": wireframe.judgement,
                "parent_run_id": wireframe.parent_run_id,
                "feedback": wireframe.feedback,
                "feedback_requests": wireframe.feedback_requests or [],
            },
        )
        skeleton = WireframeSkeletonSpec.model_validate(wireframe.skeleton)
        diagrams = target / "diagrams"
        diagrams.mkdir(exist_ok=True)
        for entry in list_diagrams(skeleton):
            (diagrams / image_file_name(entry.id)).write_bytes(render_diagram(entry))
    except Exception as exc:
        logger.warning("Development output could not be written: {}", exc)


def _write_json(path: Path, payload: object) -> None:
    """Write one indented JSON document."""
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
