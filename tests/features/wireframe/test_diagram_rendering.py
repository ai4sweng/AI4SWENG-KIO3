from io import BytesIO

from PIL import Image

from src.features.wireframe.domain_models.wireframe import (
    NavigationFlowBase,
    UIScreenBase,
)
from src.features.wireframe.services.diagram_rendering import render_png
from src.features.wireframe.services.diagram_site_map import build_site_map
from src.features.wireframe.structured_output import WireframeSkeletonSpec

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


def _diagram():
    skeleton = WireframeSkeletonSpec(
        app_name="Test app",
        screens=[
            UIScreenBase(
                id="SCR-001",
                name="Sign in",
                description="Entry screen.",
                route="/login",
                purpose="auth",
                section_id="SEC-1",
                is_public=True,
            ),
            UIScreenBase(
                id="SCR-002",
                name="Home",
                description="Landing screen.",
                route="/",
                purpose="home",
                section_id="SEC-1",
                is_public=True,
            ),
        ],
        flows=[
            NavigationFlowBase(
                id="FLOW-001",
                from_screen="SCR-001",
                to_screen="SCR-002",
                trigger="submission",
                trigger_label="Sign in",
            )
        ],
    )
    return build_site_map(skeleton)


def test_render_png_returns_an_image_matching_the_canvas():
    diagram = _diagram()

    data = render_png(diagram)

    assert data.startswith(PNG_SIGNATURE)
    with Image.open(BytesIO(data)) as image:
        assert image.size == (diagram.canvas.width, diagram.canvas.height)


def test_render_png_is_reproducible():
    diagram = _diagram()

    assert render_png(diagram) == render_png(diagram)


def test_render_png_handles_an_empty_diagram():
    diagram = build_site_map(WireframeSkeletonSpec(app_name="Empty app"))

    data = render_png(diagram)

    assert data.startswith(PNG_SIGNATURE)
