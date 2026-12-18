"""Measuring, placing and painting of the diagrams.

The views measure text with the same font the renderer paints it in, so a label that
fits when it is placed also fits when it is drawn; that shared font is why measuring
and painting live together. Placing turns what a view laid out into a finished
diagram, with its title, legend and canvas. The painting makes no placement
decisions of its own: every coordinate it draws comes from the diagram models, so
changing the look of a diagram never changes where its elements are.
"""

import math
from functools import lru_cache
from io import BytesIO

from PIL import Image, ImageDraw, ImageFont

from src.features.wireframe.domain_models.diagram import (
    TEMPLATE_MARK,
    Diagram,
    DiagramOptions,
    DiagramPoint,
    DiagramRect,
    DiagramText,
    JourneyCard,
    JourneyDiagram,
    JourneyLink,
    JourneyLinkKind,
    SiteMapDiagram,
    SiteMapPage,
)

# -------------------------
# Text: font, measuring and fitting
# -------------------------

# Horizontal padding between a screen card's border and its text.
CARD_PADDING = 12

# Room a lock takes at the right end of a heading or a page.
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


def place_title_and_canvas(
    title: str,
    legend: str,
    boxes: list[DiagramRect],
    points: list[DiagramPoint],
    options: DiagramOptions,
) -> tuple[Diagram, int, int]:
    """Place the title and legend above a diagram's content and size the canvas.

    A view lays its elements out wherever suits it, then passes the boxes they take
    up and the points its lines pass through. This places the title, and the legend
    when there is one, above them, and makes the canvas big enough for everything
    with a margin all round. It returns the frame of the diagram (its title, legend
    and canvas) and how far the view must move its own elements, right and down, so
    that they land inside that frame. The title is never shortened: the canvas grows
    to hold it.
    """
    # The canvas must cover every box, and every point a line passes through.
    content = _bounding_rect(
        boxes
        + [DiagramRect(x=point.x, y=point.y, width=0, height=0) for point in points]
    )

    title_size = options.title_font_size + 6
    title = title.strip()
    top = content.y - options.row_gap
    legend_box = None
    if legend:
        legend_height = options.detail_font_size + 4
        legend_box = DiagramRect(
            x=content.x,
            y=top - legend_height,
            width=measure_text(legend, options.detail_font_size),
            height=legend_height,
        )
        top = legend_box.y - 6
    title_box = DiagramRect(
        x=content.x,
        y=top - (title_size + 4),
        width=measure_text(title, title_size),
        height=title_size + 4,
    )

    full = _bounding_rect([content, title_box, *([legend_box] if legend_box else [])])
    dx = options.margin - full.x
    dy = options.margin - full.y
    padding = 2 * options.margin
    frame = Diagram(
        title=DiagramText(text=title, bounds=title_box.translated(dx, dy)),
        legend=(
            DiagramText(text=legend, bounds=legend_box.translated(dx, dy))
            if legend_box
            else None
        ),
        canvas=DiagramRect(
            x=0,
            y=0,
            width=max(full.width + padding, padding),
            height=max(full.height + padding, padding),
        ),
    )
    return frame, dx, dy


def _bounding_rect(rects: list[DiagramRect]) -> DiagramRect:
    """Return the smallest rectangle enclosing every input rectangle."""
    # An empty diagram has no extent; the canvas then holds the title and margins.
    if not rects:
        return DiagramRect(x=0, y=0, width=0, height=0)

    left = min(rect.x for rect in rects)
    top = min(rect.y for rect in rects)
    right = max(rect.right for rect in rects)
    bottom = max(rect.bottom for rect in rects)
    return DiagramRect(x=left, y=top, width=right - left, height=bottom - top)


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


def render_png(diagram: Diagram, options: DiagramOptions | None = None) -> bytes:
    """Paint a finished diagram and return the encoded PNG bytes."""
    options = options or DiagramOptions()
    image = Image.new("RGB", (diagram.canvas.width, diagram.canvas.height), BACKGROUND)
    draw = ImageDraw.Draw(image)

    _draw_title(draw, diagram, options)
    if isinstance(diagram, SiteMapDiagram):
        _draw_site_map(draw, diagram, options)
    elif isinstance(diagram, JourneyDiagram):
        _draw_journey(draw, diagram, options)
    else:
        raise TypeError(f"There is no painting for a {type(diagram).__name__}.")

    buffer = BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def _draw_title(
    draw: ImageDraw.ImageDraw, diagram: Diagram, options: DiagramOptions
) -> None:
    """Write the title above the diagram, and the legend under it."""
    title = diagram.title
    draw.text(
        (title.bounds.x, title.bounds.center.y),
        title.text,
        font=diagram_font(options.title_font_size + 6),
        fill=TITLE_TEXT,
        anchor="lm",
    )
    if diagram.legend is not None:
        legend = diagram.legend
        draw.text(
            (legend.bounds.x, legend.bounds.center.y),
            legend.text,
            font=diagram_font(options.detail_font_size),
            fill=DETAIL_TEXT,
            anchor="lm",
        )


# -------------------------
# Painting the site map
# -------------------------


def _draw_site_map(
    draw: ImageDraw.ImageDraw, diagram: SiteMapDiagram, options: DiagramOptions
) -> None:
    """Paint the lines that hang each page from the one above it, then the pages."""
    # The lines go first, so that the pages always sit on top of them.
    for area in diagram.areas:
        for page in area.pages:
            if page.connector:
                draw.line(
                    [(point.x, point.y) for point in page.connector],
                    fill=SECONDARY_EDGE,
                    width=1,
                )
    for area in diagram.areas:
        _draw_heading(draw, area.heading, options)
        for page in area.pages:
            _draw_page(draw, page, options)


def _draw_heading(
    draw: ImageDraw.ImageDraw, page: SiteMapPage, options: DiagramOptions
) -> None:
    """Paint a dark heading with its name, and a lock when it requires signing in."""
    box = page.bounds
    draw.rounded_rectangle(
        (box.x, box.y, box.right, box.bottom), radius=CARD_RADIUS, fill=HEADING_FILL
    )
    _draw_page_text(draw, page, options, CARD_TITLE_TEXT)
    if page.locked:
        _draw_lock(draw, box.right - LOCK_SPACE // 2 - 4, box.center.y, CARD_TITLE_TEXT)


def _draw_page(
    draw: ImageDraw.ImageDraw, page: SiteMapPage, options: DiagramOptions
) -> None:
    """Paint a rounded page, with a lock when it requires signing in."""
    box = page.bounds
    draw.rounded_rectangle(
        (box.x, box.y, box.right, box.bottom),
        radius=box.height // 2,
        fill=CARD_FILL,
        outline=CARD_BORDER,
        width=2,
    )
    _draw_page_text(draw, page, options, TITLE_TEXT)
    if page.locked:
        _draw_lock(draw, box.right - LOCK_SPACE // 2 - 6, box.center.y, LOCK_COLOR)


def _draw_page_text(
    draw: ImageDraw.ImageDraw, page: SiteMapPage, options: DiagramOptions, color: str
) -> None:
    """Write a page's name, followed in grey by the template mark when it is one."""
    box = page.bounds
    left = box.x + CARD_PADDING
    draw.text(
        (left, box.center.y),
        page.name,
        font=diagram_font(options.title_font_size),
        fill=color,
        anchor="lm",
    )
    if page.template:
        draw.text(
            (
                left + measure_text(page.name + " ", options.title_font_size),
                box.center.y,
            ),
            TEMPLATE_MARK,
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


# -------------------------
# Painting a journey
# -------------------------

# Colour, width and whether it is dashed, for every kind of link. Every way a journey
# moves on looks alike, since its label says what it is; only the way past optional
# steps is dashed, like their cards, and a missing link is red.
_LINK_STYLES: dict[JourneyLinkKind, tuple[str, int, bool]] = {
    JourneyLinkKind.flow: (PRIMARY_EDGE, 2, False),
    JourneyLinkKind.navigation: (PRIMARY_EDGE, 2, False),
    JourneyLinkKind.sign_in: (PRIMARY_EDGE, 2, False),
    JourneyLinkKind.bypass: (SECONDARY_EDGE, 2, True),
    JourneyLinkKind.broken: (BROKEN_EDGE, 2, True),
}


def _draw_journey(
    draw: ImageDraw.ImageDraw, diagram: JourneyDiagram, options: DiagramOptions
) -> None:
    """Paint the links between the steps, then the cards."""
    # The links go first, so that the cards always sit on top of them.
    for link in diagram.links:
        _draw_link(draw, link, options)
    for card in diagram.cards:
        _draw_card(draw, card, options)


def _draw_card(
    draw: ImageDraw.ImageDraw, card: JourneyCard, options: DiagramOptions
) -> None:
    """Paint a screen card: its coloured header with the name, the route and the id."""
    box = card.bounds
    outline = (box.x, box.y, box.right, box.bottom)
    header_bottom = box.y + CARD_HEADER_HEIGHT

    draw.rounded_rectangle(outline, radius=CARD_RADIUS, fill=CARD_FILL)
    # The header is a rounded rectangle whose lower corners are squared off again.
    draw.rounded_rectangle(
        (box.x, box.y, box.right, header_bottom),
        radius=CARD_RADIUS,
        fill=card.color,
    )
    draw.rectangle(
        (box.x, header_bottom - CARD_RADIUS, box.right, header_bottom),
        fill=card.color,
    )
    # Drawing the border last keeps it unbroken over the header fill.
    if card.optional:
        _draw_dashed_card_border(draw, box, OPTIONAL_BORDER)
    else:
        draw.rounded_rectangle(
            outline, radius=CARD_RADIUS, outline=CARD_BORDER, width=2
        )

    text_left = box.x + CARD_PADDING
    draw.text(
        (text_left, box.y + CARD_HEADER_HEIGHT // 2),
        card.name,
        font=diagram_font(options.title_font_size),
        fill=CARD_TITLE_TEXT,
        anchor="lm",
    )
    draw.text(
        (text_left, header_bottom + CARD_PADDING + options.detail_font_size // 2),
        card.route,
        font=diagram_font(options.detail_font_size),
        fill=DETAIL_TEXT,
        anchor="lm",
    )
    draw.text(
        (text_left, box.bottom - CARD_PADDING - options.detail_font_size // 2),
        card.screen_id,
        font=diagram_font(options.detail_font_size),
        fill=DETAIL_TEXT,
        anchor="lm",
    )


def _draw_link(
    draw: ImageDraw.ImageDraw, link: JourneyLink, options: DiagramOptions
) -> None:
    """Paint one link, its arrow head, and its label."""
    color, width, dashed = _LINK_STYLES[link.kind]

    points = [(point.x, point.y) for point in link.points]
    if dashed:
        _draw_dashed_line(draw, points, color, width)
    else:
        draw.line(points, fill=color, width=width)
    _draw_arrow_head(draw, link.points[-2], link.points[-1], color)

    if link.label is None:
        return

    # The label sits on the background colour so the link does not cross the text.
    box = link.label.bounds.expanded(2)
    draw.rectangle((box.x, box.y, box.right, box.bottom), fill=BACKGROUND)
    center = link.label.bounds.center
    draw.text(
        (center.x, center.y),
        link.label.text,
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


def _draw_dashed_card_border(
    draw: ImageDraw.ImageDraw, box: DiagramRect, color: str
) -> None:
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
    draw: ImageDraw.ImageDraw, start: DiagramPoint, end: DiagramPoint, color: str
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
