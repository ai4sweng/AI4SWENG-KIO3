"""Talks to KIO3 (live) or replays a recorded show (offline).

Every live call is appended to a JSONL recording, labelled by scene, with the
trace events and their timing. Replaying that file reproduces the same screens
without network, server or LLM: the fallback for a venue without connectivity.
"""

import asyncio
import json
import time
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any, Protocol, TextIO

import httpx

EventCallback = Callable[[dict[str, Any]], None]

RECORDINGS_DIR = Path(__file__).parent / "recordings"


class DemoError(Exception):
    """A failure to show on screen (not a crash)."""


class Backend(Protocol):
    description: str

    async def health(self) -> dict[str, Any]: ...
    async def tools(self) -> dict[str, Any]: ...
    async def plan(self, prompt: str, label: str) -> list[str]: ...
    async def run(
        self, payload: dict[str, Any], label: str, on_event: EventCallback
    ) -> dict[str, Any]: ...
    async def close(self) -> None: ...


class Recorder:
    def __init__(self, path: Path) -> None:
        self.path = path
        self._file: TextIO | None = None  # created on the first record

    def write(self, record: dict[str, Any]) -> None:
        if self._file is None:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self._file = self.path.open("a", encoding="utf-8")
        self._file.write(json.dumps(record, default=str) + "\n")
        self._file.flush()

    @property
    def written(self) -> bool:
        return self._file is not None

    def close(self) -> None:
        if self._file is not None:
            self._file.close()


def new_recording_path() -> Path:
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    return RECORDINGS_DIR / f"show-{stamp}.jsonl"


class LiveBackend:
    def __init__(self, base_url: str, recorder: Recorder | None) -> None:
        self.base_url = base_url
        self.description = f"live · {base_url}"
        self.recorder = recorder
        self.client = httpx.AsyncClient(
            base_url=base_url,
            timeout=httpx.Timeout(10.0, read=600.0),
        )

    def _record(self, **record: Any) -> None:
        if self.recorder:
            self.recorder.write(record)

    async def _get_data(self, path: str) -> Any:
        try:
            response = await self.client.get(path)
        except httpx.TransportError as exc:
            raise DemoError(f"KIO3 is not reachable at {self.base_url} ({exc})")
        if response.status_code == 404 and path.startswith("/agent/"):
            raise DemoError(
                "The trace endpoints are off: start KIO3 with DEMO_TRACE=true"
            )
        if response.status_code != 200:
            raise DemoError(f"GET {path} → {_explain(response)}")
        return response.json()

    async def health(self) -> dict[str, Any]:
        data = await self._get_data("/health/")
        self._record(call="health", result=data)
        return data

    async def tools(self) -> dict[str, Any]:
        data = (await self._get_data("/agent/tools"))["data"]
        self._record(call="tools", result=data)
        return data

    async def plan(self, prompt: str, label: str) -> list[str]:
        started = time.monotonic()
        try:
            response = await self.client.post(
                "/agent/plan", json={"payload": {"prompt": prompt}}
            )
        except httpx.TransportError as exc:
            raise DemoError(f"KIO3 is not reachable at {self.base_url} ({exc})")
        if response.status_code != 200:
            raise DemoError(f"/agent/plan → {_explain(response)}")
        plan: list[str] = response.json()
        self._record(
            call="plan",
            label=label,
            prompt=prompt,
            result=plan,
            seconds=round(time.monotonic() - started, 3),
        )
        return plan

    async def run(
        self, payload: dict[str, Any], label: str, on_event: EventCallback
    ) -> dict[str, Any]:
        started = time.monotonic()
        events: list[dict[str, Any]] = []
        run_ended = asyncio.Event()

        def handle(event: dict[str, Any]) -> None:
            events.append({"dt": round(time.monotonic() - started, 3), "e": event})
            on_event(event)
            if event.get("event") == "run_end":
                run_ended.set()

        try:
            async with self.client.stream("GET", "/agent/trace") as stream:
                if stream.status_code == 404:
                    raise DemoError(
                        "The trace endpoints are off: start KIO3 with DEMO_TRACE=true"
                    )
                lines = stream.aiter_lines()
                async for line in lines:  # subscribed once the server says so
                    if line.startswith(": connected"):
                        break

                reader = asyncio.create_task(_read_events(lines, handle))
                try:
                    response = await self.client.post(
                        "/agent/", json={"payload": payload}
                    )
                    if response.status_code == 200:
                        # trailing events may still be in flight on the stream
                        try:
                            await asyncio.wait_for(run_ended.wait(), timeout=3)
                        except TimeoutError:
                            pass
                finally:
                    reader.cancel()
        except httpx.TransportError as exc:
            raise DemoError(f"KIO3 is not reachable at {self.base_url} ({exc})")

        seconds = round(time.monotonic() - started, 3)
        if response.status_code != 200:
            self._record(
                call="run",
                label=label,
                payload=payload,
                events=events,
                error=_explain(response),
                seconds=seconds,
            )
            raise DemoError(f"/agent/ → {_explain(response)}")

        data: dict[str, Any] = response.json()["data"]
        self._record(
            call="run",
            label=label,
            payload=payload,
            events=events,
            result=data,
            seconds=seconds,
        )
        return data

    async def close(self) -> None:
        await self.client.aclose()
        if self.recorder:
            self.recorder.close()


def _explain(response: httpx.Response) -> str:
    """One readable line from a KIO3 error envelope (never a stack trace)."""
    try:
        body = response.json()
    except ValueError:
        return f"{response.status_code}: {response.text[:300]}"
    text = f"{response.status_code} {body.get('type', '')}: {body.get('message', '')}"
    stacktrace = (body.get("details") or {}).get("stacktrace") or []
    lines = [line.strip() for chunk in stacktrace for line in str(chunk).splitlines()]
    cause = next((line for line in reversed(lines) if line), None)
    return f"{text}\n{cause}" if cause else text


async def _read_events(lines: Any, handle: Callable[[dict[str, Any]], None]) -> None:
    async for line in lines:
        if line.startswith("data: "):
            handle(json.loads(line.removeprefix("data: ")))


class ReplayBackend:
    """Serves the calls of a recording, replaying trace events on their timing."""

    def __init__(self, path: Path, speed: float) -> None:
        self.description = f"replay · {path.name}"
        self.speed = speed
        self.records: list[dict[str, Any]] = [
            json.loads(line)
            for line in path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]

    def _take(self, call: str, label: str | None = None) -> dict[str, Any]:
        for index, record in enumerate(self.records):
            if record["call"] == call and (
                label is None or record.get("label") == label
            ):
                return self.records.pop(index)
        raise DemoError(f"The recording has no '{call}' call for scene '{label}'")

    def recorded_prompts(self, call: str, label: str) -> list[str]:
        return [
            r["prompt"] if call == "plan" else r["payload"]["prompt"]
            for r in self.records
            if r["call"] == call and r.get("label") == label
        ]

    async def health(self) -> dict[str, Any]:
        return self._take("health")["result"]

    async def tools(self) -> dict[str, Any]:
        return self._take("tools")["result"]

    async def plan(self, prompt: str, label: str) -> list[str]:
        record = self._take("plan", label)
        await asyncio.sleep(record.get("seconds", 1.0) / self.speed)
        return record["result"]

    async def run(
        self, payload: dict[str, Any], label: str, on_event: EventCallback
    ) -> dict[str, Any]:
        record = self._take("run", label)
        started = time.monotonic()
        for item in record["events"]:
            delay = item["dt"] / self.speed - (time.monotonic() - started)
            if delay > 0:
                await asyncio.sleep(delay)
            on_event(item["e"])
        remaining = record["seconds"] / self.speed - (time.monotonic() - started)
        if remaining > 0:
            await asyncio.sleep(remaining)
        if "error" in record:
            raise DemoError(f"/agent/ failed during the recording: {record['error']}")
        return record["result"]

    async def close(self) -> None:
        pass
