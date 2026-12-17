"""Renderable flow-diagram model produced by the deterministic layout stage.

Every coordinate drawn into a diagram image originates here. The layout stage owns
all geometry, including text measurement, so the renderer only paints what this
model already decided.
"""

from enum import Enum
from typing import Annotated

from pydantic import Field

from src.features.wireframe.domain_models.common import HEX_COLOR_PATTERN, StrictModel
from src.features.wireframe.domain_models.wireframe import FlowId

# -------------------------
# Enums
# -------------------------


class DiagramEdgeKind(str, Enum):
    """
    What a connector stands for, which decides how it is drawn.
    """

    flow = "flow"
    navigation = "navigation"
    sign_in = "sign_in"
    bypass = "bypass"
    broken = "broken"
    tree = "tree"


class DiagramView(str, Enum):
    """
    The kinds of diagram a run has.
    """

    site_map = "site_map"
    journey = "journey"


class NodeStyle(str, Enum):
    """
    How a node is drawn: a screen card, a heading, or a plain item of a list.
    """

    card = "card"
    heading = "heading"
    item = "item"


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

    screen_id: str = Field(
        description="Screen this node was laid out from, or the section of a heading."
    )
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
    optional: bool = Field(
        default=False,
        description="Whether the card is an optional step, drawn with a dashed border.",
    )
    footer: str = Field(
        default="",
        description="Bottom line of the card, already truncated; the screen ID when "
        "empty.",
    )
    style: NodeStyle = Field(
        default=NodeStyle.card, description="How the node is drawn."
    )
    locked: bool = Field(
        default=False,
        description="Whether a lock is drawn on the node: a page that requires "
        "signing in.",
    )


class DiagramEdge(StrictModel):
    """One connector drawn between two nodes."""

    flow_id: FlowId | None = Field(
        default=None,
        description="Flow this edge was laid out from, or null for other links.",
    )
    kind: DiagramEdgeKind = Field(
        default=DiagramEdgeKind.flow,
        description="What the connector stands for: a flow, persistent navigation, "
        "signing in, the way past optional steps, or a missing link.",
    )
    from_node: str = Field(description="Screen, or section, the connector leaves.")
    to_node: str = Field(description="Screen the connector reaches.")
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
    main_path: bool = Field(
        default=True,
        description=(
            "Whether a flow connector belongs to a main path and is drawn dark "
            "rather than faint."
        ),
    )


class DiagramGroup(StrictModel):
    """A panel drawn behind the cards that belong together, such as a section."""

    group_id: str = Field(
        description="Element the panel stands for, such as a section."
    )
    bounds: Rect = Field(description="Placed position and size of the panel.")
    title: str = Field(description="Panel heading, already truncated to fit.")
    subtitle: str = Field(default="", description="Second line, already truncated.")


class FlowDiagram(StrictModel):
    """
    A fully positioned navigation overview, ready to be painted.
    """

    app_name: str = Field(description="Application name shown as the diagram title.")
    canvas: Rect = Field(
        description="Computed canvas extent; always anchored at the origin."
    )
    title_bounds: Rect = Field(description="Placed box of the diagram title.")
    legend: str = Field(
        default="", description="Line under the title saying how to read it."
    )
    legend_bounds: Rect | None = Field(
        default=None, description="Placed box of the legend, or null without one."
    )
    groups: list[DiagramGroup] = Field(default_factory=list)
    nodes: list[DiagramNode] = Field(default_factory=list)
    edges: list[DiagramEdge] = Field(default_factory=list)
