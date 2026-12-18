"""Deterministic placement of one user journey as a task flow diagram.

The steps are laid out in a row, in order, one card per step, so a screen the
journey visits twice appears twice. Each connector says how the actor gets from
one step to the next: the flow it follows, the persistent navigation, the detour
to sign in, or where signing in takes it. Optional steps have a dashed border,
and a dashed arc over each run of them shows the way past it. Cards and gaps grow
to their longest text, up to a limit, so that names, routes and labels are
rarely shortened.
"""

from src.features.wireframe.domain_models.derived_navigation import StepLink
from src.features.wireframe.domain_models.diagram import (
    DiagramOptions,
    DiagramPoint,
    DiagramRect,
    DiagramText,
    JourneyCard,
    JourneyDiagram,
    JourneyLink,
    JourneyLinkKind,
)
from src.features.wireframe.domain_models.ui_types import ScreenPurpose
from src.features.wireframe.domain_models.wireframe import UserJourney
from src.features.wireframe.services.diagram_rendering import (
    CARD_PADDING,
    fit_text,
    measure_text,
    place_title_and_canvas,
)
from src.features.wireframe.services.navigation import NavigationModel
from src.features.wireframe.structured_output import WireframeSkeletonSpec

JOURNEY_OPTIONS = DiagramOptions(column_gap=120)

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
    StepLink.flow: JourneyLinkKind.flow,
    StepLink.global_navigation: JourneyLinkKind.navigation,
    StepLink.section_navigation: JourneyLinkKind.navigation,
    StepLink.sign_in_detour: JourneyLinkKind.sign_in,
    StepLink.signed_in: JourneyLinkKind.sign_in,
}


def build_journey_diagram(
    skeleton: WireframeSkeletonSpec,
    journey: UserJourney,
    options: DiagramOptions | None = None,
) -> JourneyDiagram:
    """Place the steps of one journey in a row, with how each leads to the next."""
    options = options or JOURNEY_OPTIONS
    navigation = NavigationModel(skeleton)
    screens = {screen.id: screen for screen in skeleton.screens}
    steps = [step.screen_id for step in journey.steps]

    # How each step leads to the next, and how the journey goes on past each run
    # of optional steps, before any geometry, since the labels size the gaps.
    moves = [
        (index, navigation.step_link(steps, index)) for index in range(1, len(steps))
    ]
    arcs = [
        (first, last, navigation.step_link(steps[:first] + steps[last + 1 :], first))
        for first, last in _optional_runs(journey)
    ]
    labels = {
        index: _label(skeleton, steps[index - 1], steps[index], link)
        for index, link in moves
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

    cards = []
    for index, step in enumerate(journey.steps):
        screen = screens.get(step.screen_id)
        cards.append(
            JourneyCard(
                screen_id=step.screen_id,
                name=fit_text(names[index], card_text, options.title_font_size),
                route=fit_text(routes[index], card_text, options.detail_font_size),
                color=_accent_color(screen.purpose if screen else None),
                optional=step.optional,
                bounds=DiagramRect(
                    x=index * (card_width + gap),
                    y=0,
                    width=card_width,
                    height=options.node_height,
                ),
            )
        )

    links = []
    for index, move in moves:
        if move is StepLink.same_screen:
            continue
        origin, target = cards[index - 1].bounds, cards[index].bounds
        middle = origin.center.y
        label, flow_id = labels[index]
        links.append(
            _link(
                index - 1,
                index,
                _kind(move),
                label,
                flow_id,
                [
                    DiagramPoint(x=origin.right, y=middle),
                    DiagramPoint(x=target.x, y=middle),
                ],
                options,
            )
        )

    # A dashed arc over each run of optional steps, from the step before it to the
    # one after it, labelled with how the journey goes on without them.
    for first, last, move in arcs:
        origin, target = cards[first - 1].bounds, cards[last + 1].bounds
        top = origin.y - _ARC_HEIGHT
        label, flow_id = _label(skeleton, steps[first - 1], steps[last + 1], move)
        links.append(
            _link(
                first - 1,
                last + 1,
                JourneyLinkKind.bypass if move is not None else JourneyLinkKind.broken,
                label,
                flow_id,
                [
                    DiagramPoint(x=origin.center.x, y=origin.y),
                    DiagramPoint(x=origin.center.x, y=top),
                    DiagramPoint(x=target.center.x, y=top),
                    DiagramPoint(x=target.center.x, y=target.y),
                ],
                options,
            )
        )

    legend = []
    if arcs:
        legend.append("Dashed: optional steps and the way past them")
    if any(link.kind is JourneyLinkKind.broken for link in links):
        legend.append("Red: no link between the steps")
    frame, dx, dy = place_title_and_canvas(
        journey_title(skeleton, journey),
        " · ".join(legend),
        boxes=[card.bounds for card in cards]
        + [link.label.bounds for link in links if link.label is not None],
        points=[point for link in links for point in link.points],
        options=options,
    )
    return JourneyDiagram(
        title=frame.title,
        legend=frame.legend,
        canvas=frame.canvas,
        cards=[_moved_card(card, dx, dy) for card in cards],
        links=[_moved_link(link, dx, dy) for link in links],
    )


def _moved_card(card: JourneyCard, dx: int, dy: int) -> JourneyCard:
    """The card moved right by dx and down by dy."""
    return card.model_copy(update={"bounds": card.bounds.translated(dx, dy)})


def _moved_link(link: JourneyLink, dx: int, dy: int) -> JourneyLink:
    """The link, the points it passes through and its label, moved right by dx and
    down by dy."""
    label = link.label
    if label is not None:
        label = label.model_copy(update={"bounds": label.bounds.translated(dx, dy)})
    return link.model_copy(
        update={
            "points": [point.translated(dx, dy) for point in link.points],
            "label": label,
        }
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


def _kind(link: StepLink | None) -> JourneyLinkKind:
    return JourneyLinkKind.broken if link is None else _LINK_KINDS[link]


def _link(
    from_step: int,
    to_step: int,
    kind: JourneyLinkKind,
    label: str,
    flow_id: str | None,
    points: list[DiagramPoint],
    options: DiagramOptions,
) -> JourneyLink:
    """A labelled link, its label on its horizontal run.

    The label sits above a straight link, so that it reads clear of the arrow, and
    on the top of an arc.
    """
    start, end = (points[0], points[1]) if len(points) == 2 else points[1:3]
    label = fit_text(label, abs(end.x - start.x) - 8, options.label_font_size)
    width = measure_text(label, options.label_font_size)
    height = options.label_font_size + 4
    above = height // 2 + 6 if len(points) == 2 else 0
    return JourneyLink(
        kind=kind,
        from_step=from_step,
        to_step=to_step,
        points=points,
        label=DiagramText(
            text=label,
            bounds=DiagramRect(
                x=(start.x + end.x) // 2 - width // 2,
                y=start.y - above - height // 2,
                width=width,
                height=height,
            ),
        )
        if label
        else None,
        flow_id=flow_id,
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
