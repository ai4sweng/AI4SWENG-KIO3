from pydantic import BaseModel

from src.features.requirement.schemas import GenerateRequirementsOut
from src.features.user_story.schemas import (
    EvaluateUserStoriesAggregateOut,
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
    requirements: GenerateRequirementsOut | None = None
