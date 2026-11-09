import uuid
from typing import Type, TypeVar

from loguru import logger

from src.services.interfaces import ISession

T = TypeVar("T")

_Session = dict[str, object]

_IN_MEMORY_SESSION: dict[str, _Session] = {}


class InMemorySession(ISession):
    def __init__(self) -> None:
        logger.warning("Using InMemorySession, mock implementation!")

    def init_session(self) -> str:
        session_id = str(uuid.uuid4())
        _IN_MEMORY_SESSION[session_id] = {}
        return session_id

    def has_session(self, session_id: str) -> bool:
        return session_id in _IN_MEMORY_SESSION

    def store_value(self, session_id: str, key: str, value: object) -> None:
        session = _IN_MEMORY_SESSION[session_id]
        session[key] = value

    def get_value(self, session_id: str, key: str, t: Type[T]) -> T:
        session = _IN_MEMORY_SESSION[session_id]
        value = session[key]
        return value  # type: ignore
