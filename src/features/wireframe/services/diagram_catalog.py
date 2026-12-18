"""The diagrams of a run: which there are, what each one shows and how to draw it.

The diagram list of the API responses, the manifest of the ZIP and the image routes
all read this catalog, so a diagram keeps the same id, title and description wherever
it appears. Listing costs nothing: a diagram is only drawn when its image is asked for.

The diagram of every screen and flow stays out of the catalog until it is redesigned:
it draws flows alone, so a page reached only through a menu or a tab looks like an
entry with nothing leading to it.
"""

from collections.abc import Callable
from dataclasses import dataclass

from src.features.wireframe.domain_models.flow_diagram import DiagramView, FlowDiagram
from src.features.wireframe.domain_models.wireframe import UserJourney
from src.features.wireframe.services.journey_view import (
    build_journey_diagram,
    journey_title,
)
from src.features.wireframe.services.site_map_view import (
    build_site_map,
    site_map_title,
)
from src.features.wireframe.structured_output import WireframeSkeletonSpec


@dataclass(frozen=True)
class DiagramEntry:
    """One diagram of a run, ready to be listed or drawn."""

    id: str
    view: DiagramView
    title: str
    description: str
    draw: Callable[[], FlowDiagram]


def list_diagrams(skeleton: WireframeSkeletonSpec) -> list[DiagramEntry]:
    """Return the site map, then the task flow of each journey."""
    entries = [
        DiagramEntry(
            id="site-map",
            view=DiagramView.site_map,
            title=site_map_title(skeleton),
            description=(
                f"Site map of {skeleton.app_name}: its {len(skeleton.screens)} pages "
                "and the page each one hangs from. A lock marks the pages that need "
                "signing in."
            ),
            draw=lambda: build_site_map(skeleton),
        ),
    ]
    entries += [
        _journey_entry(skeleton, journey)
        for journey in skeleton.information_architecture.journeys
    ]
    return entries


def find_diagram(
    skeleton: WireframeSkeletonSpec, diagram_id: str
) -> DiagramEntry | None:
    """Return the diagram of a skeleton with this id, or None when it has none."""
    return next(
        (entry for entry in list_diagrams(skeleton) if entry.id == diagram_id), None
    )


def _journey_entry(
    skeleton: WireframeSkeletonSpec, journey: UserJourney
) -> DiagramEntry:
    """The task flow of one journey."""
    names = {screen.id: screen.name for screen in skeleton.screens}
    actors = {
        actor.id: actor.name for actor in skeleton.information_architecture.actors
    }
    first, last = journey.steps[0].screen_id, journey.steps[-1].screen_id
    actor = actors.get(journey.actor_id, journey.actor_id)
    return DiagramEntry(
        id=f"journey-{journey.id.lower()}",
        view=DiagramView.journey,
        title=journey_title(skeleton, journey),
        description=(
            f"Journey {journey.id} of the {actor}, {journey.name}: "
            f"{len(journey.steps)} steps from {names.get(first, first)} "
            f"to {names.get(last, last)}."
        ),
        draw=lambda: build_journey_diagram(skeleton, journey),
    )
