"""Deterministic placement of one user journey as a task flow diagram.

The steps are laid out in a row, in order, one card per step, so a screen the
journey visits twice appears twice. Each connector says how the actor gets from
one step to the next: the flow it follows, the persistent navigation, the detour
to sign in, or where signing in takes it. Optional steps have a dashed border,
and a dashed arc over each run of them shows the way past it. Cards and gaps grow
to their longest text, up to a limit, so that names, routes and labels are
rarely shortened.
"""

from src.features.wireframe.domain_models.flow_diagram import (
    DiagramEdge,
    DiagramEdgeKind,
    DiagramNode,
    FlowDiagram,
    Point,
    Rect,
    RenderOptions,
)
from src.features.wireframe.domain_models.ui_types import ScreenPurpose
from src.features.wireframe.domain_models.wireframe import UserJourney
from src.features.wireframe.services.diagram_rendering import (
    CARD_PADDING,
    anchor_to_origin,
    fit_text,
    measure_text,
)
from src.features.wireframe.domain_models.derived_navigation import StepLink
from src.features.wireframe.services.navigation import NavigationModel
from src.features.wireframe.structured_output import WireframeSkeletonSpec

JOURNEY_OPTIONS = RenderOptions(column_gap=120)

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

# Widest a card and a gap between cards may grow to fit their text.
_MAX_CARD_WIDTH = 360
_MAX_GAP = 320

# Room on either side of a connector's label within its gap.
_LABEL_MARGIN = 16

# Height of the arcs drawn over optional steps, above the cards.
_ARC_HEIGHT = 44

# Connectors that are not a flow are named after what gives the link.
_LINK_LABELS = {
    StepLink.global_navigation: "Menu",
    StepLink.section_navigation: "Tab",
    StepLink.sign_in_detour: "Sign in required",
    StepLink.signed_in: "Signed in",
}
_LINK_KINDS = {
    StepLink.flow: DiagramEdgeKind.flow,
    StepLink.global_navigation: DiagramEdgeKind.navigation,
    StepLink.section_navigation: DiagramEdgeKind.navigation,
    StepLink.sign_in_detour: DiagramEdgeKind.sign_in,
    StepLink.signed_in: DiagramEdgeKind.sign_in,
}


def build_journey_diagram(
    skeleton: WireframeSkeletonSpec,
    journey: UserJourney,
    options: RenderOptions | None = None,
) -> FlowDiagram:
    """Place the steps of one journey in a row, with how each leads to the next."""
    options = options or JOURNEY_OPTIONS
    navigation = NavigationModel(skeleton)
    screens = {screen.id: screen for screen in skeleton.screens}
    steps = [step.screen_id for step in journey.steps]

    # How each step leads to the next, and how the journey goes on past each run
    # of optional steps, before any geometry, since the labels size the gaps.
    links = [
        (index, navigation.step_link(steps, index)) for index in range(1, len(steps))
    ]
    arcs = [
        (first, last, navigation.step_link(steps[:first] + steps[last + 1 :], first))
        for first, last in _optional_runs(journey)
    ]
    labels = {
        index: _label(skeleton, steps[index - 1], steps[index], link)
        for index, link in links
        if link is not StepLink.same_screen
    }

    names = [screens[s].name if s in screens else s for s in steps]
    routes = [screens[s].route if s in screens else "" for s in steps]
    card_width = (
        _grown(
            [measure_text(name, options.title_font_size) for name in names]
            + [measure_text(route, options.detail_font_size) for route in routes],
            options.node_width - 2 * CARD_PADDING,
            _MAX_CARD_WIDTH - 2 * CARD_PADDING,
        )
        + 2 * CARD_PADDING
    )
    gap = (
        _grown(
            [
                measure_text(label, options.label_font_size)
                for label, _ in labels.values()
            ],
            options.column_gap - 2 * _LABEL_MARGIN,
            _MAX_GAP - 2 * _LABEL_MARGIN,
        )
        + 2 * _LABEL_MARGIN
    )
    card_text = card_width - 2 * CARD_PADDING

    nodes = []
    for index, step in enumerate(journey.steps):
        screen = screens.get(step.screen_id)
        nodes.append(
            DiagramNode(
                screen_id=step.screen_id,
                bounds=Rect(
                    x=index * (card_width + gap),
                    y=0,
                    width=card_width,
                    height=options.node_height,
                ),
                title=fit_text(names[index], card_text, options.title_font_size),
                subtitle=fit_text(routes[index], card_text, options.detail_font_size),
                accent_color=_accent_color(screen.purpose if screen else None),
                optional=step.optional,
            )
        )

    edges = []
    for index, link in links:
        if link is StepLink.same_screen:
            continue
        origin, target = nodes[index - 1].bounds, nodes[index].bounds
        middle = origin.center.y
        label, flow_id = labels[index]
        edges.append(
            _connector(
                steps[index - 1],
                steps[index],
                _kind(link),
                label,
                flow_id,
                [Point(x=origin.right, y=middle), Point(x=target.x, y=middle)],
                options,
            )
        )

    # A dashed arc over each run of optional steps, from the step before it to the
    # one after it, labelled with how the journey goes on without them.
    for first, last, link in arcs:
        origin, target = nodes[first - 1].bounds, nodes[last + 1].bounds
        top = origin.y - _ARC_HEIGHT
        label, flow_id = _label(skeleton, steps[first - 1], steps[last + 1], link)
        edges.append(
            _connector(
                steps[first - 1],
                steps[last + 1],
                DiagramEdgeKind.bypass if link is not None else DiagramEdgeKind.broken,
                label,
                flow_id,
                [
                    Point(x=origin.center.x, y=origin.y),
                    Point(x=origin.center.x, y=top),
                    Point(x=target.center.x, y=top),
                    Point(x=target.center.x, y=target.y),
                ],
                options,
            )
        )

    legend = []
    if arcs:
        legend.append("Dashed: optional steps and the way past them")
    if any(edge.kind is DiagramEdgeKind.broken for edge in edges):
        legend.append("Red: no link between the steps")
    return anchor_to_origin(
        journey_title(skeleton, journey),
        nodes,
        edges,
        options,
        legend=" · ".join(legend),
    )


def _label(
    skeleton: WireframeSkeletonSpec, source: str, target: str, link: StepLink | None
) -> tuple[str, str | None]:
    """The text of a connector, and the flow it follows when it follows one."""
    if link is StepLink.flow:
        flow = next(
            flow
            for flow in sorted(skeleton.flows, key=lambda flow: flow.id)
            if flow.from_screen == source and flow.to_screen == target
        )
        return flow.trigger_label or flow.trigger.value, flow.id
    if link is None:
        return "No link", None
    return _LINK_LABELS.get(link, ""), None


def _kind(link: StepLink | None) -> DiagramEdgeKind:
    return DiagramEdgeKind.broken if link is None else _LINK_KINDS[link]


def _connector(
    source: str,
    target: str,
    kind: DiagramEdgeKind,
    label: str,
    flow_id: str | None,
    waypoints: list[Point],
    options: RenderOptions,
) -> DiagramEdge:
    """A labelled connector, its label on its horizontal run.

    The label sits above a straight connector, so that it reads clear of the
    arrow, and on the top of an arc.
    """
    start, end = (waypoints[0], waypoints[1]) if len(waypoints) == 2 else waypoints[1:3]
    label = fit_text(label, abs(end.x - start.x) - 8, options.label_font_size)
    width = measure_text(label, options.label_font_size)
    height = options.label_font_size + 4
    above = height // 2 + 6 if len(waypoints) == 2 else 0
    return DiagramEdge(
        flow_id=flow_id,
        kind=kind,
        from_node=source,
        to_node=target,
        waypoints=waypoints,
        label=label,
        label_bounds=Rect(
            x=(start.x + end.x) // 2 - width // 2,
            y=start.y - above - height // 2,
            width=width,
            height=height,
        )
        if label
        else None,
    )


def _grown(widths: list[int], minimum: int, maximum: int) -> int:
    """The widest of some texts, kept between a minimum and a maximum."""
    return min(max([minimum, *widths]), maximum)


def _optional_runs(journey: UserJourney) -> list[tuple[int, int]]:
    """First and last index of each run of consecutive optional steps.

    The first and last steps never start or end a run: a journey always takes them.
    """
    runs: list[tuple[int, int]] = []
    start = None
    last = len(journey.steps) - 1
    for index in range(1, last):
        if journey.steps[index].optional:
            start = index if start is None else start
            if index + 1 == last or not journey.steps[index + 1].optional:
                runs.append((start, index))
                start = None
    return runs


def journey_title(skeleton: WireframeSkeletonSpec, journey: UserJourney) -> str:
    """The journey's name, its actor and the user stories it completes."""
    actors = {
        actor.id: actor.name for actor in skeleton.information_architecture.actors
    }
    parts = [journey.name, actors.get(journey.actor_id, journey.actor_id)]
    if journey.user_story_ids:
        noun = "story" if len(journey.user_story_ids) == 1 else "stories"
        parts.append(f"{noun} " + ", ".join(journey.user_story_ids))
    return " · ".join(parts)


def _accent_color(purpose: ScreenPurpose | None) -> str:
    """Return the heading colour of a screen card, by the screen's functional role."""
    return _ACCENT_COLORS.get(purpose, _FALLBACK_ACCENT)
