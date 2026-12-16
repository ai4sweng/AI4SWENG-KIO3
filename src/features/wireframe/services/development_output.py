"""TEMPORARY development output of wireframe runs.

Development and validation aid, not the delivery mechanism: the final way of
handing wireframes to clients is still to be decided. Each run writes its input,
skeleton, result, flow diagram, site map and one task flow per journey
(journeys/<id>.png) under DEVELOPMENT_OUTPUT_DIR/<run_id>/. `var/`
is already ignored by git. To drop the feature, delete this module and its two
call sites in the handlers.
"""

import json
from pathlib import Path

from loguru import logger

from src.features.wireframe.models import Wireframe
from src.features.wireframe.services.journey_view import build_journey_diagram
from src.features.wireframe.services.layout import build_flow_diagram
from src.features.wireframe.services.rendering import render_png
from src.features.wireframe.services.site_map_view import build_site_map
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
        (target / "flow.png").write_bytes(render_png(build_flow_diagram(skeleton)))
        (target / "site_map.png").write_bytes(render_png(build_site_map(skeleton)))
        journeys = target / "journeys"
        journeys.mkdir(exist_ok=True)
        for journey in skeleton.information_architecture.journeys:
            diagram = build_journey_diagram(skeleton, journey)
            (journeys / f"{journey.id}.png").write_bytes(render_png(diagram))
    except Exception as exc:
        logger.warning("Development output could not be written: {}", exc)


def _write_json(path: Path, payload: object) -> None:
    """Write one indented JSON document."""
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
