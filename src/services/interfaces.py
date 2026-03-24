from typing import Protocol

from src.features.user_story.models import UserStory


class ILLM(Protocol):
    async def generate(self, prompt: str) -> str: ...


class IUserStoryRepository(Protocol):
    async def save(self, user_stories: list[UserStory]) -> list[UserStory]: ...
