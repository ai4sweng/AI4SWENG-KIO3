"""Opt-in live tracing of the application internals.

Instrumented code calls ``emit`` to publish events (planning, tool calls,
session reads/writes, LLM calls, ...) to every subscriber, e.g. the
``GET /agent/trace`` stream used by the terminal demo. Without subscribers
``emit`` returns immediately, so instrumentation costs nothing when unused.
"""

import asyncio
import itertools
import time
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any

from pydantic import BaseModel

__all__ = [
    "TraceEvent",
    "describe",
    "emit",
    "llm_call",
    "run_scope",
    "subscription",
    "to_jsonable",
    "tool_scope",
]

TraceEvent = dict[str, Any]

_subscribers: dict[asyncio.Queue[TraceEvent], asyncio.AbstractEventLoop] = {}
_current_tool: ContextVar[str | None] = ContextVar("current_tool", default=None)
_current_run: ContextVar[str | None] = ContextVar("current_run", default=None)
_llm_call_ids = itertools.count(1)


def emit(event: str, **data: Any) -> None:
    """Publish an event to all subscribers, tagged with the running tool (if any)."""
    if not _subscribers:
        return

    record: TraceEvent = {
        "event": event,
        "ts": time.time(),
        "run": _current_run.get(),
        "tool": _current_tool.get(),
        **data,
    }
    # thread-safe: some tools run blocking work in worker threads
    for queue, loop in list(_subscribers.items()):
        loop.call_soon_threadsafe(queue.put_nowait, record)


@contextmanager
def subscription() -> Iterator[asyncio.Queue[TraceEvent]]:
    """Receive every event emitted while the context is open."""
    queue: asyncio.Queue[TraceEvent] = asyncio.Queue()
    _subscribers[queue] = asyncio.get_running_loop()
    try:
        yield queue
    finally:
        _subscribers.pop(queue, None)


@contextmanager
def run_scope(run_id: str) -> Iterator[None]:
    """Tag the events emitted inside the context with ``run_id``, so that a
    subscriber can tell concurrent agent runs apart."""
    token = _current_run.set(run_id)
    try:
        yield
    finally:
        _current_run.reset(token)


@contextmanager
def tool_scope(tool_name: str) -> Iterator[None]:
    """Tag the events emitted inside the context with ``tool_name``."""
    token = _current_tool.set(tool_name)
    try:
        yield
    finally:
        _current_tool.reset(token)


@contextmanager
def llm_call(model: str, kind: str) -> Iterator[dict[str, Any]]:
    """Trace one LLM call; fields added to the yielded dict (e.g. token usage)
    are attached to the closing ``llm_end`` event."""
    call_id = next(_llm_call_ids)
    emit("llm_start", call_id=call_id, model=model, kind=kind)
    started = time.perf_counter()
    info: dict[str, Any] = {}
    ok = False
    try:
        yield info
        ok = True
    finally:
        emit(
            "llm_end",
            call_id=call_id,
            model=model,
            kind=kind,
            ok=ok,
            seconds=round(time.perf_counter() - started, 3),
            **info,
        )


def describe(value: object) -> str:
    """Short human-readable summary of a value (e.g. a session entry)."""
    if isinstance(value, str):
        return f"{len(value)} chars"
    if isinstance(value, (list, tuple, dict)):
        return f"{len(value)} items"
    return type(value).__name__


def to_jsonable(value: object) -> object:
    if isinstance(value, BaseModel):
        return value.model_dump(mode="json")
    return value
