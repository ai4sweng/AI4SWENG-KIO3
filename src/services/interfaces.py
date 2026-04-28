from typing import Protocol

from src.features.requirement.models import Requirement
from src.features.user_story.models import UserStory


class ILLM(Protocol):
    async def generate(self, prompt: str) -> str: ...


class ILLMFactory(Protocol):
    def get(self, provider: str, model: str) -> ILLM: ...


class IUserStoryRepository(Protocol):
    async def save(self, user_stories: list[UserStory]) -> list[UserStory]: ...


class IRequirementRepository(Protocol):
    async def save(self, requirements: list[Requirement]) -> list[Requirement]: ...
