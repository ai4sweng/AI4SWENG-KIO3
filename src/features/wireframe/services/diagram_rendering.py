"""Measuring, placing and painting of the diagrams.

The views measure text with the same font the renderer paints it in, so a label that
fits when it is placed also fits when it is drawn; that shared font is why measuring
and painting live together. The painting makes no placement decisions of its own:
every coordinate it draws comes from the ``FlowDiagram``, so changing the look of a
diagram never changes where its elements are.
"""

import math
from collections.abc import Sequence
from functools import lru_cache
from io import BytesIO

from PIL import Image, ImageDraw, ImageFont

from src.features.wireframe.domain_models.flow_diagram import (
    DiagramEdge,
    DiagramEdgeKind,
    DiagramNode,
    FlowDiagram,
    NodeStyle,
    Point,
    Rect,
    RenderOptions,
    bounding_rect,
)

# -------------------------
# Text: font, measuring and fitting
# -------------------------

# Horizontal padding between a screen card's border and its text.
CARD_PADDING = 12

# Room a lock takes at the right end of a heading or an item.
LOCK_SPACE = 20

_ELLIPSIS = "…"


@lru_cache(maxsize=None)
def _load_font(size: int) -> ImageFont.FreeTypeFont:
    """Load and memoize the scalable font Pillow ships with."""
    return ImageFont.load_default(size=size)


def diagram_font(size: int) -> ImageFont.FreeTypeFont:
    """Return the font used for both measurement and drawing."""
    # Pillow embeds this face in the wheel, so Windows and the Docker image agree.
    return _load_font(size)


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


# -------------------------
# Placing a diagram on its canvas
# -------------------------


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


# -------------------------
# Painting
# -------------------------

# Palette
BACKGROUND = "#f8fafc"
CARD_FILL = "#ffffff"
CARD_BORDER = "#e2e8f0"
TITLE_TEXT = "#0f172a"
CARD_TITLE_TEXT = "#ffffff"
DETAIL_TEXT = "#64748b"
PRIMARY_EDGE = "#475569"
SECONDARY_EDGE = "#a8b3c2"
BROKEN_EDGE = "#dc2626"
OPTIONAL_BORDER = "#94a3b8"
HEADING_FILL = "#334155"
LOCK_COLOR = "#64748b"

CARD_RADIUS = 10
CARD_HEADER_HEIGHT = 30
ARROW_SIZE = 9
DASH_LENGTH = 7
DASH_GAP = 5

# Colour, width and whether it is dashed, for every kind of connector. Every way a
# journey moves on looks alike, since its label says what it is; only the way past
# optional steps is dashed, like their cards, and a missing link is red. Tree
# branches are thin and carry no arrow.
_EDGE_STYLES: dict[DiagramEdgeKind, tuple[str, int, bool]] = {
    DiagramEdgeKind.flow: (PRIMARY_EDGE, 2, False),
    DiagramEdgeKind.navigation: (PRIMARY_EDGE, 2, False),
    DiagramEdgeKind.sign_in: (PRIMARY_EDGE, 2, False),
    DiagramEdgeKind.bypass: (SECONDARY_EDGE, 2, True),
    DiagramEdgeKind.broken: (BROKEN_EDGE, 2, True),
    DiagramEdgeKind.tree: (SECONDARY_EDGE, 1, False),
}


def render_png(diagram: FlowDiagram, options: RenderOptions | None = None) -> bytes:
    """Paint a positioned diagram and return the encoded PNG bytes."""
    options = options or RenderOptions()
    image = Image.new("RGB", (diagram.canvas.width, diagram.canvas.height), BACKGROUND)
    draw = ImageDraw.Draw(image)

    _draw_title(draw, diagram, options)
    # Connectors go before the cards, so that the cards always sit on top of them.
    for edge in diagram.edges:
        _draw_edge(draw, edge, options)
    for node in diagram.nodes:
        _draw_node(draw, node, options)

    buffer = BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def _draw_title(
    draw: ImageDraw.ImageDraw, diagram: FlowDiagram, options: RenderOptions
) -> None:
    """Write the title above the diagram, and the legend under it."""
    box = diagram.title_bounds
    draw.text(
        (box.x, box.center.y),
        diagram.app_name,
        font=diagram_font(options.title_font_size + 6),
        fill=TITLE_TEXT,
        anchor="lm",
    )
    if diagram.legend_bounds is not None:
        legend = diagram.legend_bounds
        draw.text(
            (legend.x, legend.center.y),
            diagram.legend,
            font=diagram_font(options.detail_font_size),
            fill=DETAIL_TEXT,
            anchor="lm",
        )


def _draw_heading(
    draw: ImageDraw.ImageDraw, node: DiagramNode, options: RenderOptions
) -> None:
    """Paint a dark heading with its title, and a lock when it requires signing in."""
    box = node.bounds
    draw.rounded_rectangle(
        (box.x, box.y, box.right, box.bottom), radius=CARD_RADIUS, fill=HEADING_FILL
    )
    _draw_label(draw, node, options, CARD_TITLE_TEXT)
    if node.locked:
        _draw_lock(draw, box.right - LOCK_SPACE // 2 - 4, box.center.y, CARD_TITLE_TEXT)


def _draw_item(
    draw: ImageDraw.ImageDraw, node: DiagramNode, options: RenderOptions
) -> None:
    """Paint a rounded item, with a lock when it requires signing in."""
    box = node.bounds
    draw.rounded_rectangle(
        (box.x, box.y, box.right, box.bottom),
        radius=box.height // 2,
        fill=CARD_FILL,
        outline=CARD_BORDER,
        width=2,
    )
    _draw_label(draw, node, options, TITLE_TEXT)
    if node.locked:
        _draw_lock(draw, box.right - LOCK_SPACE // 2 - 6, box.center.y, LOCK_COLOR)


def _draw_label(
    draw: ImageDraw.ImageDraw, node: DiagramNode, options: RenderOptions, color: str
) -> None:
    """Write a heading's or an item's title, followed by its subtitle in grey."""
    box = node.bounds
    left = box.x + CARD_PADDING
    draw.text(
        (left, box.center.y),
        node.title,
        font=diagram_font(options.title_font_size),
        fill=color,
        anchor="lm",
    )
    if node.subtitle:
        draw.text(
            (
                left + measure_text(node.title + " ", options.title_font_size),
                box.center.y,
            ),
            node.subtitle,
            font=diagram_font(options.detail_font_size),
            fill=DETAIL_TEXT,
            anchor="lm",
        )


def _draw_lock(draw: ImageDraw.ImageDraw, x: int, y: int, color: str) -> None:
    """Paint a small padlock centred on a point: a body with a shackle above it."""
    draw.rectangle((x - 5, y - 1, x + 5, y + 7), fill=color)
    draw.arc((x - 4, y - 9, x + 4, y + 1), start=180, end=360, fill=color, width=2)
    draw.line((x - 4, y - 4, x - 4, y), fill=color, width=2)
    draw.line((x + 4, y - 4, x + 4, y), fill=color, width=2)


def _draw_node(
    draw: ImageDraw.ImageDraw, node: DiagramNode, options: RenderOptions
) -> None:
    """Paint one node: a screen card with its accent header, a heading, or an item."""
    if node.style is NodeStyle.heading:
        _draw_heading(draw, node, options)
        return
    if node.style is NodeStyle.item:
        _draw_item(draw, node, options)
        return
    box = node.bounds
    card = (box.x, box.y, box.right, box.bottom)
    header_bottom = box.y + CARD_HEADER_HEIGHT

    draw.rounded_rectangle(card, radius=CARD_RADIUS, fill=CARD_FILL)
    # The header is a rounded rectangle whose lower corners are squared off again.
    draw.rounded_rectangle(
        (box.x, box.y, box.right, header_bottom),
        radius=CARD_RADIUS,
        fill=node.accent_color,
    )
    draw.rectangle(
        (box.x, header_bottom - CARD_RADIUS, box.right, header_bottom),
        fill=node.accent_color,
    )
    # Drawing the border last keeps it unbroken over the header fill.
    if node.optional:
        _draw_dashed_card_border(draw, box, OPTIONAL_BORDER)
    else:
        draw.rounded_rectangle(card, radius=CARD_RADIUS, outline=CARD_BORDER, width=2)

    text_left = box.x + CARD_PADDING
    draw.text(
        (text_left, box.y + CARD_HEADER_HEIGHT // 2),
        node.title,
        font=diagram_font(options.title_font_size),
        fill=CARD_TITLE_TEXT,
        anchor="lm",
    )
    draw.text(
        (text_left, header_bottom + CARD_PADDING + options.detail_font_size // 2),
        node.subtitle,
        font=diagram_font(options.detail_font_size),
        fill=DETAIL_TEXT,
        anchor="lm",
    )
    draw.text(
        (text_left, box.bottom - CARD_PADDING - options.detail_font_size // 2),
        node.footer or node.screen_id,
        font=diagram_font(options.detail_font_size),
        fill=DETAIL_TEXT,
        anchor="lm",
    )


def _draw_edge(
    draw: ImageDraw.ImageDraw, edge: DiagramEdge, options: RenderOptions
) -> None:
    """Paint one connector, its arrow head, and its label."""
    color, width, dashed = _EDGE_STYLES[edge.kind]

    points = [(point.x, point.y) for point in edge.waypoints]
    if dashed:
        _draw_dashed_line(draw, points, color, width)
    else:
        draw.line(points, fill=color, width=width)
    if edge.kind is not DiagramEdgeKind.tree:
        _draw_arrow_head(draw, edge.waypoints[-2], edge.waypoints[-1], color)

    if edge.label_bounds is None:
        return

    # The label sits on the background colour so the connector does not cross the text.
    box = edge.label_bounds.expanded(2)
    draw.rectangle((box.x, box.y, box.right, box.bottom), fill=BACKGROUND)
    center = edge.label_bounds.center
    draw.text(
        (center.x, center.y),
        edge.label,
        font=diagram_font(options.label_font_size),
        fill=color,
        anchor="mm",
    )


def _draw_dashed_line(
    draw: ImageDraw.ImageDraw,
    points: list[tuple[int, int]],
    color: str,
    width: int,
) -> None:
    """Paint a polyline as dashes, keeping the dash pattern across its bends."""
    # Distance left to draw, or to skip, before the pattern switches.
    drawing, remaining = True, DASH_LENGTH
    for (x0, y0), (x1, y1) in zip(points, points[1:]):
        length = math.hypot(x1 - x0, y1 - y0)
        position = 0.0
        while position < length:
            step = min(remaining, length - position)
            if drawing:
                start, end = position / length, (position + step) / length
                draw.line(
                    [
                        (x0 + (x1 - x0) * start, y0 + (y1 - y0) * start),
                        (x0 + (x1 - x0) * end, y0 + (y1 - y0) * end),
                    ],
                    fill=color,
                    width=width,
                )
            position += step
            remaining -= step
            if remaining <= 0:
                drawing = not drawing
                remaining = DASH_LENGTH if drawing else DASH_GAP


def _draw_dashed_card_border(draw: ImageDraw.ImageDraw, box: Rect, color: str) -> None:
    """Paint a card's border as dashes along its sides, with its rounded corners."""
    r = CARD_RADIUS
    sides = [
        [(box.x + r, box.y), (box.right - r, box.y)],
        [(box.right, box.y + r), (box.right, box.bottom - r)],
        [(box.right - r, box.bottom), (box.x + r, box.bottom)],
        [(box.x, box.bottom - r), (box.x, box.y + r)],
    ]
    for side in sides:
        _draw_dashed_line(draw, side, color, 2)
    corners = [
        ((box.x, box.y, box.x + 2 * r, box.y + 2 * r), 180),
        ((box.right - 2 * r, box.y, box.right, box.y + 2 * r), 270),
        ((box.right - 2 * r, box.bottom - 2 * r, box.right, box.bottom), 0),
        ((box.x, box.bottom - 2 * r, box.x + 2 * r, box.bottom), 90),
    ]
    for bounds, start in corners:
        draw.arc(bounds, start=start, end=start + 90, fill=color, width=2)


def _draw_arrow_head(
    draw: ImageDraw.ImageDraw, start: Point, end: Point, color: str
) -> None:
    """Paint a triangular head pointing along the final connector segment."""
    dx, dy = end.x - start.x, end.y - start.y
    length = math.hypot(dx, dy)
    # A zero-length final segment has no direction to point in.
    if length == 0:
        return

    unit_x, unit_y = dx / length, dy / length
    base_x, base_y = end.x - unit_x * ARROW_SIZE, end.y - unit_y * ARROW_SIZE
    spread_x, spread_y = -unit_y * ARROW_SIZE * 0.45, unit_x * ARROW_SIZE * 0.45
    draw.polygon(
        [
            (end.x, end.y),
            (base_x + spread_x, base_y + spread_y),
            (base_x - spread_x, base_y - spread_y),
        ],
        fill=color,
    )
