from typing import Annotated

from fastapi import Depends

from src.services.interfaces import ILLMFactory, IUserStoryRepository
from src.services.llm_factory import LLMFactory
from src.services.repositories.user_story_repository import UserStoryRepository

# Services
LLMFactoryDep = Annotated[ILLMFactory, Depends(LLMFactory)]

# Repositories
UserStoryRepositoryDep = Annotated[
    IUserStoryRepository,
    Depends(UserStoryRepository),
]
