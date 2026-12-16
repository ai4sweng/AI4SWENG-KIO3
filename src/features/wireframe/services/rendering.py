"""Painting of a positioned flow diagram into a PNG image.

Every coordinate drawn here comes from the ``FlowDiagram``; this module makes no
placement decisions of its own, so changing the look of a diagram never changes
where its elements are.
"""

import math
from io import BytesIO

from PIL import Image, ImageDraw

from src.features.wireframe.domain_models.flow_diagram import (
    DiagramEdge,
    DiagramEdgeKind,
    DiagramGroup,
    DiagramNode,
    NodeStyle,
    FlowDiagram,
    Point,
    Rect,
    RenderOptions,
)
from src.features.wireframe.services.layout import (
    CARD_PADDING,
    LOCK_SPACE,
    diagram_font,
    measure_text,
)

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
GROUP_FILL = "#eef2f7"
GROUP_BORDER = "#d5dde8"
HEADING_FILL = "#334155"
LOCK_COLOR = "#64748b"

CARD_RADIUS = 10
CARD_HEADER_HEIGHT = 30
ARROW_SIZE = 9
DASH_LENGTH = 7
DASH_GAP = 5

# Colour, width and whether it is dashed, for every connector that is not a flow.
# Every way a journey moves on looks alike, since its label says what it is; only
# the way past optional steps is dashed, like their cards, and a missing link is
# red. Tree branches are thin and carry no arrow.
_EDGE_STYLES: dict[DiagramEdgeKind, tuple[str, int, bool]] = {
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
    # Panels go beneath everything; connectors before the cards, so that the cards
    # always sit on top of them.
    for group in diagram.groups:
        _draw_group(draw, group, options)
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


def _draw_group(
    draw: ImageDraw.ImageDraw, group: DiagramGroup, options: RenderOptions
) -> None:
    """Paint a panel with its heading and second line at the top."""
    box = group.bounds
    draw.rounded_rectangle(
        (box.x, box.y, box.right, box.bottom),
        radius=CARD_RADIUS,
        fill=GROUP_FILL,
        outline=GROUP_BORDER,
        width=1,
    )
    draw.text(
        (box.x + CARD_PADDING, box.y + CARD_PADDING + options.title_font_size // 2),
        group.title,
        font=diagram_font(options.title_font_size),
        fill=TITLE_TEXT,
        anchor="lm",
    )
    draw.text(
        (
            box.x + CARD_PADDING,
            box.y
            + 2 * CARD_PADDING
            + options.title_font_size
            + options.detail_font_size // 2,
        ),
        group.subtitle,
        font=diagram_font(options.detail_font_size),
        fill=DETAIL_TEXT,
        anchor="lm",
    )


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
    if edge.kind is DiagramEdgeKind.flow:
        color = PRIMARY_EDGE if edge.is_primary else SECONDARY_EDGE
        width, dashed = (2 if edge.is_primary else 1), False
    else:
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
