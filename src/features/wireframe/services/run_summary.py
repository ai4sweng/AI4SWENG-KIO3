"""The summary of a run, worked out from its skeleton and its judgement."""

from collections import Counter
from collections.abc import Sequence

from src.features.wireframe.domain_models.judgement import (
    AssessmentStatus,
    RequirementAssessment,
    UserStoryAssessment,
    WireframeJudgement,
)
from src.features.wireframe.domain_models.run_summary import (
    Coverage,
    CoverageCounts,
    JourneyRef,
    NamedRef,
    RunCounts,
    RunSummary,
)
from src.features.wireframe.structured_output import WireframeSkeletonSpec


def summarize_run(
    skeleton: WireframeSkeletonSpec, judgement: WireframeJudgement | None
) -> RunSummary:
    """Name the application, its entry and actors, count its parts and its coverage."""
    architecture = skeleton.information_architecture
    screens = {screen.id: screen for screen in skeleton.screens}
    entry = screens.get(architecture.entry_screen_id or "")
    coverage = None
    if judgement is not None:
        coverage = Coverage(
            user_stories=_status_counts(judgement.user_story_assessments),
            requirements=_status_counts(judgement.requirement_assessments),
        )
    return RunSummary(
        app_name=skeleton.app_name,
        entry_screen=NamedRef(id=entry.id, name=entry.name) if entry else None,
        actors=[
            NamedRef(id=actor.id, name=actor.name) for actor in architecture.actors
        ],
        counts=RunCounts(
            sections=len(architecture.sections),
            screens=len(skeleton.screens),
            flows=len(skeleton.flows),
            journeys=len(architecture.journeys),
        ),
        journeys=[
            JourneyRef(id=journey.id, name=journey.name, actor_id=journey.actor_id)
            for journey in architecture.journeys
        ],
        coverage=coverage,
    )


def _status_counts(
    assessments: Sequence[UserStoryAssessment] | Sequence[RequirementAssessment],
) -> CoverageCounts:
    """Count the assessments by status, with zero for a status none of them has."""
    counts = Counter(assessment.status for assessment in assessments)
    return CoverageCounts(
        covered=counts[AssessmentStatus.covered],
        partially_covered=counts[AssessmentStatus.partially_covered],
        missing=counts[AssessmentStatus.missing],
        not_applicable=counts[AssessmentStatus.not_applicable],
    )
