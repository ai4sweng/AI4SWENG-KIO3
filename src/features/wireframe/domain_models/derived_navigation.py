"""Navigation that follows from a skeleton, worked out by code and never by the LLM.

It states what the diagrams draw: where each screen leads, which sign-in a screen
asks for, what each actor reaches and how each journey moves from step to step.
"""

from enum import Enum

from src.features.wireframe.domain_models.common import StrictModel


class StepLink(str, Enum):
    """How a journey gets from one step to the next."""

    same_screen = "same_screen"
    flow = "flow"
    global_navigation = "global_navigation"
    section_navigation = "section_navigation"
    sign_in_detour = "sign_in_detour"
    signed_in = "signed_in"


class ScreenNavigation(StrictModel):
    """Where one screen leads, and the sign-in it asks for when it is private."""

    id: str
    # The screens one flow, menu entry or tab away.
    links: list[str]
    # The sign-in screens that someone opening it without signing in goes through.
    sign_in_via: list[str]


class ActorReach(StrictModel):
    """The screens an actor reaches from the entry, signing in where it has to."""

    id: str
    reachable: list[str]


class JourneyStepLink(StrictModel):
    """One step of a journey, and how the actor gets there from the step before."""

    screen_id: str
    # None on the first step, and when nothing leads from the step before.
    link: StepLink | None


class JourneyLinks(StrictModel):
    """The steps of one journey, each with how the actor gets there."""

    id: str
    steps: list[JourneyStepLink]


class DerivedNavigation(StrictModel):
    """The navigation of a skeleton as a person moving through it would find it."""

    reachable_without_sign_in: list[str]
    screens: list[ScreenNavigation]
    actors: list[ActorReach]
    journeys: list[JourneyLinks]
