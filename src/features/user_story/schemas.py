from pydantic import BaseModel

from src.core.schemas import LLMParameters
from src.features.user_story.models import UserStory


class UserStoryBase(BaseModel):
    text: str
    acceptance_criteria: list[str] | None = None


class UserStoryIn(UserStoryBase):
    id: str | None = None

    def as_user_story(self):
        return UserStory(
            id=self.id, text=self.text, acceptance_criteria=self.acceptance_criteria
        )


class UserStoryOut(UserStoryBase):
    id: int

    @classmethod
    def from_user_story(cls, user_story: UserStory):
        return cls(
            id=user_story.id,
            text=user_story.text,
            acceptance_criteria=user_story.acceptance_criteria,
        )


class GenerateUserStoriesIn(BaseModel):
    text: str
    llm: LLMParameters


class GenerateUserStoriesOut(BaseModel):
    user_stories: list[UserStoryOut]


class EvaluateUserStoriesIn(BaseModel):
    id: str
    user_stories: list[UserStoryIn]
    text: str
    chunking_strategy: str


class EvaluateUserStoriesAggregateOut(BaseModel):
    id: str
    coverage: float
    correctness: float
    matches: dict[str, list[str]]
    qus_results: list[tuple[str, dict[str, bool]]]
    qus: dict[str, float]
