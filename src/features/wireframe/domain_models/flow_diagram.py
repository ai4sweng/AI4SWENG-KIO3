"""Renderable flow-diagram model produced by the deterministic layout stage.

Every coordinate drawn into a diagram image originates here. The layout stage owns
all geometry, including text measurement, so the renderer only paints what this
model already decided.
"""

from enum import Enum
from typing import Annotated

from pydantic import Field

from src.features.wireframe.domain_models.common import HEX_COLOR_PATTERN, StrictModel
from src.features.wireframe.domain_models.wireframe import FlowId, ScreenId

# -------------------------
# Enums
# -------------------------


class LayoutStrategy(str, Enum):
    """
    Arrangement the layout stage applies to the screen graph.
    """

    columnar = "columnar"


# -------------------------
# Geometry primitives
# -------------------------


class Point(StrictModel):
    """A single position on the diagram canvas, in pixels."""

    x: int
    y: int


class Rect(StrictModel):
    """An axis-aligned rectangle on the diagram canvas, in pixels."""

    x: int
    y: int
    width: Annotated[int, Field(ge=0)]
    height: Annotated[int, Field(ge=0)]

    @property
    def right(self) -> int:
        """X coordinate of the right edge."""
        return self.x + self.width

    @property
    def bottom(self) -> int:
        """Y coordinate of the bottom edge."""
        return self.y + self.height

    @property
    def center(self) -> Point:
        """Midpoint of the rectangle."""
        return Point(x=self.x + self.width // 2, y=self.y + self.height // 2)

    def translated(self, dx: int, dy: int) -> "Rect":
        """Return a copy shifted by the given offset."""
        return Rect(x=self.x + dx, y=self.y + dy, width=self.width, height=self.height)

    def expanded(self, amount: int) -> "Rect":
        """Return a copy grown by 'amount' pixels on every side."""
        return Rect(
            x=self.x - amount,
            y=self.y - amount,
            width=self.width + 2 * amount,
            height=self.height + 2 * amount,
        )

    def intersects(self, other: "Rect") -> bool:
        """Whether two rectangles overlap; shared edges do not count as overlap."""
        return not (
            self.right <= other.x
            or other.right <= self.x
            or self.bottom <= other.y
            or other.bottom <= self.y
        )

    def contains(self, other: "Rect") -> bool:
        """Whether 'other' lies fully inside this rectangle."""
        return (
            other.x >= self.x
            and other.y >= self.y
            and other.right <= self.right
            and other.bottom <= self.bottom
        )


def bounding_rect(rects: list[Rect]) -> Rect:
    """Return the smallest rectangle enclosing every input rectangle."""
    # An empty diagram has no extent; callers expand this to the configured margin.
    if not rects:
        return Rect(x=0, y=0, width=0, height=0)

    left = min(rect.x for rect in rects)
    top = min(rect.y for rect in rects)
    right = max(rect.right for rect in rects)
    bottom = max(rect.bottom for rect in rects)
    return Rect(x=left, y=top, width=right - left, height=bottom - top)


# -------------------------
# Render configuration
# -------------------------


class RenderOptions(StrictModel):
    """
    Presentation settings supplied by the caller, never by the LLM.
    """

    layout: LayoutStrategy = Field(
        default=LayoutStrategy.columnar,
        description="Arrangement applied to the screen graph.",
    )
    node_width: Annotated[int, Field(ge=80)] = 220
    node_height: Annotated[int, Field(ge=48)] = 100
    column_gap: Annotated[int, Field(ge=0)] = 120
    row_gap: Annotated[int, Field(ge=0)] = 40
    margin: Annotated[int, Field(ge=0)] = 48
    title_font_size: Annotated[int, Field(ge=6)] = 16
    detail_font_size: Annotated[int, Field(ge=6)] = 12
    label_font_size: Annotated[int, Field(ge=6)] = 11
    label_max_width: Annotated[int, Field(ge=40)] = 190


# -------------------------
# Diagram elements
# -------------------------


class DiagramNode(StrictModel):
    """One screen placed on the canvas."""

    screen_id: ScreenId = Field(description="Screen this node was laid out from.")
    bounds: Rect = Field(description="Placed position and size of the screen card.")
    rank: Annotated[
        int, Field(ge=0, description="Column index assigned by the layout.")
    ]
    order: Annotated[int, Field(ge=0, description="Position within the column.")]
    title: str = Field(description="Screen name, already truncated to fit the card.")
    subtitle: str = Field(default="", description="Route, already truncated to fit.")
    accent_color: Annotated[
        str,
        Field(pattern=HEX_COLOR_PATTERN, description="Heading colour for the card."),
    ]


class DiagramEdge(StrictModel):
    """One navigation flow drawn between two nodes."""

    flow_id: FlowId = Field(description="Flow this edge was laid out from.")
    from_node: ScreenId
    to_node: ScreenId
    waypoints: list[Point] = Field(
        min_length=2,
        description="Ordered points the connector passes through.",
    )
    label: str = Field(
        default="", description="Trigger label, already truncated to fit."
    )
    label_bounds: Rect | None = Field(
        default=None,
        description="Placed label box, or null when the edge carries no label.",
    )
    is_primary: bool = Field(
        default=True,
        description="Whether the renderer draws this as a primary flow.",
    )


class FlowDiagram(StrictModel):
    """
    A fully positioned navigation overview, ready to be painted.
    """

    app_name: str = Field(description="Application name shown as the diagram title.")
    canvas: Rect = Field(
        description="Computed canvas extent; always anchored at the origin."
    )
    title_bounds: Rect = Field(description="Placed box of the diagram title.")
    nodes: list[DiagramNode] = Field(default_factory=list)
    edges: list[DiagramEdge] = Field(default_factory=list)
