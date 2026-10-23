from typing import Protocol, Type, TypeVar

from pydantic import BaseModel

from src.features.nf_requirement.models import NFRequirement
from src.features.requirement.models import Requirement
from src.features.user_story.models import UserStory

T = TypeVar("T")


class ILLM(Protocol):
    async def generate(self, prompt: str) -> str: ...
    async def generate_structured[T: BaseModel](
        self, prompt: str, response_format: type[T]
    ) -> T: ...


class ILLMFactory(Protocol):
    def get(self, provider: str, model: str) -> ILLM: ...


class ISession(Protocol):
    def init_session(self) -> str: ...
    def has_session(self, session_id: str) -> bool: ...
    def store_value(self, session_id: str, key: str, value: object) -> None: ...
    def get_value(self, session_id: str, key: str, t: Type[T]) -> T: ...


class IUserStoryRepository(Protocol):
    async def save(self, user_stories: list[UserStory]) -> list[UserStory]: ...
    async def update(self, user_story_id: int, data: dict) -> UserStory | None: ...
    async def get(self, user_story_id: int) -> UserStory | None: ...
    async def delete(self, user_story_ids: list[int]) -> None: ...


class IRequirementRepository(Protocol):
    async def save(self, requirements: list[Requirement]) -> list[Requirement]: ...


class INFRequirementRepository(Protocol):
    async def save(
        self, nf_requirements: list[NFRequirement]
    ) -> list[NFRequirement]: ...
