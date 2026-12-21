"""Structured, read-only assessments of a wireframe skeleton."""

from enum import Enum
from typing import Annotated

from pydantic import Field

from src.features.wireframe.domain_models.common import StrictModel
from src.features.wireframe.domain_models.requirements import RequirementRef
from src.features.wireframe.domain_models.user_stories import UserStoryId
from src.features.wireframe.domain_models.wireframe import (
    FeedbackPresentation,
    FlowId,
    JourneyId,
    ScreenId,
    ScreenCapabilityType,
    ScreenFeedbackType,
    WireframeTraceId,
)


JFIND_ID_PATTERN = r"^JFIND-([A-Z0-9-]{1,20}-)?[0-9]{1,}$"

JudgementFindingId = Annotated[
    str,
    Field(
        pattern=JFIND_ID_PATTERN,
        description="Unique judgement finding identifier, such as JFIND-001.",
    ),
]


# The enums below are part of the schema the judge answers with. Each is described
# by a comment and not a docstring: a docstring would change that schema.


# How serious a finding is.
class JudgementSeverity(str, Enum):
    critical = "critical"
    error = "error"
    warning = "warning"
    info = "info"


# How far the skeleton covers a user story or a requirement.
class AssessmentStatus(str, Enum):
    covered = "covered"
    partially_covered = "partially_covered"
    missing = "missing"
    not_applicable = "not_applicable"


# Whether the change a finding recommends must be made (and is then made by the
# functional refinement) or is only a suggestion.
class RecommendationStrength(str, Enum):
    necessary = "necessary"
    optional = "optional"


class CapabilityEvidence(StrictModel):
    """A screen capability type that supports an assessment."""

    screen_id: ScreenId
    type: ScreenCapabilityType


class FeedbackEvidence(StrictModel):
    """A screen feedback type that supports an assessment."""

    screen_id: ScreenId
    type: ScreenFeedbackType
    presentation: FeedbackPresentation


class UserStoryAssessment(StrictModel):
    """Assessment of whether one user story is realizable in the skeleton."""

    user_story_id: UserStoryId
    status: AssessmentStatus
    supporting_screen_ids: list[ScreenId] = Field(default_factory=list)
    supporting_flow_ids: list[FlowId] = Field(default_factory=list)
    supporting_capabilities: list[CapabilityEvidence] = Field(default_factory=list)
    supporting_feedback: list[FeedbackEvidence] = Field(default_factory=list)
    gaps: list[str] = Field(default_factory=list)
    rationale: str = Field(min_length=1)


class RequirementAssessment(StrictModel):
    """Assessment of one requirement's representation in the wireframe."""

    requirement_id: RequirementRef
    status: AssessmentStatus
    supporting_screen_ids: list[ScreenId] = Field(default_factory=list)
    supporting_flow_ids: list[FlowId] = Field(default_factory=list)
    supporting_capabilities: list[CapabilityEvidence] = Field(default_factory=list)
    supporting_feedback: list[FeedbackEvidence] = Field(default_factory=list)
    gaps: list[str] = Field(default_factory=list)
    rationale: str = Field(min_length=1)


class JudgementFinding(StrictModel):
    """Cross-cutting architecture, traceability, or simplification observation."""

    code: JudgementFindingId
    severity: JudgementSeverity
    message: str = Field(min_length=1)
    screen_ids: list[ScreenId] = Field(default_factory=list)
    flow_ids: list[FlowId] = Field(default_factory=list)
    journey_ids: list[JourneyId] = Field(default_factory=list)
    trace_link_ids: list[WireframeTraceId] = Field(default_factory=list)
    from_requirement_ids: list[RequirementRef] = Field(default_factory=list)
    from_user_story_ids: list[UserStoryId] = Field(default_factory=list)
    recommendation: str = Field(default="")
    # Pairing a recommendation with its strength is checked by the judgement
    # validation rather than here. A model validator would reject the whole response
    # while it is parsed, before the correction round could repair a single finding.
    recommendation_strength: RecommendationStrength | None = None


class WireframeJudgement(StrictModel):
    """Complete read-only assessment of skeleton architecture and coverage."""

    user_story_assessments: list[UserStoryAssessment] = Field(default_factory=list)
    requirement_assessments: list[RequirementAssessment] = Field(default_factory=list)
    findings: list[JudgementFinding] = Field(default_factory=list)
