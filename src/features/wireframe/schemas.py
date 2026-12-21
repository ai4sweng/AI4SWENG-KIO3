"""API request and response schemas for wireframe generation."""

from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from src.core.schemas import LLMParameters
from src.features.wireframe.domain_models.derived_navigation import DerivedNavigation
from src.features.wireframe.domain_models.feedback import FeedbackRequest
from src.features.wireframe.domain_models.diagram import DiagramView
from src.features.wireframe.domain_models.judgement import WireframeJudgement
from src.features.wireframe.domain_models.run_summary import RunSummary
from src.features.wireframe.models import Wireframe
from src.features.wireframe.services.diagram_catalog import list_diagrams
from src.features.wireframe.services.navigation import derive_navigation
from src.features.wireframe.services.run_summary import summarize_run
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
    """What a generation receives: the inputs and the LLM to use."""

    requirements: list[RequirementIn] = Field(min_length=1)
    user_stories: list[UserStoryIn] = Field(min_length=1)
    llm: LLMParameters


# -------------------------
# Run overview, shared by the generation and refinement responses
# -------------------------

# Where a client fetches one diagram of a run.
DIAGRAM_URL = "/wireframes/{run_id}/diagrams/{diagram_id}"


class DiagramOut(BaseModel):
    """One diagram of a run, and where to fetch its image."""

    id: str
    view: DiagramView
    title: str
    description: str
    url: str


class SuggestionOut(BaseModel):
    """A question or a suggestion for the user about the run."""

    type: Literal["question", "suggestion"]
    text: str


# -------------------------
# POST /wireframes/ - response
# -------------------------


class GenerateWireframesOut(BaseModel):
    """What a generation returns: the overview of the new run, without its skeleton."""

    run_id: str
    errors_total: int
    summary: RunSummary
    diagrams: list[DiagramOut]
    # Reserved for questions and suggestions to the user: none is produced yet.
    suggestions: list[SuggestionOut] = Field(default_factory=list)

    @classmethod
    def from_wireframe(cls, wireframe: Wireframe):
        """Build the generation response from the stored run."""
        return cls(
            run_id=wireframe.run_id,
            errors_total=_count_errors(wireframe),
            **_overview(wireframe),
        )


# -------------------------
# GET /wireframes/{run_id} - request
# -------------------------


class WireframeDetail(str, Enum):
    """How much of a run GET /wireframes/{run_id} returns."""

    # What a client uses almost always.
    summary = "summary"
    # That and what serves to debug or audit the run.
    full = "full"


# -------------------------
# GET /wireframes/{run_id} - response
# -------------------------


class ValidationIssueOut(BaseModel):
    """One problem the validation found in the skeleton."""

    code: str
    message: str
    severity: str
    entity_type: str = ""
    entity_id: str = ""


class WireframeOut(BaseModel):
    """A run as the generation returned it, with its skeleton."""

    run_id: str
    # Refinement history. None and empty on a run generated from scratch.
    parent_run_id: str | None
    errors_total: int
    feedback_requests: list[FeedbackRequest]
    summary: RunSummary
    diagrams: list[DiagramOut]
    # Reserved for questions and suggestions to the user: none is produced yet.
    suggestions: list[SuggestionOut] = Field(default_factory=list)
    skeleton: WireframeSkeletonSpec

    @classmethod
    def from_wireframe(cls, wireframe: Wireframe):
        """Build the summary of a saved run from the stored run."""
        return cls(**_run_fields(wireframe))


class WireframeDetailOut(WireframeOut):
    """A run with what serves to debug or audit it as well."""

    feedback: str | None
    validation_issues: list[ValidationIssueOut]
    # None when structural errors remained, or when the run is a refinement.
    judgement: WireframeJudgement | None
    navigation: DerivedNavigation

    @classmethod
    def from_wireframe(cls, wireframe: Wireframe):
        """Build the full detail of a saved run from the stored run."""
        fields = _run_fields(wireframe)
        return cls(
            **fields,
            feedback=wireframe.feedback,
            validation_issues=wireframe.validation_issues,
            judgement=wireframe.judgement,
            navigation=derive_navigation(fields["skeleton"]),
        )


# -------------------------
# POST /wireframes/{run_id}/refinements - request
# -------------------------


class RefineWireframesIn(BaseModel):
    """What a refinement receives: the feedback and the LLM to use."""

    feedback: str = Field(min_length=1)
    llm: LLMParameters


# -------------------------
# POST /wireframes/{run_id}/refinements - response
# -------------------------


class RefineWireframesOut(BaseModel):
    """What a refinement returns: the new run's overview and its requests."""

    run_id: str
    parent_run_id: str
    errors_total: int
    # Every request the new skeleton reflects: the inherited ones first, then
    # the ones extracted from this feedback.
    feedback_requests: list[FeedbackRequest]
    summary: RunSummary
    diagrams: list[DiagramOut]
    # Reserved for questions and suggestions to the user: none is produced yet.
    suggestions: list[SuggestionOut] = Field(default_factory=list)

    @classmethod
    def from_wireframe(cls, wireframe: Wireframe):
        """Build the refinement response from the stored run."""
        return cls(
            run_id=wireframe.run_id,
            parent_run_id=wireframe.parent_run_id,
            errors_total=_count_errors(wireframe),
            feedback_requests=wireframe.feedback_requests,
            **_overview(wireframe),
        )


# -------------------------
# Helpers
# -------------------------


def _count_errors(wireframe: Wireframe) -> int:
    return sum(issue["severity"] == "error" for issue in wireframe.validation_issues)


def _run_fields(wireframe: Wireframe) -> dict[str, Any]:
    """The fields of a run that GET /wireframes/{run_id} always returns."""
    return {
        "run_id": wireframe.run_id,
        "parent_run_id": wireframe.parent_run_id,
        "errors_total": _count_errors(wireframe),
        "feedback_requests": wireframe.feedback_requests or [],
        "skeleton": WireframeSkeletonSpec.model_validate(wireframe.skeleton),
        **_overview(wireframe),
    }


def _overview(wireframe: Wireframe) -> dict[str, Any]:
    """The summary and the diagram list of a run, as the response fields take them."""
    skeleton = WireframeSkeletonSpec.model_validate(wireframe.skeleton)
    judgement = None
    if wireframe.judgement is not None:
        judgement = WireframeJudgement.model_validate(wireframe.judgement)
    return {
        "summary": summarize_run(skeleton, judgement),
        "diagrams": [
            DiagramOut(
                id=entry.id,
                view=entry.view,
                title=entry.title,
                description=entry.description,
                url=DIAGRAM_URL.format(run_id=wireframe.run_id, diagram_id=entry.id),
            )
            for entry in list_diagrams(skeleton)
        ],
    }
