"""Folds the server's trace events into the state the dashboard renders."""

import time
from dataclasses import dataclass, field
from typing import Any


@dataclass
class Step:
    tool: str
    status: str = "pending"  # pending | running | done
    started: float | None = None
    seconds: float | None = None
    llm_calls: int = 0
    reads: list[str] = field(default_factory=list)
    writes: list[str] = field(default_factory=list)
    result: Any = None

    def elapsed(self) -> float | None:
        if self.seconds is not None:
            return self.seconds
        if self.started is not None:
            return time.monotonic() - self.started
        return None


@dataclass
class SessionEntry:
    summary: str
    writer: str | None
    updated: float


@dataclass
class RunState:
    prompt: str
    started: float = field(default_factory=time.monotonic)
    finished: float | None = None
    error: str | None = None

    session_id: str | None = None
    planner_model: str | None = None
    planning_started: float | None = None
    plan: list[str] | None = None
    plan_seconds: float | None = None
    plan_tokens: tuple[int, int] | None = None
    plan_confirmed: bool = False  # run as confirmed by the user (POST /agent/execute)
    steps: list[Step] = field(default_factory=list)

    session: dict[str, SessionEntry] = field(default_factory=dict)

    llm_started: int = 0
    llm_done: int = 0
    llm_failed: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    llm_models: set[str] = field(default_factory=set)

    eval_chunks: list[str] = field(default_factory=list)
    eval_stories: list[Any] = field(default_factory=list)
    eval_matrix: dict[tuple[int, int], bool] = field(default_factory=dict)
    eval_qus: dict[int, dict[str, bool]] = field(default_factory=dict)

    nfr_rationale: str | None = None
    last_result: tuple[str, Any] | None = None
    response: dict[str, Any] | None = None

    # ── derived ──────────────────────────────────────────────────────────────

    @property
    def done(self) -> bool:
        return self.finished is not None

    @property
    def elapsed(self) -> float:
        return (self.finished or time.monotonic()) - self.started

    @property
    def llm_in_flight(self) -> int:
        return self.llm_started - self.llm_done

    @property
    def current(self) -> Step | None:
        return next((s for s in self.steps if s.status == "running"), None)

    def step_for(self, tool: str | None, status: str) -> Step | None:
        return next(
            (s for s in self.steps if s.tool == tool and s.status == status), None
        )

    # ── event folding ────────────────────────────────────────────────────────

    def apply(self, event: dict[str, Any]) -> None:
        name = event.get("event")
        tool = event.get("tool")
        now = time.monotonic()

        match name:
            case "run_start":
                self.session_id = event.get("session_id")
            case "plan_start":
                self.planner_model = event.get("model")
                self.planning_started = now
            case "plan_end":
                self.plan = list(event.get("plan") or [])
                self.plan_confirmed = bool(event.get("confirmed"))
                self.plan_seconds = event.get("seconds")
                self.plan_tokens = (
                    event.get("input_tokens") or 0,
                    event.get("output_tokens") or 0,
                )
                self.steps = [Step(tool=t) for t in self.plan]
            case "tool_start":
                step = self.step_for(tool, "pending")
                if step:
                    step.status, step.started = "running", now
            case "tool_end":
                step = self.step_for(tool, "running")
                if step:
                    step.status = "done"
                    step.seconds = event.get("seconds")
                    step.result = event.get("result")
                if event.get("result") is not None and tool:
                    self.last_result = (tool, event["result"])
            case "session_write":
                key = event["key"]
                self.session[key] = SessionEntry(event.get("summary", ""), tool, now)
                step = self.step_for(tool, "running")
                if step and key not in step.writes:
                    step.writes.append(key)
            case "session_read":
                step = self.step_for(tool, "running")
                if step and event["key"] not in step.reads:
                    step.reads.append(event["key"])
            case "llm_start":
                self.llm_started += 1
                self.llm_models.add(event.get("model", "?"))
                step = self.step_for(tool, "running")
                if step:
                    step.llm_calls += 1
            case "llm_end":
                self.llm_done += 1
                if not event.get("ok", True):
                    self.llm_failed += 1
                self.input_tokens += event.get("input_tokens") or 0
                self.output_tokens += event.get("output_tokens") or 0
            case "eval_grid":
                self.eval_chunks = list(event.get("chunks") or [])
                self.eval_stories = list(event.get("stories") or [])
                self.eval_matrix.clear()
                self.eval_qus.clear()
            case "eval_pair":
                self.eval_matrix[(event["chunk"], event["story"])] = bool(
                    event["match"]
                )
            case "eval_qus":
                self.eval_qus[event["story"]] = dict(event.get("result") or {})
            case "nfr_rationale":
                self.nfr_rationale = event.get("rationale")
            case "run_end":
                pass

    def finish(self, response: dict[str, Any] | None, error: str | None = None) -> None:
        self.response = response
        self.error = error
        self.finished = time.monotonic()
        for step in self.steps:
            if step.status == "running":
                step.status = "failed" if error else "done"
