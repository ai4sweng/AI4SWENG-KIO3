"""Drawing utilities shared by the diagram views.

Screen-card colours, the font, text measurement and fitting, and the last step of
every view: adding the title and legend and placing the diagram on its canvas. The
views measure text with the same font the renderer paints it in, so a label that
fits when it is placed also fits when it is drawn.
"""

from collections.abc import Sequence
from functools import lru_cache

from PIL import ImageFont

from src.features.wireframe.domain_models.flow_diagram import (
    DiagramEdge,
    DiagramNode,
    FlowDiagram,
    Point,
    Rect,
    RenderOptions,
    bounding_rect,
)
from src.features.wireframe.domain_models.ui_types import ScreenPurpose

# Horizontal padding between a screen card's border and its text.
CARD_PADDING = 12

# Room a lock takes at the right end of a heading or an item.
LOCK_SPACE = 20

_ELLIPSIS = "…"

# One stable colour per functional role, so screens of the same kind always match.
_ACCENT_COLORS: dict[ScreenPurpose, str] = {
    ScreenPurpose.home: "#6366f1",
    ScreenPurpose.hub: "#8b5cf6",
    ScreenPurpose.auth: "#ef4444",
    ScreenPurpose.settings: "#64748b",
    ScreenPurpose.profile: "#ec4899",
    ScreenPurpose.workspace: "#0ea5e9",
    ScreenPurpose.process: "#f59e0b",
    ScreenPurpose.dashboard: "#14b8a6",
    ScreenPurpose.search: "#06b6d4",
    ScreenPurpose.detail: "#3b82f6",
    ScreenPurpose.form: "#22c55e",
    ScreenPurpose.messaging: "#a855f7",
    ScreenPurpose.other: "#94a3b8",
}
_FALLBACK_ACCENT = "#94a3b8"


def accent_color(purpose: ScreenPurpose | None) -> str:
    """Return the heading colour of a screen card, by the screen's functional role."""
    return _ACCENT_COLORS.get(purpose, _FALLBACK_ACCENT)


def diagram_font(size: int) -> ImageFont.FreeTypeFont:
    """Return the font used for both measurement and drawing."""
    # Pillow embeds this face in the wheel, so Windows and the Docker image agree.
    return _load_font(size)


def anchor_to_origin(
    app_name: str,
    nodes: Sequence[DiagramNode],
    edges: Sequence[DiagramEdge],
    options: RenderOptions,
    legend: str = "",
) -> FlowDiagram:
    """Add the title and legend, size the canvas, and shift everything into place.

    The title is never shortened: the canvas grows to hold it.
    """
    # The canvas must cover cards, connector bends and labels alike.
    extents = [node.bounds for node in nodes]
    for edge in edges:
        extents.extend(
            Rect(x=point.x, y=point.y, width=0, height=0) for point in edge.waypoints
        )
        if edge.label_bounds is not None:
            extents.append(edge.label_bounds)
    content = bounding_rect(extents)

    title_size = options.title_font_size + 6
    title = app_name.strip()
    top = content.y - options.row_gap
    legend_bounds = None
    if legend:
        legend_height = options.detail_font_size + 4
        legend_bounds = Rect(
            x=content.x,
            y=top - legend_height,
            width=measure_text(legend, options.detail_font_size),
            height=legend_height,
        )
        top = legend_bounds.y - 6
    title_bounds = Rect(
        x=content.x,
        y=top - (title_size + 4),
        width=measure_text(title, title_size),
        height=title_size + 4,
    )

    # Layout works in unconstrained coordinates, so translate the result to the margin.
    full = bounding_rect(
        [content, title_bounds, *([legend_bounds] if legend_bounds else [])]
    )
    dx = options.margin - full.x
    dy = options.margin - full.y
    padding = 2 * options.margin
    return FlowDiagram(
        app_name=app_name,
        canvas=Rect(
            x=0,
            y=0,
            width=max(full.width + padding, padding),
            height=max(full.height + padding, padding),
        ),
        title_bounds=title_bounds.translated(dx, dy),
        legend=legend,
        legend_bounds=legend_bounds.translated(dx, dy) if legend_bounds else None,
        nodes=[
            node.model_copy(update={"bounds": node.bounds.translated(dx, dy)})
            for node in nodes
        ],
        edges=[_translate_edge(edge, dx, dy) for edge in edges],
    )


def _translate_edge(edge: DiagramEdge, dx: int, dy: int) -> DiagramEdge:
    """Shift a connector and its label by the given offset."""
    return edge.model_copy(
        update={
            "waypoints": [
                Point(x=point.x + dx, y=point.y + dy) for point in edge.waypoints
            ],
            "label_bounds": (
                edge.label_bounds.translated(dx, dy)
                if edge.label_bounds is not None
                else None
            ),
        }
    )


@lru_cache(maxsize=None)
def _load_font(size: int) -> ImageFont.FreeTypeFont:
    """Load and memoize the scalable font Pillow ships with."""
    return ImageFont.load_default(size=size)


def measure_text(text: str, size: int) -> int:
    """Measure the advance width of a string at the given size."""
    return int(_load_font(size).getlength(text))


def fit_text(text: str, max_width: int, size: int) -> str:
    """Shorten a string with an ellipsis until it fits the available width."""
    text = text.strip()
    if not text or measure_text(text, size) <= max_width:
        return text

    # Trim one character at a time; strings at this scale make a search unnecessary.
    trimmed = text
    while trimmed and measure_text(trimmed + _ELLIPSIS, size) > max_width:
        trimmed = trimmed[:-1]
    return trimmed + _ELLIPSIS if trimmed else ""
