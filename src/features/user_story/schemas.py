from pydantic import BaseModel

from src.features.user_story.models import UserStory


class GenerateUserStoriesIn(BaseModel):
    text: str


class UserStoryOut(BaseModel):
    id: str
    text: str

    @classmethod
    def from_user_story(cls, user_story: UserStory):
        return cls(id=str(user_story.id), text=user_story.text)


class GenerateUserStoriesOut(BaseModel):
    user_stories: list[UserStoryOut]


class EvaluateUserStoriesIn(BaseModel):
    id: str
    user_stories: list[UserStoryOut]
    text: str
    chunking_strategy: str

class EvaluateUserStoriesAggregateOut(BaseModel):
    id: str
    coverage: float
    correctness: float
    qus: dict[str, float]