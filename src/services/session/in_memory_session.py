import uuid
from typing import Type, TypeVar

from loguru import logger

from src.core import tracing
from src.services.interfaces import ISession, SessionKeyError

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

    def store_value(self, session_id: str, key: str, value: object) -> None:
        session = _IN_MEMORY_SESSION[session_id]
        session[key] = value
        tracing.emit(
            "session_write",
            session_id=session_id,
            key=key,
            summary=tracing.describe(value),
        )

    def get_value(self, session_id: str, key: str, t: Type[T]) -> T:
        session = _IN_MEMORY_SESSION[session_id]
        if key not in session:
            raise SessionKeyError(key)
        value = session[key]
        tracing.emit("session_read", session_id=session_id, key=key)
        return value  # type: ignore
