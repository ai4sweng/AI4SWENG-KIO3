"""Deterministic placement of a skeleton's site map.

The site map shows how its pages hang from one another, as people find them by
navigating, not as sections group them. Each area starts at a home page: the
application's entry when it is public, and the page each actor lands on after
signing in. Under a home hang the destinations of the persistent menus of its
area; under each page, the pages its flows and tabs open, so that a detail page
hangs from its list and a step of a process from the one before. Every page
appears once, under the first page that reaches it.

Signing in is not a page of the map: a lock marks the pages that need it, and
nothing hangs from a sign-in screen. A public application lists its sign-in
screen apart, with the public pages it leads to, such as registration; a private
one, whose entry is its sign-in screen, leaves them out. A page reached once per
item, whose route carries a parameter, is marked as a template.
"""

import re
from collections import deque
from collections.abc import Callable

from src.features.wireframe.domain_models.flow_diagram import (
    DiagramEdge,
    DiagramEdgeKind,
    DiagramNode,
    FlowDiagram,
    NodeStyle,
    Point,
    Rect,
    RenderOptions,
)
from src.features.wireframe.domain_models.wireframe import UIScreenBase
from src.features.wireframe.services.layout import (
    CARD_PADDING,
    LOCK_SPACE,
    anchor_to_origin,
    measure_text,
)
from src.features.wireframe.services.navigation import NavigationModel
from src.features.wireframe.structured_output import WireframeSkeletonSpec

SITE_MAP_OPTIONS = RenderOptions(column_gap=48, row_gap=10)

TEMPLATE = "template"
_OTHER_PAGES = "Other pages"
_HEADING_HEIGHT = 36
_ITEM_HEIGHT = 30
# How far each level sits right of the one above, with its branch halfway.
_INDENT = 24
# Unused by headings and items, which carry no accent, but required of a node.
_NO_ACCENT = "#94a3b8"
# A route parameter, such as {productId} or :productId.
_ROUTE_PARAMETER = re.compile(r"\{[^}]+\}|/:[A-Za-z]")


def build_site_map(
    skeleton: WireframeSkeletonSpec, options: RenderOptions | None = None
) -> FlowDiagram:
    """Place each area of the application as a tree of its pages."""
    options = options or SITE_MAP_OPTIONS
    screens = {screen.id: screen for screen in skeleton.screens}
    children = _hierarchy(skeleton, screens)

    nodes: list[DiagramNode] = []
    edges: list[DiagramEdge] = []
    left = 0
    for column, home in enumerate(children.get(None, [])):
        rows = list(_depth_first(home, children))
        width = max(
            _text_width(screens.get(page), page, options) + depth * _INDENT
            for page, depth in rows
        )
        placed: dict[str, Rect] = {}
        for row, (page, depth) in enumerate(rows):
            screen = screens.get(page)
            if row == 0:
                bounds = Rect(x=left, y=0, width=width, height=_HEADING_HEIGHT)
            else:
                bounds = Rect(
                    x=left + depth * _INDENT,
                    y=_HEADING_HEIGHT
                    + options.row_gap
                    + (row - 1) * (_ITEM_HEIGHT + options.row_gap),
                    width=width - depth * _INDENT,
                    height=_ITEM_HEIGHT,
                )
            placed[page] = bounds
            nodes.append(
                DiagramNode(
                    screen_id=page,
                    bounds=bounds,
                    rank=column,
                    order=row,
                    title=screen.name if screen else _OTHER_PAGES,
                    subtitle=TEMPLATE if screen and _is_template(screen) else "",
                    accent_color=_NO_ACCENT,
                    style=NodeStyle.heading if row == 0 else NodeStyle.item,
                    locked=bool(screen) and not screen.is_public,
                )
            )
            if row:
                parent = placed[_parent_of(page, children)]
                branch = parent.x + _INDENT // 2
                edges.append(
                    DiagramEdge(
                        kind=DiagramEdgeKind.tree,
                        from_node=_parent_of(page, children),
                        to_node=page,
                        waypoints=[
                            Point(x=branch, y=parent.bottom),
                            Point(x=branch, y=bounds.center.y),
                            Point(x=bounds.x, y=bounds.center.y),
                        ],
                    )
                )
        left += width + options.column_gap

    legend = []
    if any(node.locked for node in nodes):
        legend.append("Lock: requires signing in")
    if any(node.subtitle for node in nodes):
        legend.append("template: one page per item, such as a product")
    return anchor_to_origin(
        site_map_title(skeleton),
        nodes,
        edges,
        options,
        legend=" · ".join(legend),
    )


def _hierarchy(
    skeleton: WireframeSkeletonSpec, screens: dict[str, UIScreenBase]
) -> dict[str | None, list[str]]:
    """The pages under each page, in the order they are found; homes under None."""
    navigation = NavigationModel(skeleton)
    architecture = skeleton.information_architecture
    sign_ins = navigation.sign_in_screen_ids
    flows: dict[str, list[str]] = {}
    for flow in skeleton.flows:
        flows.setdefault(flow.from_screen, []).append(flow.to_screen)

    children: dict[str | None, list[str]] = {None: []}
    placed: set[str] = set()

    def grow(home: str, opens: Callable[[str], bool]) -> None:
        """Hang from a home the pages its area reaches and opens, breadth first."""
        children[None].append(home)
        placed.add(home)
        queue = deque([home])
        while queue:
            page = queue.popleft()
            screen = screens[page]
            # What flows and tabs open hangs from the page that opens it; menu
            # destinations, from the home.
            targets = [(target, page) for target in flows.get(page, [])]
            targets += [(target, page) for target in screen.section_navigation]
            targets += [(target, home) for target in screen.global_navigation]
            for target, parent in targets:
                if (
                    target in placed
                    or target not in screens
                    or target in sign_ins
                    or not opens(target)
                ):
                    continue
                placed.add(target)
                children.setdefault(parent, []).append(target)
                queue.append(target)

    # The public area belongs to everyone, and to the actors that have no home of
    # their own: signing in takes them back to where they were.
    homeless = {
        actor.id
        for actor in architecture.actors
        if actor.after_sign_in_screen_id not in screens
    }
    entry = architecture.entry_screen_id
    public = entry in screens and screens[entry].is_public and entry not in sign_ins
    if public:
        grow(
            entry,
            lambda page: (
                screens[page].is_public
                or bool(homeless & set(screens[page].allowed_actor_ids))
            ),
        )
    for actor in architecture.actors:
        home = actor.after_sign_in_screen_id
        if home in screens and home not in placed and home not in sign_ins:
            grow(
                home,
                lambda page, actor_id=actor.id: navigation.can_open(actor_id, page),
            )
    # A public application lists its sign-in screens apart, with the public pages
    # they lead to; a private one leaves them out.
    if public:
        for sign_in in sorted(sign_ins, key=list(screens).index):
            if sign_in not in placed:
                grow(sign_in, lambda page: screens[page].is_public)
    else:
        placed |= sign_ins
        for sign_in in sign_ins:
            for target in screens[sign_in].section_navigation + flows.get(sign_in, []):
                if target in screens and screens[target].is_public:
                    placed.add(target)

    others = [screen_id for screen_id in screens if screen_id not in placed]
    if others:
        children[None].append(_OTHER_PAGES)
        children[_OTHER_PAGES] = others
    return children


def site_map_title(skeleton: WireframeSkeletonSpec) -> str:
    """The title of the site map."""
    return f"{skeleton.app_name} · Site map"


def _depth_first(home: str, children: dict[str | None, list[str]]):
    """Each page of a tree with its depth, parents before their children."""
    stack = [(home, 0)]
    while stack:
        page, depth = stack.pop()
        yield page, depth
        stack.extend((child, depth + 1) for child in reversed(children.get(page, [])))


def _parent_of(page: str, children: dict[str | None, list[str]]) -> str:
    return next(
        parent for parent, pages in children.items() if parent and page in pages
    )


def _is_template(screen: UIScreenBase) -> bool:
    return bool(_ROUTE_PARAMETER.search(screen.route))


def _text_width(screen: UIScreenBase | None, page: str, options: RenderOptions) -> int:
    """Width a heading or an item needs for its name, its mark and its lock."""
    if screen is None:
        return measure_text(_OTHER_PAGES, options.title_font_size) + 2 * CARD_PADDING
    width = measure_text(screen.name, options.title_font_size) + 2 * CARD_PADDING
    if _is_template(screen):
        width += measure_text(" ", options.title_font_size)
        width += measure_text(TEMPLATE, options.detail_font_size)
    if not screen.is_public:
        width += LOCK_SPACE
    return width
