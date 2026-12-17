"""Deterministic placement of a wireframe skeleton into a renderable flow diagram.

This stage owns every geometric decision, text measurement included, so that the
renderer only paints coordinates that already exist in the ``FlowDiagram``. The same
skeleton and options must always produce an identical diagram: collections are sorted
by identifier before iteration and no coordinate depends on set ordering.
"""

import heapq
from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import Enum
from functools import lru_cache
from itertools import pairwise

from PIL import ImageFont

from src.features.wireframe.domain_models.flow_diagram import (
    DiagramEdge,
    DiagramGroup,
    DiagramNode,
    FlowDiagram,
    Point,
    Rect,
    RenderOptions,
    bounding_rect,
)
from src.features.wireframe.domain_models.ui_types import ScreenPurpose
from src.features.wireframe.domain_models.wireframe import (
    NavigationFlowBase,
    UIScreenBase,
)
from src.features.wireframe.structured_output import WireframeSkeletonSpec

# Horizontal padding between a screen card's border and its text.
CARD_PADDING = 12

# Room a lock takes at the right end of a heading or an item.
LOCK_SPACE = 20

_ELLIPSIS = "…"

# Barycentre passes over the columns. Crossings stop improving well before this, and a
# fixed count is what keeps the ordering reproducible.
_ORDERING_SWEEPS = 4

# Fractions along a connector's longest segment to try when its label collides.
_LABEL_POSITIONS = (0.5, 0.35, 0.65, 0.22, 0.78)

# Steps across the connector, in label heights: on it first, then to either side.
_LABEL_SHIFTS = (0, -1, 1, -2, 2)

# Room kept between a gap's outermost tracks and the cards on either side of it.
_TRACK_MARGIN = 8

# Preferred distance between two vertical runs sharing a gap between columns.
_TRACK_SPACING = 10

# Vertical room two runs need between them before they may share a track.
_TRACK_CLEARANCE = 8

# Screens whose purpose makes them the natural entry point of a cyclic graph.
_ENTRY_PURPOSES = (ScreenPurpose.home, ScreenPurpose.auth)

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


def build_flow_diagram(
    skeleton: WireframeSkeletonSpec,
    options: RenderOptions | None = None,
) -> FlowDiagram:
    """Place every screen and flow of a skeleton on a canvas."""
    options = options or RenderOptions()

    # Sorting up front is what makes the whole stage reproducible.
    screens = sorted(skeleton.screens, key=lambda screen: screen.id)
    screen_ids = [screen.id for screen in screens]
    known_ids = set(screen_ids)

    # Flows left dangling by a failed repair are reported by validation, not drawn here.
    # A flow that stays on its own screen, such as applying a filter, is an interaction
    # within that screen rather than navigation, so it is left out of the overview; the
    # skeleton keeps it, since the judgement may cite it as evidence.
    flows = [
        flow
        for flow in sorted(skeleton.flows, key=lambda flow: flow.id)
        if flow.from_screen in known_ids
        and flow.to_screen in known_ids
        and flow.from_screen != flow.to_screen
    ]

    main_flows = _journey_flow_ids(skeleton, flows)
    ranks = _assign_ranks(screens, flows, main_flows)
    orders = _assign_orders(screens, ranks, flows)
    nodes = _place_nodes(screens, ranks, orders, options)
    edges = _route_edges(
        {node.screen_id: node for node in nodes}, flows, main_flows, options
    )
    return anchor_to_origin(audit_title(skeleton), nodes, edges, options)


def audit_title(skeleton: WireframeSkeletonSpec) -> str:
    """The title of the diagram of every screen and flow."""
    return f"{skeleton.app_name} · All screens and flows"


def _journey_flow_ids(
    skeleton: WireframeSkeletonSpec, flows: Sequence[NavigationFlowBase]
) -> set[str]:
    """Return the flows that some journey walks, from one of its steps to the next.

    The journeys are the skeleton's main paths, so their flows form the spine of the
    layout and are drawn dark.
    """
    walked = {
        (step.screen_id, following.screen_id)
        for journey in skeleton.information_architecture.journeys
        for step, following in pairwise(journey.steps)
    }
    return {flow.id for flow in flows if (flow.from_screen, flow.to_screen) in walked}


def accent_color(purpose: ScreenPurpose | None) -> str:
    """Return the heading colour of a screen card, by the screen's functional role."""
    return _ACCENT_COLORS.get(purpose, _FALLBACK_ACCENT)


def diagram_font(size: int) -> ImageFont.FreeTypeFont:
    """Return the font used for both measurement and drawing."""
    # Pillow embeds this face in the wheel, so Windows and the Docker image agree.
    return _load_font(size)


def _assign_ranks(
    screens: Sequence[UIScreenBase],
    flows: Sequence[NavigationFlowBase],
    main_flows: set[str],
) -> dict[str, int]:
    """Assign each screen a column so that the journeys read left to right.

    Placing screens by their shortest distance from an entry lets a shortcut decide the
    layout: a Home -> Cart link puts the cart in the second column, and the purchase
    journey's Detail -> Cart step then has to be drawn backwards. The flows the
    journeys walk are the skeleton's main paths, so they are laid out first as a
    spine and every other screen is placed around it.
    """
    screen_ids = [screen.id for screen in screens]
    outgoing: dict[str, list[str]] = {screen_id: [] for screen_id in screen_ids}
    main_outgoing: dict[str, list[str]] = {screen_id: [] for screen_id in screen_ids}
    incoming_count: dict[str, int] = {screen_id: 0 for screen_id in screen_ids}

    for flow in flows:
        outgoing[flow.from_screen].append(flow.to_screen)
        if flow.id in main_flows:
            main_outgoing[flow.from_screen].append(flow.to_screen)
        incoming_count[flow.to_screen] += 1

    # A fully cyclic graph has no natural entry, so one is chosen by purpose then ID.
    entries = [screen_id for screen_id in screen_ids if incoming_count[screen_id] == 0]
    if not entries and screen_ids:
        entries = [_fallback_entry(screens)]

    ranks = _spine_ranks(entries, main_outgoing)
    _attach_to_nearest(ranks, outgoing)

    # Screens the traversal never reached are placed in a trailing column, not dropped.
    unreached = [screen_id for screen_id in screen_ids if screen_id not in ranks]
    if unreached:
        orphan_rank = max(ranks.values(), default=-1) + 1
        for screen_id in unreached:
            ranks[screen_id] = orphan_rank
    return ranks


def _spine_ranks(
    entries: Sequence[str], main_outgoing: Mapping[str, list[str]]
) -> dict[str, int]:
    """Rank the screens reachable from an entry through main flows alone.

    Each spine screen goes one column past the furthest main step leading to it,
    so every main flow on the spine points forward. A longest path only exists
    without cycles, so the main flows that return to a screen still being explored,
    such as Detail -> back to Catalog, are set aside first.
    """
    forward: dict[str, list[str]] = defaultdict(list)
    on_path: set[str] = set()
    visited: set[str] = set()
    finished: list[str] = []

    def explore(screen_id: str) -> None:
        visited.add(screen_id)
        on_path.add(screen_id)
        for target in sorted(main_outgoing[screen_id]):
            if target in on_path:
                continue
            forward[screen_id].append(target)
            if target not in visited:
                explore(target)
        on_path.discard(screen_id)
        finished.append(screen_id)

    for entry in entries:
        if entry not in visited:
            explore(entry)

    # Reversed completion order is a topological order of the remaining flows, so
    # every screen's rank is final before its successors are pushed past it.
    ranks: dict[str, int] = {screen_id: 0 for screen_id in entries}
    for screen_id in reversed(finished):
        for target in forward[screen_id]:
            ranks[target] = max(ranks.get(target, 0), ranks[screen_id] + 1)
    return ranks


def _attach_to_nearest(
    ranks: dict[str, int], outgoing: Mapping[str, list[str]]
) -> None:
    """Place each screen off the spine one column after its nearest placed source."""
    # Expanding from the lowest column first means a screen is claimed by the
    # leftmost screen that links to it, which is the shortest path from the spine.
    frontier = [(rank, screen_id) for screen_id, rank in ranks.items()]
    heapq.heapify(frontier)
    while frontier:
        rank, current = heapq.heappop(frontier)
        for target in sorted(outgoing[current]):
            if target not in ranks:
                ranks[target] = rank + 1
                heapq.heappush(frontier, (rank + 1, target))


def _fallback_entry(screens: Sequence[UIScreenBase]) -> str:
    """Pick the entry screen of a graph in which every screen has an inbound flow."""
    for purpose in _ENTRY_PURPOSES:
        for screen in screens:
            if screen.purpose is purpose:
                return screen.id
    return screens[0].id


def _assign_orders(
    screens: Sequence[UIScreenBase],
    ranks: dict[str, int],
    flows: Sequence[NavigationFlowBase],
) -> dict[str, int]:
    """Order screens within each column so that connectors cross as little as possible.

    Ordering by identifier alone is uncorrelated with the graph, which leaves every
    connector to cross whatever happens to sit between its endpoints. Repeated
    barycentre sweeps pull each screen towards the average position of the screens it
    connects to; sorting ties by ID keeps the result reproducible.
    """
    # Grouping by route section first gives related screens an adjacent starting
    # position, which the sweeps then refine rather than having to discover.
    columns: dict[int, list[str]] = defaultdict(list)
    for screen in sorted(
        screens, key=lambda item: (_route_section(item.route), item.id)
    ):
        columns[ranks[screen.id]].append(screen.id)

    earlier, later = _neighbours_by_direction(ranks, flows)
    positions = {
        screen_id: index
        for column in columns.values()
        for index, screen_id in enumerate(column)
    }

    for _ in range(_ORDERING_SWEEPS):
        for rank in sorted(columns):
            _reorder_column(columns[rank], earlier, positions)
        for rank in sorted(columns, reverse=True):
            _reorder_column(columns[rank], later, positions)

    return positions


def _route_section(route: str) -> str:
    """First path segment of a route, so one section's screens start out adjacent."""
    trimmed = route.strip("/")
    return trimmed.split("/")[0] if trimmed else ""


def _neighbours_by_direction(
    ranks: dict[str, int], flows: Sequence[NavigationFlowBase]
) -> tuple[dict[str, list[str]], dict[str, list[str]]]:
    """Split each screen's connections into those in lower and higher columns."""
    earlier: dict[str, list[str]] = defaultdict(list)
    later: dict[str, list[str]] = defaultdict(list)

    for flow in flows:
        source, target = flow.from_screen, flow.to_screen
        # A same-column flow gives no information about which side of the column
        # either screen belongs on.
        if ranks[source] == ranks[target]:
            continue
        lower, higher = (
            (source, target) if ranks[source] < ranks[target] else (target, source)
        )
        earlier[higher].append(lower)
        later[lower].append(higher)
    return earlier, later


def _reorder_column(
    column: list[str],
    neighbours_of: Mapping[str, list[str]],
    positions: dict[str, int],
) -> None:
    """Sort one column by the average position of its neighbours on one side."""
    if len(column) < 2:
        return

    barycentres: dict[str, float] = {}
    for index, screen_id in enumerate(column):
        neighbour_positions = [
            positions[neighbour]
            for neighbour in neighbours_of.get(screen_id, ())
            if neighbour in positions
        ]
        # A screen with no neighbour on this side has nothing to be pulled towards,
        # so it keeps the place it already holds.
        barycentres[screen_id] = (
            sum(neighbour_positions) / len(neighbour_positions)
            if neighbour_positions
            else float(index)
        )

    column.sort(key=lambda screen_id: (barycentres[screen_id], screen_id))
    for index, screen_id in enumerate(column):
        positions[screen_id] = index


def _place_nodes(
    screens: Sequence[UIScreenBase],
    ranks: dict[str, int],
    orders: dict[str, int],
    options: RenderOptions,
) -> list[DiagramNode]:
    """Turn column and row indices into placed screen cards."""
    column_sizes = Counter(ranks.values())
    column_step = options.node_width + options.column_gap
    row_step = options.node_height + options.row_gap
    tallest = max(column_sizes.values(), default=0)
    diagram_height = tallest * row_step - options.row_gap if tallest else 0
    text_width = options.node_width - 2 * CARD_PADDING

    nodes: list[DiagramNode] = []
    for screen in screens:
        rank = ranks[screen.id]
        # Centring each column against the tallest one keeps the diagram balanced.
        column_height = column_sizes[rank] * row_step - options.row_gap
        top = (diagram_height - column_height) // 2
        nodes.append(
            DiagramNode(
                screen_id=screen.id,
                bounds=Rect(
                    x=rank * column_step,
                    y=top + orders[screen.id] * row_step,
                    width=options.node_width,
                    height=options.node_height,
                ),
                rank=rank,
                order=orders[screen.id],
                title=fit_text(screen.name, text_width, options.title_font_size),
                subtitle=fit_text(screen.route, text_width, options.detail_font_size),
                accent_color=accent_color(screen.purpose),
            )
        )
    return nodes


def _route_edges(
    nodes_by_id: dict[str, DiagramNode],
    flows: Sequence[NavigationFlowBase],
    main_flows: set[str],
    options: RenderOptions,
) -> list[DiagramEdge]:
    """Compute the connector path and label box of every flow.

    Only a transition to the next column is a straight line, since it never leaves
    the gap between the two. Every other connector leaves its card sideways into a
    gap between columns, runs vertically along that gap and, when it has other
    columns to pass, crosses them in a lane above or below every card. No card ever
    sits in a gap or a lane, so no connector can be hidden behind one.
    """
    cards = [node.bounds for node in nodes_by_id.values()]
    lane_step = options.label_font_size + 12
    top_lane = min((card.y for card in cards), default=0) - options.row_gap
    bottom_lane = max((card.bottom for card in cards), default=0) + options.row_gap

    kinds = {
        flow.id: _route_kind(nodes_by_id[flow.from_screen], nodes_by_id[flow.to_screen])
        for flow in flows
    }
    lanes = _assign_lanes(nodes_by_id, flows, kinds, options)

    plans: list[_Plan] = []
    for flow in flows:
        source = nodes_by_id[flow.from_screen]
        target = nodes_by_id[flow.to_screen]
        kind = kinds[flow.id]
        lane_y = None
        if kind is _RouteKind.skip:
            lane_y = top_lane - lanes[flow.id] * lane_step
        elif kind is _RouteKind.backward:
            lane_y = bottom_lane + lanes[flow.id] * lane_step
        start, end = _ports(kind, source.bounds, target.bounds)
        plans.append(_Plan(flow, kind, source, target, start, end, lane_y))

    tracks = _assign_tracks([run for plan in plans for run in _runs(plan)], options)

    routed: list[tuple[NavigationFlowBase, list[Point], str]] = []
    for plan in plans:
        flow = plan.flow
        waypoints = _waypoints(plan, tracks)
        label = fit_text(
            flow.trigger_label or flow.trigger.value,
            options.label_max_width,
            options.label_font_size,
        )
        routed.append((flow, waypoints, label))

    # Labels are placed against everything already on the canvas, so a later one
    # steps aside instead of landing on a card or on an earlier label.
    occupied = [node.bounds for node in nodes_by_id.values()]
    edges: list[DiagramEdge] = []
    for flow, waypoints, label in routed:
        label_bounds = _place_label(waypoints, label, options.label_font_size, occupied)
        if label_bounds is not None:
            occupied.append(label_bounds)
        edges.append(
            DiagramEdge(
                flow_id=flow.id,
                from_node=flow.from_screen,
                to_node=flow.to_screen,
                waypoints=waypoints,
                label=label,
                label_bounds=label_bounds,
                main_path=flow.id in main_flows,
            )
        )
    return edges


class _RouteKind(Enum):
    """How a connector gets from its source card to its target card."""

    # To the next column: a straight line that never leaves the gap between them.
    adjacent = "adjacent"
    # Forward past at least one column: through a lane above every card.
    skip = "skip"
    # To the previous column: a hook within the gap between the two.
    step_back = "step_back"
    # Back past at least one column: through a lane below every card.
    backward = "backward"
    # Within one column: around the right side of both cards.
    stacked = "stacked"


@dataclass(frozen=True)
class _Plan:
    """What is known about a connector before its gap tracks are assigned."""

    flow: NavigationFlowBase
    kind: _RouteKind
    source: DiagramNode
    target: DiagramNode
    start: Point
    end: Point
    # Height of the lane a skip or backward connector crosses the columns in.
    lane_y: int | None


@dataclass(frozen=True)
class _Run:
    """The vertical stretch of one connector inside a gap between columns."""

    flow_id: str
    role: str
    gutter: int
    # A run attached to the column on the gap's left keeps to the gap's left half,
    # so the stubs leaving each column do not cross the other column's runs.
    left_side: bool
    low: int
    high: int
    # Runs converging on the same port read as one bus into it and may share a track.
    share_key: str | None = None

    @property
    def key(self) -> tuple[str, str]:
        return (self.flow_id, self.role)


def _route_kind(source: DiagramNode, target: DiagramNode) -> _RouteKind:
    """Classify a connector by how many columns it has to travel."""
    step = target.rank - source.rank
    if step == 1:
        return _RouteKind.adjacent
    if step > 1:
        return _RouteKind.skip
    if step == -1:
        return _RouteKind.step_back
    if step < -1:
        return _RouteKind.backward
    return _RouteKind.stacked


def _ports(kind: _RouteKind, origin: Rect, destination: Rect) -> tuple[Point, Point]:
    """Return where a connector leaves its source card and enters its target card.

    Each direction has its own height on the card's side, so a connector heading up
    to the top lane, one heading down to the bottom lane, and a straight transition
    never start or end on the same point.
    """
    if kind is _RouteKind.skip:
        return (
            Point(x=origin.right, y=origin.y + origin.height // 4),
            Point(x=destination.x, y=destination.y + destination.height // 4),
        )
    if kind in (_RouteKind.step_back, _RouteKind.backward):
        return (
            Point(x=origin.x, y=origin.bottom - origin.height // 4),
            Point(x=destination.right, y=destination.bottom - destination.height // 4),
        )
    if kind is _RouteKind.stacked:
        return (
            Point(x=origin.right, y=origin.center.y),
            Point(x=destination.right, y=destination.center.y),
        )
    return (
        Point(x=origin.right, y=origin.center.y),
        Point(x=destination.x, y=destination.center.y),
    )


def _gutter_centre(gutter: int, options: RenderOptions) -> int:
    """X coordinate of the middle of the gap to the right of the given column."""
    column_step = options.node_width + options.column_gap
    return gutter * column_step + options.node_width + options.column_gap // 2


def _assign_lanes(
    nodes_by_id: Mapping[str, DiagramNode],
    flows: Sequence[NavigationFlowBase],
    kinds: Mapping[str, _RouteKind],
    options: RenderOptions,
) -> dict[str, int]:
    """Give every skip connector a lane above the cards and every backward one below."""
    skips: list[tuple[int, int, str | None, str]] = []
    backwards: list[tuple[int, int, str | None, str]] = []
    for flow in flows:
        source = nodes_by_id[flow.from_screen]
        target = nodes_by_id[flow.to_screen]
        if kinds[flow.id] is _RouteKind.skip:
            skips.append(
                (
                    _gutter_centre(source.rank, options),
                    _gutter_centre(target.rank - 1, options),
                    None,
                    flow.id,
                )
            )
        elif kinds[flow.id] is _RouteKind.backward:
            # Backward connectors converging on the same screen read as one bus into
            # it, so only a collision with a different destination forces a new lane.
            # Skips get no such bus: a shared line leaving one screen hides which
            # branch each label belongs to.
            backwards.append(
                (
                    _gutter_centre(target.rank, options),
                    _gutter_centre(source.rank - 1, options),
                    flow.to_screen,
                    flow.id,
                )
            )
    return {**_pack_lanes(skips), **_pack_lanes(backwards)}


def _pack_lanes(spans: list[tuple[int, int, str | None, str]]) -> dict[str, int]:
    """Pack horizontal spans into lanes, sharing one where the spans do not meet.

    Routing every connector along a single line bundles them into one thick stripe
    whose labels sit on top of each other.
    """
    # A connector's vertical runs cross every lane nearer the cards whose span covers
    # them, and a wide span covers more. Packing the narrow ones nearest the cards
    # therefore leaves fewer lanes for the long connectors to cut through.
    ordered = sorted(spans, key=lambda item: (item[1] - item[0], item[3]))

    lane_spans: list[list[tuple[int, int, str | None]]] = []
    assigned: dict[str, int] = {}
    for left, right, share_key, flow_id in ordered:
        for index, taken in enumerate(lane_spans):
            if all(
                right < start
                or end < left
                or (share_key is not None and share_key == other)
                for start, end, other in taken
            ):
                taken.append((left, right, share_key))
                assigned[flow_id] = index
                break
        else:
            lane_spans.append([(left, right, share_key)])
            assigned[flow_id] = len(lane_spans) - 1
    return assigned


def _runs(plan: _Plan) -> list[_Run]:
    """List the vertical stretches a connector needs inside gaps between columns."""
    start, end, lane_y = plan.start, plan.end, plan.lane_y
    source, target = plan.source, plan.target
    flow_id = plan.flow.id

    if plan.kind in (_RouteKind.skip, _RouteKind.backward):
        assert lane_y is not None
        forward = plan.kind is _RouteKind.skip
        return [
            _Run(
                flow_id=flow_id,
                role="exit",
                gutter=source.rank if forward else source.rank - 1,
                left_side=forward,
                low=min(start.y, lane_y),
                high=max(start.y, lane_y),
            ),
            _Run(
                flow_id=flow_id,
                role="entry",
                gutter=target.rank - 1 if forward else target.rank,
                left_side=not forward,
                low=min(end.y, lane_y),
                high=max(end.y, lane_y),
                share_key=None if forward else target.screen_id,
            ),
        ]
    if plan.kind is _RouteKind.step_back:
        # It arrives at the same port as backward connectors into that screen, so it
        # joins their bus rather than running alongside it.
        return [
            _Run(
                flow_id=flow_id,
                role="only",
                gutter=target.rank,
                left_side=True,
                low=min(start.y, end.y),
                high=max(start.y, end.y),
                share_key=target.screen_id,
            )
        ]
    if plan.kind is _RouteKind.stacked:
        return [
            _Run(
                flow_id=flow_id,
                role="only",
                gutter=source.rank,
                left_side=True,
                low=min(start.y, end.y),
                high=max(start.y, end.y),
            )
        ]
    return []


def _assign_tracks(
    runs: Sequence[_Run], options: RenderOptions
) -> dict[tuple[str, str], int]:
    """Give every vertical run its own x coordinate inside its gap between columns."""
    groups: dict[tuple[int, bool], list[_Run]] = defaultdict(list)
    for run in runs:
        groups[(run.gutter, run.left_side)].append(run)

    positions: dict[tuple[str, str], int] = {}
    for (gutter, left_side), group in sorted(groups.items()):
        tracks: list[list[_Run]] = []
        index_of: dict[tuple[str, str], int] = {}
        # Longer runs are laid first, on the tracks furthest from their cards, so
        # the stubs of shorter runs reach their own track without crossing them.
        for run in sorted(group, key=lambda item: (item.low - item.high, item.key)):
            for index, members in enumerate(tracks):
                if all(
                    run.high + _TRACK_CLEARANCE < other.low
                    or other.high + _TRACK_CLEARANCE < run.low
                    or (run.share_key is not None and run.share_key == other.share_key)
                    for other in members
                ):
                    members.append(run)
                    index_of[run.key] = index
                    break
            else:
                tracks.append([run])
                index_of[run.key] = len(tracks) - 1

        xs = _track_xs(gutter, left_side, len(tracks), options)
        for key, index in index_of.items():
            positions[key] = xs[index]
    return positions


def _track_xs(
    gutter: int, left_side: bool, count: int, options: RenderOptions
) -> list[int]:
    """Spread one side's tracks from the middle of the gap towards its cards."""
    centre = _gutter_centre(gutter, options)
    half = max(options.column_gap // 2 - _TRACK_MARGIN, 0)
    # A crowded gap packs its tracks closer rather than spilling onto the cards.
    spacing = max(min(_TRACK_SPACING, (2 * half) // max(2 * count - 1, 1)), 1)
    direction = -1 if left_side else 1
    return [
        centre + direction * ((2 * index + 1) * spacing // 2) for index in range(count)
    ]


def _waypoints(plan: _Plan, tracks: Mapping[tuple[str, str], int]) -> list[Point]:
    """Return the ordered points a connector passes through."""
    start, end = plan.start, plan.end

    if plan.kind in (_RouteKind.skip, _RouteKind.backward):
        assert plan.lane_y is not None
        exit_x = tracks[(plan.flow.id, "exit")]
        entry_x = tracks[(plan.flow.id, "entry")]
        return [
            start,
            Point(x=exit_x, y=start.y),
            Point(x=exit_x, y=plan.lane_y),
            Point(x=entry_x, y=plan.lane_y),
            Point(x=entry_x, y=end.y),
            end,
        ]
    if plan.kind in (_RouteKind.step_back, _RouteKind.stacked):
        track_x = tracks[(plan.flow.id, "only")]
        return [start, Point(x=track_x, y=start.y), Point(x=track_x, y=end.y), end]
    return [start, end]


def _place_label(
    waypoints: Sequence[Point],
    label: str,
    font_size: int,
    occupied: Sequence[Rect],
) -> Rect | None:
    """Put the label on its connector's longest segment, sliding it clear of others."""
    if not label:
        return None

    width = measure_text(label, font_size)
    height = font_size + 4
    segments = list(zip(waypoints, waypoints[1:]))
    # A lane is where a routed connector is easiest to follow, and a horizontal run
    # holds a label without it spilling across the gap onto the cards beside it.
    roomy = [
        (start, end)
        for start, end in segments
        if start.y == end.y and abs(end.x - start.x) >= width
    ]
    start, end = max(
        roomy or segments,
        key=lambda segment: (
            abs(segment[1].x - segment[0].x) + abs(segment[1].y - segment[0].y)
        ),
    )
    # Step away from the connector across its own direction, so a label on a
    # horizontal run moves up or down and one on a vertical run moves sideways.
    horizontal = abs(end.x - start.x) >= abs(end.y - start.y)
    step = height + 2

    candidates = [
        Rect(
            x=round(start.x + (end.x - start.x) * fraction)
            - width // 2
            + (0 if horizontal else shift * (width // 2 + step)),
            y=round(start.y + (end.y - start.y) * fraction)
            - height // 2
            + (shift * step if horizontal else 0),
            width=width,
            height=height,
        )
        for fraction in _LABEL_POSITIONS
        for shift in _LABEL_SHIFTS
    ]
    for candidate in candidates:
        if not any(candidate.intersects(taken) for taken in occupied):
            return candidate

    # Every position is contested. Cards are painted over labels, so the one that
    # overlaps least stays the most readable; ties keep the earlier, nearer position.
    return min(
        candidates,
        key=lambda candidate: sum(
            _overlap_area(candidate, taken) for taken in occupied
        ),
    )


def _overlap_area(first: Rect, second: Rect) -> int:
    """Area shared by two rectangles, or zero when they do not overlap."""
    width = min(first.right, second.right) - max(first.x, second.x)
    height = min(first.bottom, second.bottom) - max(first.y, second.y)
    return max(width, 0) * max(height, 0)


def anchor_to_origin(
    app_name: str,
    nodes: Sequence[DiagramNode],
    edges: Sequence[DiagramEdge],
    options: RenderOptions,
    groups: Sequence[DiagramGroup] = (),
    legend: str = "",
) -> FlowDiagram:
    """Add the title and legend, size the canvas, and shift everything into place.

    The title is never shortened: the canvas grows to hold it.
    """
    # The canvas must cover panels, cards, connector bends, and labels alike.
    extents = [group.bounds for group in groups] + [node.bounds for node in nodes]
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
        groups=[
            group.model_copy(update={"bounds": group.bounds.translated(dx, dy)})
            for group in groups
        ],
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
