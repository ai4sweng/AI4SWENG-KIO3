"""The diagrams of a run as they are drawn: what goes where on the canvas.

Every coordinate painted into a diagram image comes from these models. The views
(diagram_site_map and diagram_journey) decide what a diagram shows and where each of
its elements goes; the renderer only paints what the models already say. A common
base holds what every diagram has, its title, legend and canvas, and each kind of
diagram adds its own elements. Classes shared by every kind start with Diagram, those
of the site map with SiteMap, and those of a journey with Journey.
"""

from enum import Enum
from typing import Annotated

from pydantic import Field

from src.features.wireframe.domain_models.common import HEX_COLOR_PATTERN, StrictModel
from src.features.wireframe.domain_models.wireframe import FlowId

# -------------------------
# Common to every diagram
# -------------------------


class DiagramView(str, Enum):
    """
    The kinds of diagram a run has.
    """

    site_map = "site_map"
    journey = "journey"


class DiagramPoint(StrictModel):
    """A position on the canvas, in pixels."""

    x: int
    y: int

    def translated(self, dx: int, dy: int) -> "DiagramPoint":
        """Return a copy shifted by the given offset."""
        return DiagramPoint(x=self.x + dx, y=self.y + dy)


class DiagramRect(StrictModel):
    """An axis-aligned rectangle on the canvas, in pixels."""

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
    def center(self) -> DiagramPoint:
        """Midpoint of the rectangle."""
        return DiagramPoint(x=self.x + self.width // 2, y=self.y + self.height // 2)

    def translated(self, dx: int, dy: int) -> "DiagramRect":
        """Return a copy shifted by the given offset."""
        return DiagramRect(
            x=self.x + dx, y=self.y + dy, width=self.width, height=self.height
        )

    def expanded(self, amount: int) -> "DiagramRect":
        """Return a copy grown by 'amount' pixels on every side."""
        return DiagramRect(
            x=self.x - amount,
            y=self.y - amount,
            width=self.width + 2 * amount,
            height=self.height + 2 * amount,
        )


class DiagramText(StrictModel):
    """A line of text and the box it is placed in."""

    text: str = Field(description="The words, already shortened to fit when needed.")
    bounds: DiagramRect = Field(description="Placed box of the text.")


class DiagramOptions(StrictModel):
    """
    Sizes and spacing of a diagram, set by the code, never by the LLM.
    """

    node_width: Annotated[int, Field(ge=80)] = 220
    node_height: Annotated[int, Field(ge=48)] = 100
    column_gap: Annotated[int, Field(ge=0)] = 120
    row_gap: Annotated[int, Field(ge=0)] = 40
    margin: Annotated[int, Field(ge=0)] = 48
    title_font_size: Annotated[int, Field(ge=6)] = 16
    detail_font_size: Annotated[int, Field(ge=6)] = 12
    label_font_size: Annotated[int, Field(ge=6)] = 11
    label_max_width: Annotated[int, Field(ge=40)] = 190


class Diagram(StrictModel):
    """
    What every diagram has: a title, a legend when it needs one, and its canvas.
    """

    title: DiagramText = Field(description="The diagram's title, above the rest.")
    legend: DiagramText | None = Field(
        default=None,
        description="Line under the title saying how to read the diagram, or null "
        "without one.",
    )
    canvas: DiagramRect = Field(
        description="Size of the image; always anchored at the origin."
    )


# -------------------------
# Site map
# -------------------------

# Word written after the name of a page shown once per item, such as a product.
TEMPLATE_MARK = "template"


class SiteMapPage(StrictModel):
    """One page of the site map: the heading of an area, or a page under it."""

    screen_id: str | None = Field(
        description="Screen of the page; null for the heading of the pages that "
        "nothing reaches."
    )
    parent_id: str | None = Field(
        default=None,
        description="Page this one hangs from: the page that opens it, or the home "
        "of its area for a menu destination. Null for a heading and for a page "
        "that nothing reaches.",
    )
    name: str = Field(description="Page name.")
    bounds: DiagramRect = Field(description="Placed box of the page.")
    locked: bool = Field(
        default=False,
        description="Whether the page requires signing in, drawn as a lock.",
    )
    template: bool = Field(
        default=False,
        description="Whether the page is shown once per item, such as a product, "
        "because its route carries a parameter.",
    )
    connector: list[DiagramPoint] = Field(
        default_factory=list,
        description="Points of the line that hangs the page from the one above it; "
        "empty for a heading.",
    )


class SiteMapArea(StrictModel):
    """One column of the site map: a home and the pages found from it."""

    heading: SiteMapPage = Field(description="The home of the area, on top.")
    pages: list[SiteMapPage] = Field(
        default_factory=list,
        description="Pages under the heading, each before the pages that hang from it.",
    )


class SiteMapDiagram(Diagram):
    """
    The site map: each area of the application as a tree of its pages.
    """

    areas: list[SiteMapArea] = Field(default_factory=list)


# -------------------------
# Journey
# -------------------------


class JourneyLinkKind(str, Enum):
    """
    How a journey goes from one step to another, which decides how it is drawn.
    """

    flow = "flow"
    navigation = "navigation"
    sign_in = "sign_in"
    bypass = "bypass"
    broken = "broken"


class JourneyCard(StrictModel):
    """One step of a journey: a screen card with a coloured header."""

    screen_id: str = Field(description="Screen of the step.")
    name: str = Field(description="Screen name, already shortened to fit the card.")
    route: str = Field(description="Screen route, already shortened to fit.")
    color: Annotated[
        str,
        Field(
            pattern=HEX_COLOR_PATTERN,
            description="Header colour, by the screen's purpose.",
        ),
    ]
    optional: bool = Field(
        default=False,
        description="Whether the step is optional, drawn with a dashed border.",
    )
    bounds: DiagramRect = Field(description="Placed box of the card.")


class JourneyLink(StrictModel):
    """How the journey gets from one step to another: an arrow and its label."""

    kind: JourneyLinkKind = Field(
        description="A flow, the menu or the tabs, signing in, the way past optional "
        "steps, or a missing link."
    )
    # A step rather than a screen: a journey may visit the same screen twice, such as
    # a product page once per product, and its two cards must not be confused.
    from_step: Annotated[
        int,
        Field(
            ge=0,
            description="Step the arrow leaves: its position in the journey, from 0, "
            "which is also the position of its card in the list of cards.",
        ),
    ]
    to_step: Annotated[
        int, Field(ge=0, description="Step the arrow reaches, counted the same way.")
    ]
    points: list[DiagramPoint] = Field(
        min_length=2, description="Ordered points the arrow passes through."
    )
    label: DiagramText | None = Field(
        default=None, description="Placed label of the arrow, or null without one."
    )
    flow_id: FlowId | None = Field(
        default=None, description="Flow the arrow follows, or null for other links."
    )


class JourneyDiagram(Diagram):
    """
    The task flow of one journey: its steps in a row and how each leads to the next.
    """

    cards: list[JourneyCard] = Field(default_factory=list)
    links: list[JourneyLink] = Field(default_factory=list)
