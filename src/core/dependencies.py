from typing import Annotated

from fastapi import Depends

from src.core.config import Config, read_config
from src.services.interfaces import ILLM, IUserStoryRepository
from src.services.llm import LLM
from src.services.repositories.user_story_repository import UserStoryRepository

# Configuration
ConfigDep = Annotated[Config, read_config]

# Services
LLMDep = Annotated[ILLM, Depends(LLM)]

# Repositories
UserStoryRepositoryDep = Annotated[
    IUserStoryRepository,
    Depends(UserStoryRepository),
]
