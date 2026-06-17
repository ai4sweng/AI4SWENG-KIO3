from pydantic import BaseModel

from src.core.schemas import LLMParameters
from src.features.user_story.models import UserStory


class UserStoryBase(BaseModel):
    text: str


class UserStoryIn(UserStoryBase):
    id: str | None = None

    def as_user_story(self):
        return UserStory(id=self.id, text=self.text)


class UserStoryOut(UserStoryBase):
    id: int

    @classmethod
    def from_user_story(cls, user_story: UserStory):
        return cls(
            id=user_story.id,
            text=user_story.text,
        )


class GenerateUserStoriesIn(BaseModel):
    text: str


class GenerateUserStoriesOut(BaseModel):
    user_stories: list[UserStoryOut]

    @classmethod
    def from_user_stories(cls, user_stories: list[UserStory]):
        return cls(
            user_stories=[UserStoryOut.from_user_story(us) for us in user_stories]
        )


class GenerateAcceptanceCriteriaIn(BaseModel):
    llm: LLMParameters


class GenerateAcceptanceCriteriaOut(BaseModel):
    acceptance_criteria: list[str]


class AcceptanceCriteriaForStoryOut(BaseModel):
    user_story: UserStoryOut
    acceptance_criteria: list[str]


class GenerateAcceptanceCriteriaAggregateOut(BaseModel):
    results: list[AcceptanceCriteriaForStoryOut]


class EvaluateUserStoriesIn(BaseModel):
    user_stories: list[UserStoryIn]
    text: str
    chunking_strategy: str


class EvaluateUserStoriesAggregateOut(BaseModel):
    coverage: float
    correctness: float
    matches: dict[str, list[str]]
    qus_results: list[tuple[str, dict[str, bool]]]
    qus: dict[str, float]
