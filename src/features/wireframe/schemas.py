"""API request and response schemas for wireframe generation."""

from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

from src.core.schemas import LLMParameters
from src.features.wireframe.domain_models.feedback import FeedbackRequest
from src.features.wireframe.domain_models.judgement import WireframeJudgement
from src.features.wireframe.models import Wireframe
from src.features.wireframe.structured_output import WireframeSkeletonSpec


# -------------------------
# POST /wireframes/ - request
# -------------------------


class RequirementIn(BaseModel):
    """A functional requirement as the requirement feature produces it.

    Requirements are identified by ``ref`` throughout the pipeline. The database
    ``id`` travels with them for traceability but is never shown to the model.
    """

    # Lets the agent tool validate the ORM rows it reads from the session.
    model_config = ConfigDict(from_attributes=True)

    id: int | None = None
    ref: str
    title: str
    description: str
    goal: str = ""
    stakeholders: str = ""
    preconditions: str = ""
    postconditions: str = ""
    expected_behavior: str = ""
    trigger: str = ""
    inputs: str = ""
    outputs: str = ""
    extra: dict[str, Any] = Field(default_factory=dict)


class UserStoryIn(BaseModel):
    """A user story as the user story feature produces it."""

    model_config = ConfigDict(from_attributes=True)

    # Stored stories have an integer id. Stories sent in an agent request are
    # never stored, and carry the free text id the caller chose.
    id: int | str
    text: str
    acceptance_criteria: list[str] = Field(default_factory=list)

    @field_validator("acceptance_criteria", mode="before")
    @classmethod
    def _missing_criteria_as_empty(cls, value: list[str] | None) -> list[str]:
        # Stories whose criteria were never generated carry None.
        return value or []


class GenerateWireframesIn(BaseModel):
    requirements: list[RequirementIn] = Field(min_length=1)
    user_stories: list[UserStoryIn] = Field(min_length=1)
    llm: LLMParameters


# -------------------------
# POST /wireframes/ - response
# -------------------------


class GenerateWireframesOut(BaseModel):
    run_id: str
    errors_total: int

    @classmethod
    def from_wireframe(cls, wireframe: Wireframe):
        return cls(
            run_id=wireframe.run_id,
            errors_total=_count_errors(wireframe),
        )


# -------------------------
# GET /wireframes/{run_id} - response
# -------------------------


class ValidationIssueOut(BaseModel):
    code: str
    message: str
    severity: str
    entity_type: str = ""
    entity_id: str = ""


class WireframeOut(BaseModel):
    run_id: str
    errors_total: int
    skeleton: WireframeSkeletonSpec
    validation_issues: list[ValidationIssueOut]
    # None when structural errors remained, or when the run is a refinement.
    judgement: WireframeJudgement | None
    # Refinement history. Empty on a run generated from scratch.
    parent_run_id: str | None
    feedback: str | None
    feedback_requests: list[FeedbackRequest]

    @classmethod
    def from_wireframe(cls, wireframe: Wireframe):
        return cls(
            run_id=wireframe.run_id,
            errors_total=_count_errors(wireframe),
            skeleton=wireframe.skeleton,
            validation_issues=wireframe.validation_issues,
            judgement=wireframe.judgement,
            parent_run_id=wireframe.parent_run_id,
            feedback=wireframe.feedback,
            feedback_requests=wireframe.feedback_requests or [],
        )


# -------------------------
# POST /wireframes/{run_id}/refinements - request
# -------------------------


class RefineWireframesIn(BaseModel):
    feedback: str = Field(min_length=1)
    llm: LLMParameters


# -------------------------
# POST /wireframes/{run_id}/refinements - response
# -------------------------


class RefineWireframesOut(BaseModel):
    run_id: str
    parent_run_id: str
    errors_total: int
    # Every request the new skeleton reflects: the inherited ones first, then
    # the ones extracted from this feedback.
    feedback_requests: list[FeedbackRequest]

    @classmethod
    def from_wireframe(cls, wireframe: Wireframe):
        return cls(
            run_id=wireframe.run_id,
            parent_run_id=wireframe.parent_run_id,
            errors_total=_count_errors(wireframe),
            feedback_requests=wireframe.feedback_requests,
        )


# -------------------------
# Helpers
# -------------------------


def _count_errors(wireframe: Wireframe) -> int:
    return sum(issue["severity"] == "error" for issue in wireframe.validation_issues)
