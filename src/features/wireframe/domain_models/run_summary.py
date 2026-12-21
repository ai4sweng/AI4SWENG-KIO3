"""What a run designed, at a glance: worked out from the run without the LLM."""

from src.features.wireframe.domain_models.common import StrictModel


class NamedRef(StrictModel):
    """A part of the skeleton named by its identifier and its name."""

    id: str
    name: str


class JourneyRef(StrictModel):
    """A journey and the actor who follows it."""

    id: str
    name: str
    actor_id: str


class RunCounts(StrictModel):
    """How many parts of each kind the skeleton has."""

    sections: int
    screens: int
    flows: int
    journeys: int


class CoverageCounts(StrictModel):
    """How many assessments the judge gave each status.

    Every status is present, with zero when the judge gave it to none.
    """

    # One field per value of AssessmentStatus, in the same order: a test checks it.
    covered: int
    partially_covered: int
    missing: int
    not_applicable: int


class Coverage(StrictModel):
    """How many user stories and requirements the judge gave each status."""

    user_stories: CoverageCounts
    requirements: CoverageCounts


class RunSummary(StrictModel):
    """The application a run designed, its actors, its size and its coverage."""

    app_name: str
    entry_screen: NamedRef | None
    actors: list[NamedRef]
    counts: RunCounts
    journeys: list[JourneyRef]
    # None when the run was not judged: errors remained, or it is a refinement.
    coverage: Coverage | None
