"""Navigation that follows from a skeleton without the LLM: links, access, sign-in
detours, and the flows that persistent navigation makes redundant."""

from collections.abc import Iterable, Sequence

from loguru import logger

from src.features.wireframe.domain_models.derived_navigation import (
    ActorReach,
    DerivedNavigation,
    JourneyLinks,
    JourneyStepLink,
    ScreenNavigation,
    StepLink,
)
from src.features.wireframe.domain_models.wireframe import (
    Actor,
    FlowTrigger,
    NavigationFlowBase,
    UIScreenBase,
    UserJourney,
)
from src.features.wireframe.structured_output import WireframeSkeletonSpec


def drop_redundant_flows(skeleton: WireframeSkeletonSpec) -> WireframeSkeletonSpec:
    """Return the skeleton without the flows that repeat its persistent navigation.

    A plain navigation flow to a screen that the origin's global or section
    navigation already links to adds no link, and would be drawn twice.
    Selecting, acting or submitting can land on a screen that is also in the
    menu and still be a different interaction, so those flows are kept.
    """
    screens = {screen.id: screen for screen in skeleton.screens}
    kept = [
        flow for flow in skeleton.flows if not _repeats_persistent_link(flow, screens)
    ]
    if len(kept) == len(skeleton.flows):
        return skeleton
    logger.info(
        "Dropped {} flows that repeat persistent navigation",
        len(skeleton.flows) - len(kept),
    )
    return skeleton.model_copy(update={"flows": kept})


def _repeats_persistent_link(
    flow: NavigationFlowBase, screens: dict[str, UIScreenBase]
) -> bool:
    """Return whether a flow is plain navigation along a persistent link."""
    origin = screens.get(flow.from_screen)
    return (
        origin is not None
        and flow.trigger == FlowTrigger.navigation
        and flow.to_screen in {*origin.global_navigation, *origin.section_navigation}
    )


class NavigationModel:
    """Where each screen leads and who can open it, as a skeleton states it.

    References to screens or actors the skeleton does not define are left out;
    validation is what reports them.
    """

    def __init__(self, skeleton: WireframeSkeletonSpec) -> None:
        self.screens: dict[str, UIScreenBase] = {
            screen.id: screen for screen in skeleton.screens
        }
        architecture = skeleton.information_architecture
        self.actors: dict[str, Actor] = {
            actor.id: actor for actor in architecture.actors
        }
        self.entry_screen_id = architecture.entry_screen_id

        # A screen links to the destinations of its flows and of its persistent
        # navigation. A link back to the same screen goes nowhere.
        self._links: dict[str, set[str]] = {
            screen.id: {*screen.global_navigation, *screen.section_navigation}
            for screen in skeleton.screens
        }
        for flow in skeleton.flows:
            if flow.from_screen in self._links:
                self._links[flow.from_screen].add(flow.to_screen)
        for screen_id, targets in self._links.items():
            targets.intersection_update(self.screens)
            targets.discard(screen_id)
        # The same links, by what gives them, to tell how a journey moves on.
        self._flow_targets: dict[str, set[str]] = {}
        for flow in skeleton.flows:
            self._flow_targets.setdefault(flow.from_screen, set()).add(flow.to_screen)
        self._global_targets = {
            screen.id: set(screen.global_navigation) for screen in skeleton.screens
        }
        self._section_targets = {
            screen.id: set(screen.section_navigation) for screen in skeleton.screens
        }

        self.sign_in_screen_ids = {
            actor.sign_in_screen_id
            for actor in self.actors.values()
            if actor.sign_in_screen_id in self.screens
        }

    def links(self, screen_id: str) -> set[str]:
        """Return the screens one flow or one persistent link away."""
        return self._links.get(screen_id, set())

    def can_open(self, actor_id: str, screen_id: str) -> bool:
        """Return whether the actor may open the screen.

        A public screen opens for every actor; any other one, only for the
        actors it allows.
        """
        screen = self.screens.get(screen_id)
        if screen is None:
            return False
        return screen.is_public or actor_id in screen.allowed_actor_ids

    def sign_in_screens_for(self, screen_id: str) -> set[str]:
        """Return the sign-in screens of the actors a screen allows.

        Whoever requests the screen without being signed in as one of those
        actors goes through one of these screens first. A public screen needs
        no sign-in, so it has none.
        """
        screen = self.screens.get(screen_id)
        if screen is None or screen.is_public:
            return set()
        return {
            actor.sign_in_screen_id
            for actor_id in screen.allowed_actor_ids
            if (actor := self.actors.get(actor_id)) is not None
            and actor.sign_in_screen_id in self.screens
        }

    def step_link(self, steps: Sequence[str], index: int) -> StepLink | None:
        """Return how a journey goes from the step before ``index`` to it.

        None means it cannot: nothing leads from the one step to the other.
        """
        previous, step = steps[index - 1], steps[index]
        if step == previous:
            return StepLink.same_screen
        if step in self.links(previous):
            if step in self._flow_targets.get(previous, ()):
                return StepLink.flow
            if step in self._global_targets.get(previous, ()):
                return StepLink.global_navigation
            return StepLink.section_navigation

        # A detour: the previous step links to a screen that requires signing in
        # on this step.
        if any(
            step in self.sign_in_screens_for(target) for target in self.links(previous)
        ):
            return StepLink.sign_in_detour

        # After signing in, the journey continues to the screen requested before
        # the detour, or to where signing in takes the actor: a fixed screen, or
        # back to the screen it came from, or to the application's entry screen
        # when it came from none.
        if previous in self.sign_in_screen_ids:
            before = steps[index - 2] if index >= 2 else None
            if before is not None and step in self.links(before):
                return StepLink.signed_in
            # A journey that starts on the sign-in screen may have requested the
            # next step directly, for instance by its URL.
            if before is None and previous in self.sign_in_screens_for(step):
                return StepLink.signed_in
            for actor in self.actors.values():
                if actor.sign_in_screen_id != previous:
                    continue
                if actor.after_sign_in_screen_id is not None:
                    if step == actor.after_sign_in_screen_id:
                        return StepLink.signed_in
                elif step == (before if before is not None else self.entry_screen_id):
                    return StepLink.signed_in
        return None

    def reachable_without_session(self) -> set[str]:
        """Return the screens someone who has not signed in reaches from the entry.

        Only public screens open; a link to any other screen leads to the
        sign-in screens of the actors that screen allows, which are reached too.
        """
        reached: set[str] = set()
        pending = [self.entry_screen_id] if self.entry_screen_id is not None else []
        while pending:
            screen_id = pending.pop()
            screen = self.screens.get(screen_id)
            if screen_id in reached or screen is None or not screen.is_public:
                continue
            reached.add(screen_id)
            for target in self.links(screen_id):
                pending.append(target)
                pending.extend(self.sign_in_screens_for(target))
        return reached

    def reachable_by(self, actor_id: str) -> set[str]:
        """Return the screens an actor reaches.

        The actor starts from the application's entry screen, from its sign-in
        screen, and from where signing in takes it. It only enters the screens
        it can open: a link to any other screen leads to the sign-in screens of
        the actors that screen allows.
        """
        actor = self.actors.get(actor_id)
        if actor is None:
            return set()

        reached: set[str] = set()
        pending = [
            screen_id
            for screen_id in (
                self.entry_screen_id,
                actor.sign_in_screen_id,
                actor.after_sign_in_screen_id,
            )
            if screen_id is not None
        ]
        while pending:
            screen_id = pending.pop()
            if screen_id in reached or not self.can_open(actor_id, screen_id):
                continue
            reached.add(screen_id)
            for target in self.links(screen_id):
                if self.can_open(actor_id, target):
                    pending.append(target)
                else:
                    pending.extend(self.sign_in_screens_for(target))
        return reached

    def reachable(self) -> set[str]:
        """Return the screens at least one actor reaches."""
        return {
            screen_id
            for actor_id in self.actors
            for screen_id in self.reachable_by(actor_id)
        }


def derive_navigation(skeleton: WireframeSkeletonSpec) -> DerivedNavigation:
    """Work out where each screen leads, what each actor reaches and how each
    journey moves from step to step. Screens are listed in skeleton order."""
    navigation = NavigationModel(skeleton)
    order = {screen.id: index for index, screen in enumerate(skeleton.screens)}

    def in_order(screen_ids: Iterable[str]) -> list[str]:
        return sorted(
            screen_ids,
            key=lambda screen_id: (order.get(screen_id, len(order)), screen_id),
        )

    architecture = skeleton.information_architecture
    return DerivedNavigation(
        reachable_without_sign_in=in_order(navigation.reachable_without_session()),
        screens=[
            ScreenNavigation(
                id=screen.id,
                links=in_order(navigation.links(screen.id)),
                sign_in_via=in_order(navigation.sign_in_screens_for(screen.id)),
            )
            for screen in skeleton.screens
        ],
        actors=[
            ActorReach(
                id=actor.id, reachable=in_order(navigation.reachable_by(actor.id))
            )
            for actor in architecture.actors
        ],
        journeys=[
            JourneyLinks(id=journey.id, steps=_step_links(navigation, journey))
            for journey in architecture.journeys
        ],
    )


def _step_links(
    navigation: NavigationModel, journey: UserJourney
) -> list[JourneyStepLink]:
    """Each step of a journey with how the actor gets there; none on the first."""
    steps = [step.screen_id for step in journey.steps]
    return [
        JourneyStepLink(
            screen_id=screen_id,
            link=navigation.step_link(steps, index) if index else None,
        )
        for index, screen_id in enumerate(steps)
    ]
