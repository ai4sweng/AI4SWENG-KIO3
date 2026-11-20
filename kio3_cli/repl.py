"""The prompt: type a request, watch KIO3 process it live, browse the outputs."""

import asyncio
import json
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from rich.console import Console, RenderableType
from rich.live import Live
from rich.padding import Padding
from rich.table import Table
from rich.text import Text

from kio3_cli import views
from kio3_cli.backend import (
    PROPOSAL_SUFFIX,
    Backend,
    Kio3Error,
    LiveBackend,
    RecordedStep,
    ReplayBackend,
)
from kio3_cli.keys import KeyReader
from kio3_cli.state import RunState

TITLE = "KIO3"

# /patience presets: how many questions the user is willing to answer
PATIENCE_PRESETS = {"low": 0, "medium": 2, "high": 5}
MAX_PATIENCE = 5

# keys that accept the plan on the confirmation screen (clickers send → / PgDn)
RUN_KEYS = ("enter", "right", "pgdn", "y")

COMMANDS = [
    (
        "<request>",
        "the planner proposes a plan, you confirm it, then watch it run live",
    ),
    ("/mode [confirm|auto]", "confirm each plan before it runs (default), or not"),
    (
        "/patience [off|0-5|low|medium|high]",
        "enrich each request into a brief first, asking you at most N questions",
    ),
    ("/text", "attach an input text: paste it, then a line with only '.'"),
    ("/load FILE", "attach an input text from a file"),
    ("/stories FILE", "attach user stories: one per line, or a JSON list"),
    ("/clear", "detach the input text and the user stories"),
    ("/plan REQUEST", "only ask the planner which tools it would use (nothing runs)"),
    ("/tools", "what KIO3 can do, and how a request is handled"),
    ("/last", "browse the outputs of the last request again"),
    ("/save [FILE]", "save the last request, its plan and its outputs as JSON"),
    ("/help", "this list"),
    ("/quit", "stop KIO3 and exit (Ctrl-D works too)"),
]


def prompt_for(mode: str, patience: int | None = None) -> str:
    def esc(code: str) -> str:
        return f"\001\033[{code}m\002"  # \001 \002: invisible to readline

    flags = ([] if mode == "confirm" else ["auto"]) + (
        [] if patience is None else [f"patience {patience}"]
    )
    shown = f" {esc('2')}({', '.join(flags)}){esc('0')}" if flags else ""
    return f"{esc('1;36')}kio3{esc('0')}{shown} {esc('1;36')}›{esc('0')} "


def describe_inputs(payload: dict[str, Any], source: str = "") -> str:
    text = payload.get("text")
    if not text or text == payload["prompt"]:
        described = "text: the request itself"
    else:
        paragraphs = len([p for p in text.split("\n\n") if p.strip()])
        origin = f"{source}, " if source else ""
        described = (
            f"text: {origin}{paragraphs} paragraph{'s' * (paragraphs != 1)}, "
            f"{len(text)} characters"
        )
    stories = payload.get("user_stories") or []
    if stories:
        described += f" · user stories: {len(stories)}"
    return described


def parse_stories(raw: str, is_json: bool) -> list[dict[str, str]]:
    """User stories from a JSON list (strings or {id, text}) or one per line."""
    if is_json:
        data = json.loads(raw)
        if isinstance(data, dict):
            data = data.get("user_stories", [])
        items = [
            {"id": str(item.get("id", "")), "text": item["text"]}
            if isinstance(item, dict)
            else {"id": "", "text": str(item)}
            for item in data
        ]
    else:
        items = []
        for line in raw.splitlines():
            line = line.strip().lstrip("-*•").strip()
            if line[:1].isdigit() and ". " in line[:5]:  # "1. As a …"
                line = line.split(". ", 1)[1]
            if line:
                items.append({"id": "", "text": line})
    return [
        {"id": item["id"] or f"S{index}", "text": item["text"]}
        for index, item in enumerate(items, start=1)
    ]


@dataclass
class _Confirmation:
    started: float
    proposal: list[str] | None = None
    seconds: float = 0.0
    error: str | None = None
    off: set[int] = field(default_factory=set)


@dataclass
class _Pager:
    pages: list[tuple[str, list]]  # title, rendered lines
    index: int = 0
    offset: int = 0


class Repl:
    def __init__(
        self,
        console: Console,
        backend: Backend,
        runner: asyncio.Runner,
        replay_steps: list[RecordedStep] | None = None,
    ) -> None:
        self.console = console
        self.backend = backend
        self.runner = runner
        self.replay_steps = replay_steps  # None when live
        self.replay_ended = False
        self.tools: dict[str, Any] = {"tools": [], "planner_model": "?"}

        self.text: str | None = None
        self.text_source = ""
        self.stories: list[dict[str, str]] = []

        self.mode = "confirm"  # or "auto": run without confirming the plan
        self.patience: int | None = None  # None: no input prompt enrichment
        self.requests = 0
        self.steps = 0
        self.last: tuple[int, RunState, dict[str, Any]] | None = None
        self.view: Callable[[], RenderableType] = lambda: Text()
        self.flash: tuple[str, float] | None = None

    # ── sizes ────────────────────────────────────────────────────────────────

    @property
    def width(self) -> int:
        return self.console.size.width - 2

    @property
    def height(self) -> int:
        return self.console.size.height - 5

    @property
    def page_height(self) -> int:
        return self.console.size.height - 4  # header, rule, top padding, footer

    @property
    def prompt(self) -> str:
        return prompt_for(self.mode, self.patience)

    @property
    def features(self) -> dict[str, str]:
        return {t["name"]: t["feature"] for t in self.tools["tools"]}

    # ── start ────────────────────────────────────────────────────────────────

    async def connect(self) -> None:
        await self.backend.health()
        self.tools = await self.backend.tools()
        if isinstance(self.backend, LiveBackend):
            started = time.monotonic()
            await self.backend.plan(
                "Generate user stories from a short text.", "warmup"
            )
            self.check(
                "planner",
                f"{self.tools['planner_model']} ready in {time.monotonic() - started:.1f}s",
            )
        names = [t["name"] for t in self.tools["tools"] if t["name"] != "unknown_tool"]
        self.check(f"{len(names)} agent tools", "/tools lists them")

    def check(self, label: str, detail: str) -> None:
        self.console.print(
            Text("  ✓ ", style=views.OK)
            + Text(label.ljust(16), style="bold")
            + Text(detail, style=views.MUTED)
        )

    def welcome(self) -> None:
        self.console.print()
        if self.replay_steps is not None:
            self.console.print(
                Text(
                    f"Replaying a recorded session ({len(self.replay_steps)} steps): "
                    "press Enter to send the next one.",
                    style="bold",
                )
            )
        else:
            self.console.print(
                Text.assemble(
                    ("Type a request and press Enter, e.g. ", "bold"),
                    (
                        "Generate user stories for an app that lets people book gym classes",
                        views.ACCENT,
                    ),
                )
            )
            self.console.print(
                Text(
                    "The planner proposes a plan first: you confirm it (or switch "
                    "steps off), then it runs. /mode auto skips the confirmation.",
                    style=views.MUTED,
                )
            )
        self.console.print(
            Text("/help lists the commands · /quit or Ctrl-D exits", style=views.MUTED)
        )
        self.console.print()

    # ── the prompt ───────────────────────────────────────────────────────────

    def loop(self) -> None:
        while True:
            try:
                line = self.read().strip()
            except KeyboardInterrupt:
                self.console.print()
                continue
            except EOFError:
                self.console.print()
                return
            if not line:
                continue
            if line.startswith("/"):
                if not self.command(line):
                    return
            else:
                self.request(line)

    def read(self) -> str:
        if self.replay_steps == [] and not self.replay_ended:
            self.replay_ended = True
            self.console.print(
                Text("end of the recording · /quit to exit", style=views.MUTED)
            )
        if not self.replay_steps:
            return input(self.prompt)
        step = self.replay_steps[0]
        shown = step.prompt if step.call == "run" else f"/plan {step.prompt}"
        typed = input(f"{self.prompt}\001\033[2m\002{shown}\001\033[0m\002  ")
        if typed.strip():
            return typed  # a command typed by the presenter
        return shown

    def next_replay_step(self, call: str) -> RecordedStep | None:
        if self.replay_steps and self.replay_steps[0].call == call:
            return self.replay_steps.pop(0)
        return None

    def command(self, line: str) -> bool:
        """Runs a /command; False means exit."""
        name, _, arg = line[1:].partition(" ")
        arg = arg.strip()
        match name.lower():
            case "quit" | "exit" | "q":
                return False
            case "help" | "h" | "?":
                table = Table.grid(padding=(0, 3))
                table.add_column(style="bold", no_wrap=True)
                table.add_column(style=views.MUTED)
                for usage, what in COMMANDS:
                    table.add_row(usage, what)
                self.console.print(Padding(table, (0, 0, 1, 2)))
            case "text":
                self.read_text()
            case "load":
                self.load_text(arg)
            case "stories":
                self.load_stories(arg)
            case "clear":
                self.text, self.text_source, self.stories = None, "", []
                self.print_inputs()
            case "mode":
                self.set_mode(arg)
            case "patience":
                self.set_patience(arg)
            case "plan":
                self.plan(arg)
            case "tools":
                self.console.print(views.tools_view(self.tools))
            case "last":
                self.reopen()
            case "save":
                self.save(arg)
            case _:
                self.error(f"unknown command /{name} (see /help)")
        return True

    def set_mode(self, arg: str) -> None:
        if arg and arg not in ("confirm", "auto"):
            self.error("usage: /mode [confirm|auto]")
            return
        self.mode = arg or ("auto" if self.mode == "confirm" else "confirm")
        explained = {
            "confirm": "each plan is shown for confirmation before it runs",
            "auto": "requests run directly, without confirming the plan",
        }
        self.console.print(
            Text(f"mode · {self.mode}: {explained[self.mode]}", style=views.MUTED)
        )

    def set_patience(self, arg: str) -> None:
        value = arg.lower()
        if value in ("off", "none"):
            self.patience = None
        elif value in PATIENCE_PRESETS:
            self.patience = PATIENCE_PRESETS[value]
        elif value.isdigit() and int(value) <= MAX_PATIENCE:
            self.patience = int(value)
        elif value:
            self.error("usage: /patience [off|0-5|low|medium|high]")
            return
        if self.patience is None:
            explained = "off: requests go to the planner as they are"
        elif self.patience == 0:
            explained = "0: each request is enriched into a brief without questions"
        else:
            explained = (
                f"{self.patience}: each request is enriched into a brief, asking "
                f"you at most {self.patience} question{'s' * (self.patience != 1)}"
            )
        self.console.print(Text(f"patience · {explained}", style=views.MUTED))

    def error(self, message: str) -> None:
        self.console.print(Text(f"✗ {message}", style=views.BAD))

    def print_inputs(self) -> None:
        if self.replay_steps is not None:
            return  # a replay sends the recorded inputs
        payload: dict[str, Any] = {"prompt": "", "text": self.text}
        if self.stories:
            payload["user_stories"] = self.stories
        described = describe_inputs(payload, self.text_source)
        if not self.text and not self.stories:
            described += " (attach a text with /text or /load)"
        self.console.print(Text(f"input · {described}", style=views.MUTED))

    # ── inputs ───────────────────────────────────────────────────────────────

    def read_text(self) -> None:
        self.console.print(
            Text("Paste or type the text, then a line with only '.'", style=views.MUTED)
        )
        lines: list[str] = []
        while True:
            try:
                line = input()
            except (EOFError, KeyboardInterrupt):
                break
            if line.strip() == ".":
                break
            lines.append(line)
        self.text = "\n".join(lines).strip() or None
        self.text_source = "pasted" if self.text else ""
        self.print_inputs()

    def _read_file(self, arg: str) -> tuple[Path, str] | None:
        if not arg:
            self.error("give a file name")
            return None
        path = Path(arg.strip("'\"")).expanduser()
        try:
            return path, path.read_text(encoding="utf-8")
        except OSError as exc:
            self.error(f"cannot read {path}: {exc.strerror or exc}")
            return None

    def load_text(self, arg: str) -> None:
        loaded = self._read_file(arg)
        if loaded:
            path, content = loaded
            self.text, self.text_source = content.strip() or None, path.name
            self.print_inputs()

    def load_stories(self, arg: str) -> None:
        loaded = self._read_file(arg)
        if not loaded:
            return
        path, content = loaded
        try:
            self.stories = parse_stories(content, path.suffix.lower() == ".json")
        except (ValueError, KeyError, TypeError) as exc:
            self.error(f"cannot read user stories from {path.name}: {exc}")
            return
        for story in self.stories:
            self.console.print(
                Text.assemble((f"  {story['id']}  ", views.ACCENT), story["text"])
            )
        self.print_inputs()

    # ── requests ─────────────────────────────────────────────────────────────

    def request(self, prompt: str) -> None:
        recorded = self.next_replay_step("run")
        if self.replay_steps is not None and recorded is None:
            self.error("no more recorded requests: /quit to exit")
            return
        if recorded:
            payload, label, source = recorded.payload, recorded.label, ""
            proposal = recorded.proposal
            if (
                isinstance(self.backend, ReplayBackend)
                and self.backend.recorded("clarify", label)
                and self.clarify(recorded.prompt, label) is None
            ):
                return
        else:
            self.steps += 1
            payload = {"prompt": prompt, "text": self.text or prompt}
            if self.stories:
                payload["user_stories"] = self.stories
            label, source = f"step-{self.steps}", self.text_source
            proposal = label + PROPOSAL_SUFFIX if self.mode == "confirm" else None
            # input prompt enrichment, for a request that comes without a text
            if self.patience is not None and not self.text and not self.stories:
                brief = self.clarify(prompt, label)
                if brief is None:
                    return
                payload["text"], source = brief, "enriched brief"

        self.requests += 1
        number = self.requests
        state = RunState(prompt=payload["prompt"])
        inputs = describe_inputs(payload, source)
        try:
            if proposal:
                outcome = self.runner.run(
                    self.confirm_and_follow(
                        number, state, payload, label, inputs, proposal, bool(recorded)
                    )
                )
            else:
                outcome = self.runner.run(
                    self.watch(number, state, payload, label, inputs)
                )
        except KeyboardInterrupt:
            outcome = "interrupted"
        match outcome:
            case "ran":
                self.last = (number, state, payload)
                self.console.print(views.run_summary(number, state))
            case "nothing to run":
                self.console.print(
                    Text(f"■ #{number} no tool fits this request", style=views.MUTED)
                )
            case "cancelled":
                self.console.print(
                    Text(f"■ #{number} cancelled at the plan", style=views.MUTED)
                )
            case _:
                note = ": KIO3 may still finish it" if state.session_id else ""
                self.console.print(
                    Text(f"■ #{number} interrupted{note}", style=views.MUTED)
                )

    def clarify(self, prompt: str, label: str) -> str | None:
        """Input prompt enrichment: the gaps of the request against the brief
        template, the questions within the patience, then the enriched brief.
        None when it failed or the user cancelled it."""
        replayed: dict[str, str] | None = None
        if isinstance(self.backend, ReplayBackend):
            record = self.backend.recorded("brief", label)
            replayed = (record or {}).get("answers") or {}
        patience = self.patience or 0
        try:
            with self.console.status(
                "checking the request against the brief template…"
            ):
                clarification = self.runner.run(
                    self.backend.clarify(prompt, patience, label)
                )
        except Kio3Error as exc:
            self.error(str(exc))
            return None
        except KeyboardInterrupt:
            return None
        self.console.print(views.clarification_view(clarification, self.width))

        questions = [gap for gap in clarification["gaps"] if gap["action"] == "ask"]
        answers: dict[str, str] = {}
        for number, gap in enumerate(questions, start=1):
            self.console.print(views.question_line(number, len(questions), gap))
            if replayed is not None:
                answer = replayed.get(gap["id"], "")
                self.console.print(Text(f"     › {answer}", style=views.MUTED))
            else:
                try:
                    answer = input("     › ").strip()
                except (EOFError, KeyboardInterrupt):
                    self.console.print(Text("  cancelled", style=views.MUTED))
                    return None
            answers[gap["id"]] = answer

        try:
            brief = self.runner.run(self.backend.brief(clarification, answers, label))
        except Kio3Error as exc:
            self.error(str(exc))
            return None
        self.console.print(views.brief_view(brief))
        try:
            input("  Enter: plan with this brief · Ctrl-C: cancel ")
        except (EOFError, KeyboardInterrupt):
            self.console.print(Text("  cancelled", style=views.MUTED))
            return None
        return brief["brief"]

    def plan(self, prompt: str) -> None:
        recorded = self.next_replay_step("plan")
        if not prompt and not recorded:
            self.error("usage: /plan REQUEST")
            return
        if recorded:
            prompt, label = recorded.prompt, recorded.label
        else:
            self.steps += 1
            label = f"step-{self.steps}"
        try:
            with self.console.status("the planner is choosing tools…"):
                plan = self.runner.run(self.backend.plan(prompt, label))
        except Kio3Error as exc:
            self.error(str(exc))
            return
        except KeyboardInterrupt:
            return
        self.console.print(Padding(views.pipeline(plan, self.features), (0, 0, 0, 2)))

    def reopen(self) -> None:
        if not self.last or not self.last[1].response:
            self.error("no outputs yet")
            return
        number, state, _ = self.last
        pages = views.output_pages(state.response or {}, state, self.width)
        if not pages:
            self.error(f"request #{number} produced no output")
            return
        try:
            self.runner.run(self._browse_only(number, pages))
        except KeyboardInterrupt:
            pass

    def save(self, arg: str) -> None:
        if not self.last:
            self.error("nothing to save yet")
            return
        number, state, payload = self.last
        path = (
            Path(arg.strip("'\"")).expanduser()
            if arg
            else Path(f"kio3-request-{number}.json")
        )
        record = {
            "request": payload,
            "plan": state.plan,
            "response": state.response,
            "error": state.error,
        }
        try:
            path.write_text(json.dumps(record, indent=2, ensure_ascii=False) + "\n")
        except OSError as exc:
            self.error(f"cannot write {path}: {exc.strerror or exc}")
            return
        self.console.print(Text(f"saved to {path}", style=views.MUTED))

    # ── full-screen views ────────────────────────────────────────────────────

    def render(self) -> RenderableType:
        try:
            return self.view()
        except Exception as exc:  # never let a rendering bug kill the session
            return Text(f"rendering error: {exc!r}", style=views.BAD)

    async def _tick(self, live: Live) -> None:
        # render on the event loop thread: state is only touched from here
        while True:
            live.refresh()
            await asyncio.sleep(1 / 8)

    def _live(self) -> Live:
        return Live(
            console=self.console,
            screen=True,
            auto_refresh=False,
            get_renderable=self.render,
        )

    async def watch(
        self,
        number: int,
        state: RunState,
        payload: dict[str, Any],
        label: str,
        inputs: str,
    ) -> str:
        """Run the request as the planner plans it (POST /agent/)."""
        with KeyReader() as keys, self._live() as live:
            ticker = asyncio.create_task(self._tick(live))
            try:
                await self._follow(keys, number, state, payload, label, inputs)
                return "ran"
            finally:
                ticker.cancel()

    async def confirm_and_follow(
        self,
        number: int,
        state: RunState,
        payload: dict[str, Any],
        label: str,
        inputs: str,
        proposal_label: str,
        replayed: bool,
    ) -> str:
        """Human in the loop: show the proposed plan, let the user trim and
        confirm it, then run exactly that plan (POST /agent/execute)."""
        ui = _Confirmation(started=time.monotonic())
        model = self.tools["planner_model"]

        def planning() -> str:
            if ui.proposal is None:
                waited = time.monotonic() - ui.started
                return f"the planner ({model}) is choosing tools… {waited:4.1f}s"
            return f"{model} · {ui.seconds:.1f}s"

        def footer() -> Text:
            if ui.proposal is None and ui.error is None:
                return views.keys_hint(None, ("Ctrl-C", "back to the prompt"))
            if ui.error or ui.proposal == ["unknown_tool"]:
                return views.keys_hint(None, ("Enter", "back to the prompt"))
            hint = None
            if self.flash and time.monotonic() < self.flash[1]:
                hint = self.flash[0]
            if replayed:
                return views.keys_hint(
                    hint, ("Enter", "run the recorded choice"), ("n", "cancel")
                )
            kept = len(views.selected_plan(ui.proposal or [], ui.off))
            last = len(ui.proposal or [])
            return views.keys_hint(
                hint,
                ("Enter", f"run {kept} step{'s' * (kept != 1)}"),
                ("1" if last == 1 else f"1–{last}", "switch a step off/on"),
                ("n", "cancel"),
            )

        self.view = lambda: views.frame(
            TITLE,
            f"request #{number} · confirm the plan",
            views.confirm_view(
                payload["prompt"],
                inputs,
                self.tools,
                ui.proposal,
                ui.off,
                planning(),
                ui.error,
                self.width,
            ),
            footer(),
        )
        with KeyReader() as keys, self._live() as live:
            ticker = asyncio.create_task(self._tick(live))
            try:
                try:
                    ui.proposal = await self.backend.plan(
                        payload["prompt"], proposal_label
                    )
                except Kio3Error as exc:
                    ui.error = str(exc)
                ui.seconds = time.monotonic() - ui.started
                if replayed and ui.proposal:
                    confirmed = payload.get("plan") or []
                    ui.off = {
                        number
                        for number, tool in enumerate(ui.proposal, start=1)
                        if tool not in confirmed
                    }
                nothing_to_run = ui.error is not None or ui.proposal == ["unknown_tool"]

                while True:
                    key = await keys.get()
                    if key in ("n", "q", "esc"):
                        return "cancelled"
                    if nothing_to_run:
                        if key in RUN_KEYS:
                            return "cancelled" if ui.error else "nothing to run"
                        continue
                    if key.isdigit() and not replayed:
                        step = int(key)
                        if 1 <= step <= len(ui.proposal or []):
                            ui.off ^= {step}
                        continue
                    if key in RUN_KEYS:
                        plan = views.selected_plan(ui.proposal or [], ui.off)
                        if plan:
                            break
                        self.flash = (
                            "switch at least one step on",
                            time.monotonic() + 2,
                        )

                run_payload = payload if replayed else {**payload, "plan": plan}
                await self._follow(
                    keys, number, state, run_payload, label, inputs, "/agent/execute"
                )
                return "ran"
            finally:
                ticker.cancel()

    async def _follow(
        self,
        keys: KeyReader,
        number: int,
        state: RunState,
        payload: dict[str, Any],
        label: str,
        inputs: str,
        endpoint: str = "/agent/",
    ) -> None:
        """The live view of a running request, then its outputs."""
        pages: list[tuple[str, RenderableType]] = []

        def footer() -> Text:
            if not state.done:
                hint = None
                if self.flash and time.monotonic() < self.flash[1]:
                    hint = self.flash[0]
                return views.keys_hint(
                    hint or "running…", ("Ctrl-C", "stop following it")
                )
            if pages:
                return views.keys_hint(
                    None, ("Enter", "see the outputs"), ("q", "back to the prompt")
                )
            return views.keys_hint(None, ("Enter", "back to the prompt"))

        self.view = lambda: views.frame(
            TITLE,
            f"request #{number}" + ("" if state.done else " · running"),
            views.dashboard(state, inputs, self.height, self.width),
            footer(),
        )
        run = asyncio.create_task(
            self.backend.run(payload, label, state.apply, endpoint)
        )
        try:
            while not run.done():
                key = asyncio.create_task(keys.get())
                done, _ = await asyncio.wait(
                    {run, key}, return_when=asyncio.FIRST_COMPLETED
                )
                if key in done:
                    self.flash = (
                        "still running… the outputs appear when it completes",
                        time.monotonic() + 2,
                    )
                else:
                    key.cancel()
            try:
                state.finish(run.result())
            except Kio3Error as exc:
                state.finish(None, str(exc))
            if state.response:
                pages = views.output_pages(state.response, state, self.width)

            while True:
                key_name = await keys.get()
                if key_name in ("q", "esc"):
                    return
                if key_name in ("enter", "right", "space", "pgdn", "n"):
                    if pages:
                        await self._browse(keys, number, pages)
                    return
        finally:
            if not run.done():
                run.cancel()

    async def _browse_only(
        self, number: int, pages: list[tuple[str, RenderableType]]
    ) -> None:
        with KeyReader() as keys, self._live() as live:
            ticker = asyncio.create_task(self._tick(live))
            try:
                await self._browse(keys, number, pages)
            finally:
                ticker.cancel()

    async def _browse(
        self, keys: KeyReader, number: int, pages: list[tuple[str, RenderableType]]
    ) -> None:
        """One page per output, each scrollable."""
        pager = _Pager(
            [
                (title, views.render_lines(self.console, body, self.width))
                for title, body in pages
            ]
        )

        def view() -> RenderableType:
            title, lines = pager.pages[pager.index]
            height = self.page_height
            scrolls = len(lines) > height
            last_page = pager.index + 1 == len(pager.pages)
            actions: list[tuple[str, str]] = []
            if scrolls:
                actions.append(("↑ ↓ PgUp PgDn", "scroll"))
            if len(pager.pages) > 1:
                actions.append(("← →", "pages"))
            actions.append(
                ("Enter", "back to the prompt" if last_page else "next page")
            )
            if not last_page:
                actions.append(("q", "back to the prompt"))
            hint = (
                f"lines {pager.offset + 1}–{min(pager.offset + height, len(lines))} of {len(lines)}"
                if scrolls
                else None
            )
            return views.frame(
                TITLE,
                f"request #{number} · {pager.index + 1}/{len(pager.pages)} {title}",
                views.Scrolled(lines, pager.offset, height),
                views.keys_hint(hint, *actions),
            )

        self.view = view
        while True:
            key = await keys.get()
            lines = pager.pages[pager.index][1]
            height = self.page_height
            bottom = max(0, len(lines) - height)
            has_next = pager.index + 1 < len(pager.pages)
            match key:
                case "q" | "esc":
                    return
                case "down":
                    pager.offset = min(pager.offset + 1, bottom)
                case "up":
                    pager.offset = max(pager.offset - 1, 0)
                case "pgdn" | "space":  # clickers: scroll, then turn the page
                    if pager.offset < bottom:
                        pager.offset = min(pager.offset + height - 1, bottom)
                    elif has_next:
                        pager.index, pager.offset = pager.index + 1, 0
                case "pgup":
                    if pager.offset > 0:
                        pager.offset = max(pager.offset - height + 1, 0)
                    elif pager.index > 0:
                        pager.index, pager.offset = pager.index - 1, 0
                case "home":
                    pager.offset = 0
                case "end":
                    pager.offset = bottom
                case "right" | "n":
                    if has_next:
                        pager.index, pager.offset = pager.index + 1, 0
                case "left" | "b":
                    if pager.index > 0:
                        pager.index, pager.offset = pager.index - 1, 0
                case "enter":
                    if not has_next:
                        return
                    pager.index, pager.offset = pager.index + 1, 0
