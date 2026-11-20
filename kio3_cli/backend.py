"""Talks to KIO3 (live) or replays a recorded session (offline).

Every live call is appended to a JSONL recording, with the trace events and
their timing. Replaying that file reproduces the same screens without network,
server or LLM: the fallback for a venue without connectivity.
"""

import asyncio
import json
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol, TextIO

import httpx

EventCallback = Callable[[dict[str, Any]], None]

# the label of a proposed plan is the label of its confirmed run + this suffix
PROPOSAL_SUFFIX = "-proposal"


class Kio3Error(Exception):
    """A failure to show on screen (not a crash)."""


class Backend(Protocol):
    description: str

    async def health(self) -> dict[str, Any]: ...
    async def tools(self) -> dict[str, Any]: ...
    async def plan(self, prompt: str, label: str) -> list[str]: ...
    async def clarify(
        self, prompt: str, patience: int, label: str
    ) -> dict[str, Any]: ...
    async def brief(
        self, clarification: dict[str, Any], answers: dict[str, str], label: str
    ) -> dict[str, Any]: ...
    async def run(
        self,
        payload: dict[str, Any],
        label: str,
        on_event: EventCallback,
        endpoint: str = "/agent/",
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
            raise Kio3Error(f"KIO3 is not reachable at {self.base_url} ({exc})")
        if response.status_code == 404 and path.startswith("/agent/"):
            raise Kio3Error(
                "The trace endpoints are off: start KIO3 with DEMO_TRACE=true"
            )
        if response.status_code != 200:
            raise Kio3Error(f"GET {path} → {_explain(response)}")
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
            raise Kio3Error(f"KIO3 is not reachable at {self.base_url} ({exc})")
        if response.status_code != 200:
            raise Kio3Error(f"/agent/plan → {_explain(response)}")
        plan: list[str] = response.json()
        self._record(
            call="plan",
            label=label,
            prompt=prompt,
            result=plan,
            seconds=round(time.monotonic() - started, 3),
        )
        return plan

    async def _post_data(self, path: str, payload: dict[str, Any]) -> Any:
        try:
            response = await self.client.post(path, json={"payload": payload})
        except httpx.TransportError as exc:
            raise Kio3Error(f"KIO3 is not reachable at {self.base_url} ({exc})")
        if response.status_code != 200:
            raise Kio3Error(f"{path} → {_explain(response)}")
        return response.json()["data"]

    async def clarify(self, prompt: str, patience: int, label: str) -> dict[str, Any]:
        started = time.monotonic()
        data = await self._post_data(
            "/clarification/", {"prompt": prompt, "patience": patience}
        )
        self._record(
            call="clarify",
            label=label,
            prompt=prompt,
            result=data,
            seconds=round(time.monotonic() - started, 3),
        )
        return data

    async def brief(
        self, clarification: dict[str, Any], answers: dict[str, str], label: str
    ) -> dict[str, Any]:
        data = await self._post_data(
            "/clarification/brief",
            {"clarification": clarification, "answers": answers},
        )
        self._record(call="brief", label=label, answers=answers, result=data)
        return data

    async def run(
        self,
        payload: dict[str, Any],
        label: str,
        on_event: EventCallback,
        endpoint: str = "/agent/",
    ) -> dict[str, Any]:
        started = time.monotonic()
        events: list[dict[str, Any]] = []
        run_ended = asyncio.Event()
        own_run: str | None = None

        def handle(event: dict[str, Any]) -> None:
            nonlocal own_run
            # the first run to start after subscribing is ours: an earlier request
            # that was abandoned may still be running and emitting events
            if own_run is None:
                if event.get("event") != "run_start":
                    return
                own_run = event.get("run")
            elif event.get("run") != own_run:
                return
            events.append({"dt": round(time.monotonic() - started, 3), "e": event})
            on_event(event)
            if event.get("event") == "run_end":
                run_ended.set()

        try:
            async with self.client.stream("GET", "/agent/trace") as stream:
                if stream.status_code == 404:
                    raise Kio3Error(
                        "The trace endpoints are off: start KIO3 with DEMO_TRACE=true"
                    )
                lines = stream.aiter_lines()
                async for line in lines:  # subscribed once the server says so
                    if line.startswith(": connected"):
                        break

                reader = asyncio.create_task(_read_events(lines, handle))
                try:
                    response = await self.client.post(
                        endpoint, json={"payload": payload}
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
            raise Kio3Error(f"KIO3 is not reachable at {self.base_url} ({exc})")

        seconds = round(time.monotonic() - started, 3)
        if response.status_code != 200:
            self._record(
                call="run",
                label=label,
                endpoint=endpoint,
                payload=payload,
                events=events,
                error=_explain(response),
                seconds=seconds,
            )
            raise Kio3Error(f"{endpoint} → {_explain(response)}")

        data: dict[str, Any] = response.json()["data"]
        self._record(
            call="run",
            label=label,
            endpoint=endpoint,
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


@dataclass(frozen=True)
class RecordedStep:
    """One request or plan the user made during a recorded session."""

    call: str  # "run" | "plan"
    label: str
    prompt: str
    payload: dict[str, Any]
    proposal: str | None = None  # label of the plan the user confirmed, if any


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

    def steps(self) -> list[RecordedStep]:
        """The recorded requests and plans, in the order they were made.

        A proposed plan and the run of its confirmed version form one step.
        """
        labels = {record.get("label") for record in self.records}
        steps: list[RecordedStep] = []
        for record in self.records:
            label = record.get("label", "")
            if record["call"] not in ("run", "plan") or label == "warmup":
                continue
            if record["call"] == "plan" and label.endswith(PROPOSAL_SUFFIX):
                continue  # replayed together with its confirmed run
            payload = record.get("payload") or {"prompt": record.get("prompt", "")}
            proposal = label + PROPOSAL_SUFFIX
            steps.append(
                RecordedStep(
                    record["call"],
                    label,
                    payload["prompt"],
                    payload,
                    proposal
                    if record["call"] == "run" and proposal in labels
                    else None,
                )
            )
        return steps

    def _take(self, call: str, label: str | None = None) -> dict[str, Any]:
        for index, record in enumerate(self.records):
            if record["call"] == call and (
                label is None or record.get("label") == label
            ):
                return self.records.pop(index)
        raise Kio3Error(f"The recording has no '{call}' call labelled '{label}'")

    async def health(self) -> dict[str, Any]:
        return self._take("health")["result"]

    async def tools(self) -> dict[str, Any]:
        return self._take("tools")["result"]

    async def plan(self, prompt: str, label: str) -> list[str]:
        record = self._take("plan", label)
        await asyncio.sleep(record.get("seconds", 1.0) / self.speed)
        return record["result"]

    def recorded(self, call: str, label: str) -> dict[str, Any] | None:
        """The record of a call, without consuming it."""
        return next(
            (r for r in self.records if r["call"] == call and r.get("label") == label),
            None,
        )

    async def clarify(self, prompt: str, patience: int, label: str) -> dict[str, Any]:
        record = self._take("clarify", label)
        await asyncio.sleep(record.get("seconds", 1.0) / self.speed)
        return record["result"]

    async def brief(
        self, clarification: dict[str, Any], answers: dict[str, str], label: str
    ) -> dict[str, Any]:
        return self._take("brief", label)["result"]

    async def run(
        self,
        payload: dict[str, Any],
        label: str,
        on_event: EventCallback,
        endpoint: str = "/agent/",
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
            endpoint = record.get("endpoint", endpoint)
            raise Kio3Error(
                f"{endpoint} failed during the recording: {record['error']}"
            )
        return record["result"]

    async def close(self) -> None:
        pass
