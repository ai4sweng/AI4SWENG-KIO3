from typing import Protocol

from pydantic import BaseModel

from src.features.requirement.models import Requirement
from src.features.user_story.models import UserStory


class ILLM(Protocol):
    async def generate(self, prompt: str) -> str: ...
    async def generate_structured[T: BaseModel](
        self, prompt: str, response_format: type[T]
    ) -> T: ...


class ILLMFactory(Protocol):
    def get(self, provider: str, model: str) -> ILLM: ...


class IUserStoryRepository(Protocol):
    async def save(self, user_stories: list[UserStory]) -> list[UserStory]: ...
    async def update(self, user_story_id: int, data: dict) -> UserStory | None: ...
    async def get(self, user_story_id: int) -> UserStory | None: ...


class IRequirementRepository(Protocol):
    async def save(self, requirements: list[Requirement]) -> list[Requirement]: ...
