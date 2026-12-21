"""Deterministic placement of a skeleton's site map.

The site map shows how its pages hang from one another, as people find them by
navigating, not as sections group them. Each area starts at a home page: the
application's entry when it is public, and the page each actor lands on after
signing in. Under a home hang the destinations of the persistent menus of its
area; under each page, the pages its flows and tabs open, so that a detail page
hangs from its list and a step of a process from the one before. Every page
appears once, under the first page that reaches it. A page that no area reaches,
such as a private checkout that only a public cart opens when the customer lands
on a home of their own, hangs from the page that opens it; only the pages that
nothing opens go under Other pages.

Signing in is not a page of the map: a lock marks the pages that need it, and
nothing hangs from a sign-in screen. A public application lists its sign-in
screen apart, with the public pages it leads to, such as registration; a private
one, whose entry is its sign-in screen, leaves them out. A page reached once per
item, whose route carries a parameter, is marked as a template.
"""

import re
from collections import deque
from collections.abc import Callable

from src.features.wireframe.domain_models.diagram import (
    TEMPLATE_MARK,
    DiagramOptions,
    DiagramPoint,
    DiagramRect,
    SiteMapArea,
    SiteMapDiagram,
    SiteMapPage,
)
from src.features.wireframe.domain_models.wireframe import UIScreenBase
from src.features.wireframe.services.diagram_rendering import (
    CARD_PADDING,
    LOCK_SPACE,
    measure_text,
    place_title_and_canvas,
)
from src.features.wireframe.services.navigation import NavigationModel
from src.features.wireframe.structured_output import WireframeSkeletonSpec

SITE_MAP_OPTIONS = DiagramOptions(column_gap=48, row_gap=10)

_OTHER_PAGES = "Other pages"
_HEADING_HEIGHT = 36
_ITEM_HEIGHT = 30
# How far each level sits right of the one above, with its branch halfway.
_INDENT = 24
# A route parameter, such as {productId} or :productId.
_ROUTE_PARAMETER = re.compile(r"\{[^}]+\}|/:[A-Za-z]")


def build_site_map(
    skeleton: WireframeSkeletonSpec, options: DiagramOptions | None = None
) -> SiteMapDiagram:
    """Place each area of the application as a tree of its pages."""
    options = options or SITE_MAP_OPTIONS
    screens = {screen.id: screen for screen in skeleton.screens}
    children = _hierarchy(skeleton, screens)

    areas: list[SiteMapArea] = []
    left = 0
    for home in children.get(None, []):
        rows = list(_depth_first(home, children))
        width = max(
            _text_width(screens.get(page), page, options) + depth * _INDENT
            for page, depth in rows
        )
        placed: dict[str, DiagramRect] = {}
        pages: list[SiteMapPage] = []
        for row, (page, depth) in enumerate(rows):
            screen = screens.get(page)
            if row == 0:
                bounds = DiagramRect(x=left, y=0, width=width, height=_HEADING_HEIGHT)
            else:
                bounds = DiagramRect(
                    x=left + depth * _INDENT,
                    y=_HEADING_HEIGHT
                    + options.row_gap
                    + (row - 1) * (_ITEM_HEIGHT + options.row_gap),
                    width=width - depth * _INDENT,
                    height=_ITEM_HEIGHT,
                )
            placed[page] = bounds
            parent = _parent_of(page, children) if row else None
            connector: list[DiagramPoint] = []
            if parent is not None:
                above = placed[parent]
                branch = above.x + _INDENT // 2
                connector = [
                    DiagramPoint(x=branch, y=above.bottom),
                    DiagramPoint(x=branch, y=bounds.center.y),
                    DiagramPoint(x=bounds.x, y=bounds.center.y),
                ]
            pages.append(
                SiteMapPage(
                    screen_id=page if screen else None,
                    # The pages nothing reaches hang from a heading that is no page.
                    parent_id=parent if parent in screens else None,
                    name=screen.name if screen else _OTHER_PAGES,
                    bounds=bounds,
                    locked=bool(screen) and not screen.is_public,
                    template=bool(screen) and _is_template(screen),
                    connector=connector,
                )
            )
        areas.append(SiteMapArea(heading=pages[0], pages=pages[1:]))
        left += width + options.column_gap

    every_page = [page for area in areas for page in (area.heading, *area.pages)]
    legend = []
    if any(page.locked for page in every_page):
        legend.append("Lock: requires signing in")
    if any(page.template for page in every_page):
        legend.append(f"{TEMPLATE_MARK}: one page per item, such as a product")
    frame, dx, dy = place_title_and_canvas(
        site_map_title(skeleton),
        " · ".join(legend),
        boxes=[page.bounds for page in every_page],
        points=[point for page in every_page for point in page.connector],
        options=options,
    )
    return SiteMapDiagram(
        title=frame.title,
        legend=frame.legend,
        canvas=frame.canvas,
        areas=[_moved_area(area, dx, dy) for area in areas],
    )


def _moved_area(area: SiteMapArea, dx: int, dy: int) -> SiteMapArea:
    """The area with every page moved right by dx and down by dy."""
    return SiteMapArea(
        heading=_moved_page(area.heading, dx, dy),
        pages=[_moved_page(page, dx, dy) for page in area.pages],
    )


def _moved_page(page: SiteMapPage, dx: int, dy: int) -> SiteMapPage:
    """The page and the line that hangs it, moved right by dx and down by dy."""
    return page.model_copy(
        update={
            "bounds": page.bounds.translated(dx, dy),
            "connector": [point.translated(dx, dy) for point in page.connector],
        }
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

    # A page that no area reached may still open from a page on the map, such as a
    # private checkout that only a public cart opens when its actor lands on a home
    # of their own. It hangs from the page that opens it, or from the home of that
    # page's area when the menu opens it. Only what nothing opens is left over.
    _hang_from_openers(children, placed, screens, flows, sign_ins)

    others = [screen_id for screen_id in screens if screen_id not in placed]
    if others:
        children[None].append(_OTHER_PAGES)
        children[_OTHER_PAGES] = others
    return children


def _hang_from_openers(
    children: dict[str | None, list[str]],
    placed: set[str],
    screens: dict[str, UIScreenBase],
    flows: dict[str, list[str]],
    sign_ins: set[str],
) -> None:
    """Hang each page that no area reached from a page on the map that opens it.

    It runs until nothing changes, since a page hung this way may open others.
    Pages are tried in skeleton order, and so are the pages that may open them.
    """
    changed = True
    while changed:
        changed = False
        for page in screens:
            if page in placed:
                continue
            parent = _opener_of(page, children, screens, flows, sign_ins)
            if parent is not None:
                children.setdefault(parent, []).append(page)
                placed.add(page)
                changed = True


def _opener_of(
    page: str,
    children: dict[str | None, list[str]],
    screens: dict[str, UIScreenBase],
    flows: dict[str, list[str]],
    sign_ins: set[str],
) -> str | None:
    """The page on the map that a page left out hangs from, or None.

    That is the first page whose flows or tabs open it or, failing that, the home
    of the area of the first page whose menu does. Nothing hangs from a sign-in
    screen.
    """
    on_map = {item for items in children.values() for item in items}
    openers = [
        opener for opener in screens if opener in on_map and opener not in sign_ins
    ]
    for opener in openers:
        if page in flows.get(opener, []) or page in screens[opener].section_navigation:
            return opener
    for opener in openers:
        if page in screens[opener].global_navigation:
            return _home_of(opener, children)
    return None


def _home_of(page: str, children: dict[str | None, list[str]]) -> str:
    """The home at the top of the area a page hangs in."""
    while page not in children[None]:
        page = _parent_of(page, children)
    return page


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


def _text_width(screen: UIScreenBase | None, page: str, options: DiagramOptions) -> int:
    """Width a heading or an item needs for its name, its mark and its lock."""
    if screen is None:
        return measure_text(_OTHER_PAGES, options.title_font_size) + 2 * CARD_PADDING
    width = measure_text(screen.name, options.title_font_size) + 2 * CARD_PADDING
    if _is_template(screen):
        width += measure_text(" ", options.title_font_size)
        width += measure_text(TEMPLATE_MARK, options.detail_font_size)
    if not screen.is_public:
        width += LOCK_SPACE
    return width
