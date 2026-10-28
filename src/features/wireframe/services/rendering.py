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
    DiagramNode,
    FlowDiagram,
    Point,
    RenderOptions,
)
from src.features.wireframe.services.layout import CARD_PADDING, diagram_font

# Palette
BACKGROUND = "#f8fafc"
CARD_FILL = "#ffffff"
CARD_BORDER = "#e2e8f0"
TITLE_TEXT = "#0f172a"
CARD_TITLE_TEXT = "#ffffff"
DETAIL_TEXT = "#64748b"
PRIMARY_EDGE = "#475569"
SECONDARY_EDGE = "#a8b3c2"

CARD_RADIUS = 10
CARD_HEADER_HEIGHT = 30
ARROW_SIZE = 9


def render_png(diagram: FlowDiagram, options: RenderOptions | None = None) -> bytes:
    """Paint a positioned diagram and return the encoded PNG bytes."""
    options = options or RenderOptions()
    image = Image.new("RGB", (diagram.canvas.width, diagram.canvas.height), BACKGROUND)
    draw = ImageDraw.Draw(image)

    _draw_title(draw, diagram, options)
    # Connectors are painted first so the cards always sit on top of them.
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
    """Write the application name above the diagram."""
    box = diagram.title_bounds
    draw.text(
        (box.x, box.center.y),
        diagram.app_name,
        font=diagram_font(options.title_font_size + 6),
        fill=TITLE_TEXT,
        anchor="lm",
    )


def _draw_node(
    draw: ImageDraw.ImageDraw, node: DiagramNode, options: RenderOptions
) -> None:
    """Paint one screen card with its accent header."""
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
        node.screen_id,
        font=diagram_font(options.detail_font_size),
        fill=DETAIL_TEXT,
        anchor="lm",
    )


def _draw_edge(
    draw: ImageDraw.ImageDraw, edge: DiagramEdge, options: RenderOptions
) -> None:
    """Paint one connector, its arrow head, and its label."""
    color = PRIMARY_EDGE if edge.is_primary else SECONDARY_EDGE
    width = 2 if edge.is_primary else 1

    draw.line([(point.x, point.y) for point in edge.waypoints], fill=color, width=width)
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
