import asyncio
import threading

import pytest

from src.core import tracing


def _drain(queue: asyncio.Queue[tracing.TraceEvent]) -> list[tracing.TraceEvent]:
    events: list[tracing.TraceEvent] = []
    while not queue.empty():
        events.append(queue.get_nowait())
    return events


def test_emit_without_subscribers_is_a_no_op() -> None:
    tracing.emit("anything", value=1)  # must not raise nor require a loop


@pytest.mark.asyncio
async def test_subscription_receives_events_tagged_with_tool() -> None:
    with tracing.subscription() as queue:
        tracing.emit("outside")
        with tracing.tool_scope("generate_user_stories"):
            tracing.emit("inside", value=42)
        await asyncio.sleep(0)  # let the scheduled deliveries run

    outside, inside = _drain(queue)
    assert outside["event"] == "outside"
    assert outside["tool"] is None
    assert inside["event"] == "inside"
    assert inside["tool"] == "generate_user_stories"
    assert inside["value"] == 42


@pytest.mark.asyncio
async def test_subscription_stops_receiving_after_exit() -> None:
    with tracing.subscription() as queue:
        pass
    tracing.emit("late")
    await asyncio.sleep(0)
    assert queue.empty()


@pytest.mark.asyncio
async def test_emit_from_worker_thread_is_delivered() -> None:
    with tracing.subscription() as queue:
        thread = threading.Thread(target=tracing.emit, args=("from_thread",))
        thread.start()
        thread.join()
        event = await asyncio.wait_for(queue.get(), timeout=1)

    assert event["event"] == "from_thread"


@pytest.mark.asyncio
async def test_llm_call_emits_start_and_end_with_extra_fields() -> None:
    with tracing.subscription() as queue:
        with tracing.llm_call("gpt-test", "text") as call:
            call.update(input_tokens=10, output_tokens=3)
        await asyncio.sleep(0)

    start, end = _drain(queue)
    assert start["event"] == "llm_start"
    assert end["event"] == "llm_end"
    assert start["call_id"] == end["call_id"]
    assert end["model"] == "gpt-test"
    assert end["ok"] is True
    assert end["input_tokens"] == 10
    assert end["output_tokens"] == 3


@pytest.mark.asyncio
async def test_llm_call_marks_failures() -> None:
    with tracing.subscription() as queue:
        with pytest.raises(RuntimeError):
            with tracing.llm_call("gpt-test", "text"):
                raise RuntimeError("provider down")
        await asyncio.sleep(0)

    _, end = _drain(queue)
    assert end["ok"] is False


def test_describe() -> None:
    assert tracing.describe("abc") == "3 chars"
    assert tracing.describe([1, 2]) == "2 items"
    assert tracing.describe(3.5) == "float"
