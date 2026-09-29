from pydantic import BaseModel, Field

from src.features.nf_requirement.schemas import GenerateNFRequirementsOut
from src.features.requirement.schemas import GenerateRequirementsOut
from src.features.user_story.schemas import (
    EvaluateUserStoriesAggregateOut,
    GenerateAcceptanceCriteriaAggregateOut,
    GenerateUserStoriesOut,
    UserStoryIn,
)


class AgentExecutionIn(BaseModel):
    prompt: str
    text: str | None = None
    user_stories: list[UserStoryIn] | None = None


class AgentPlanExecutionIn(AgentExecutionIn):
    """A request with the plan to run, as confirmed by the user."""

    plan: list[str] = Field(min_length=1)


class AgentToolOut(BaseModel):
    name: str
    description: str
    feature: str


class AgentToolsOut(BaseModel):
    planner_model: str
    system_prompt: str
    tools: list[AgentToolOut]


class AgentExecutionOut(BaseModel):
    user_stories: GenerateUserStoriesOut | None = None
    evaluation: EvaluateUserStoriesAggregateOut | None = None
    acceptance_criteria: GenerateAcceptanceCriteriaAggregateOut | None = None
    requirements: GenerateRequirementsOut | None = None
    nf_requirements: GenerateNFRequirementsOut | None = None
