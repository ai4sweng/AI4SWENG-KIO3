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
