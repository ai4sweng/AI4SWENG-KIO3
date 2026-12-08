from typing import Annotated

from fastapi import Depends

from src.services.interfaces import (
    IKio1TaskRepository,
    ILLMFactory,
    INFRequirementRepository,
    IRequirementRepository,
    ISession,
    IUserStoryRepository,
)
from src.services.llm_factory import LLMFactory
from src.services.repositories.kio1_task_repository import Kio1TaskRepository
from src.services.repositories.nf_requirement_repository import NFRequirementRepository
from src.services.repositories.requirement_repository import RequirementRepository
from src.services.repositories.user_story_repository import UserStoryRepository
from src.services.session.in_memory_session import InMemorySession

# Services
LLMFactoryDep = Annotated[ILLMFactory, Depends(LLMFactory)]

SessionDep = Annotated[ISession, Depends(InMemorySession)]

# Repositories
UserStoryRepositoryDep = Annotated[
    IUserStoryRepository,
    Depends(UserStoryRepository),
]

RequirementRepositoryDep = Annotated[
    IRequirementRepository,
    Depends(RequirementRepository),
]

NFRequirementRepositoryDep = Annotated[
    INFRequirementRepository,
    Depends(NFRequirementRepository),
]

Kio1TaskRepositoryDep = Annotated[
    IKio1TaskRepository,
    Depends(Kio1TaskRepository),
]
