from pydantic import BaseModel

from src.features.user_story.models import UserStory


class UserStoryIn(BaseModel):
    text: str
    id: str | None = None

    def as_user_story(self):
        return UserStory(id=self.id, text=self.text)


class UserStoryOut(BaseModel):
    id: str
    text: str

    @classmethod
    def from_user_story(cls, user_story: UserStory):
        return cls(id=str(user_story.id), text=user_story.text)


class GenerateUserStoriesIn(BaseModel):
    text: str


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
