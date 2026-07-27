from pydantic import BaseModel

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


class AgentExecutionIn(BaseModel):
    prompt: str
    text: str | None = None
    user_stories: list[UserStoryIn] | None = None


class AgentExecutionOut(BaseModel):
    user_stories: GenerateUserStoriesOut | None = None
    evaluation: EvaluateUserStoriesAggregateOut | None = None
    acceptance_criteria: GenerateAcceptanceCriteriaAggregateOut | None = None
    requirements: RequirementsOut | None = None
    requirements_acceptance_criteria: (
        GenerateRequirementsAcceptanceCriteriaAggregateOut | None
    ) = None
    nf_requirements: NFRequirementsOut | None = None
