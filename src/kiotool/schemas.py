from typing import Any

from pydantic import BaseModel, Field

from src.features.nf_requirement.schemas import NFRequirementsOut
from src.features.requirement.schemas import (
    GenerateRequirementsAcceptanceCriteriaAggregateOut,
    RequirementsOut,
)
from src.features.user_story.schemas import (
    EvaluateUserStoriesAggregateOut,
    GenerateAcceptanceCriteriaAggregateOut,
    GenerateUserStoriesOut,
    UserStoryIn,
)
from src.features.wireframe.schemas import GenerateWireframesOut, RefineWireframesOut


class AgentExecutionIn(BaseModel):
    prompt: str
    text: str | None = None
    user_stories: list[UserStoryIn] | None = None
    session_id: str | None = None


class ToolErrorOut(BaseModel):
    """A plan step that failed; the other steps still ran."""

    tool: str
    type: str
    message: str
    details: dict[str, Any] = Field(default_factory=dict)


class AgentExecutionOut(BaseModel):
    session_id: str | None = None
    user_stories: GenerateUserStoriesOut | None = None
    evaluation: EvaluateUserStoriesAggregateOut | None = None
    acceptance_criteria: GenerateAcceptanceCriteriaAggregateOut | None = None
    requirements: RequirementsOut | None = None
    requirements_acceptance_criteria: (
        GenerateRequirementsAcceptanceCriteriaAggregateOut | None
    ) = None
    nf_requirements: NFRequirementsOut | None = None
    wireframes: GenerateWireframesOut | RefineWireframesOut | None = None
    errors: list[ToolErrorOut] = Field(default_factory=list)
