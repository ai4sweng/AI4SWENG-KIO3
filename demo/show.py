"""The show: preflight checks, then presenter-paced slides over live (or replayed) runs."""

import asyncio
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from rich.console import Console, Group, RenderableType
from rich.live import Live
from rich.text import Text

from demo import views
from demo.backend import Backend, DemoError, LiveBackend, ReplayBackend
from demo.examples import Example, Showcase
from demo.keys import BACK, NEXT, QUIT, KeyReader
from demo.state import RunState

MIN_WIDTH, MIN_HEIGHT = 100, 30

START_HINT = """\
Start KIO3 with tracing enabled (from the repository root):
  docker compose -f docker/docker-compose.yml up -d postgres-db
  uv run alembic upgrade head
  DEMO_TRACE=true uv run fastapi run main.py
or play the recorded show offline:
  uv run python -m demo --replay"""

# response field → output slide name, in the order they are shown
OUTPUTS = [
    ("user_stories", "User stories"),
    ("acceptance_criteria", "Acceptance criteria"),
    ("evaluation", "Quality evaluation"),
    ("requirements", "Functional requirements"),
    ("nf_requirements", "Performance requirements"),
]


@dataclass
class Slide:
    section: str
    name: str
    view: Callable[[], RenderableType]
    enter: Callable[[], None] | None = None
    blocking: Callable[[], bool] | None = None
    block_hint: str = "the request is still running"
    interactive: Callable[[], Any] | None = None
    skip: Callable[[], bool] | None = None

    def skipped(self) -> bool:
        return bool(self.skip and self.skip())


class Show:
    def __init__(
        self,
        console: Console,
        backend: Backend,
        showcase: Showcase,
        keys: KeyReader,
        *,
        auto: float | None,
        audience: bool,
    ) -> None:
        self.console = console
        self.backend = backend
        self.showcase = showcase
        self.keys = keys
        self.auto = auto
        self.audience_enabled = audience
        self.replay = isinstance(backend, ReplayBackend)

        self.health: dict[str, Any] = {}
        self.tools: dict[str, Any] = {"tools": [], "planner_model": "?"}
        self.runs: dict[str, RunState] = {}
        self.tasks: set[asyncio.Task[None]] = set()
        self.entered: set[int] = set()
        self.index = 0
        self.slides: list[Slide] = []
        self.flash: tuple[str, float] | None = None

        self.audience_buffer = ""
        self.audience_typing = False
        self.audience_history: list[tuple[str, list[str] | None, float]] = []

    # ── helpers ──────────────────────────────────────────────────────────────

    @property
    def height(self) -> int:
        return self.console.size.height - 5

    @property
    def width(self) -> int:
        return self.console.size.width - 2

    @property
    def features(self) -> dict[str, str]:
        return {t["name"]: t["feature"] for t in self.tools["tools"]}

    def run_state(self, label: str) -> RunState:
        return self.runs.get(label) or RunState(prompt="")

    def start_run(self, label: str, payload: dict[str, Any]) -> None:
        state = RunState(prompt=payload["prompt"])
        self.runs[label] = state

        async def go() -> None:
            try:
                state.finish(await self.backend.run(payload, label, state.apply))
            except DemoError as exc:
                state.finish(None, str(exc))
            except Exception as exc:  # keep the show on screen whatever happens
                state.finish(None, f"{type(exc).__name__}: {exc}")

        task = asyncio.create_task(go())
        self.tasks.add(task)
        task.add_done_callback(self.tasks.discard)

    def output(
        self, label: str, render: Callable[[dict[str, Any]], RenderableType]
    ) -> RenderableType:
        state = self.run_state(label)
        if state.error:
            return Group(views.error_panel(state.error))  # no full-height stretch
        if not state.done or state.response is None:
            return views.waiting(state, self.height, self.width)
        return render(state.response)

    def render_output(self, field: str, label: str) -> RenderableType:
        h, w = self.height, self.width
        state = self.run_state(label)
        match field:
            case "user_stories":
                return self.output(label, lambda d: views.stories_view(d, h, w))
            case "acceptance_criteria":
                return self.output(label, lambda d: views.acceptance_view(d, h, w))
            case "evaluation":
                return self.output(label, lambda d: views.evaluation_view(d, state, w))
            case "requirements":
                return self.output(label, lambda d: views.requirement_view(d, h, w))
            case _:
                return self.output(
                    label, lambda d: views.nfr_view(d, state.nfr_rationale, h, w)
                )

    # ── slides ───────────────────────────────────────────────────────────────

    def example_slides(self, number: int, example: Example) -> list[Slide]:
        label = f"example-{number}"
        section = f"Example {number}/{len(self.showcase.examples)}"
        run = lambda: self.run_state(label)  # noqa: E731

        def no_output(field: str) -> Callable[[], bool]:
            # decided once the request is over: no slide for empty outputs
            return lambda: run().done and not (run().response or {}).get(field)

        slides = [
            Slide(
                section, example.title, lambda: views.request_view(example, self.height)
            ),
            Slide(
                section,
                "Running",
                lambda: views.dashboard(run(), self.height, self.width),
                enter=lambda: self.start_run(label, example.payload),
                blocking=lambda: not run().done,
                block_hint="running… the output is shown when it completes",
            ),
        ]
        for field, name in OUTPUTS:
            slides.append(
                Slide(
                    section,
                    f"Output · {name}",
                    lambda field=field: self.render_output(field, label),
                    skip=no_output(field),
                )
            )
        return slides

    def build_slides(self) -> list[Slide]:
        slides = [
            Slide(
                "Intro",
                "What POST /agent/ can do",
                lambda: views.toolbox(
                    self.health, self.tools, self.backend.description, self.height
                ),
            ),
            Slide(
                "Intro",
                "How a request is handled",
                lambda: views.how_it_works(self.tools, self.height, self.width),
            ),
        ]
        for number, example in enumerate(self.showcase.examples, start=1):
            slides += self.example_slides(number, example)

        if self.audience_enabled and (
            not self.replay or self.backend.recorded_prompts("plan", "audience")  # type: ignore[attr-defined]
        ):
            slides.append(
                Slide(
                    "Try it",
                    "Ask the planner",
                    lambda: views.audience_view(
                        self.audience_buffer,
                        self.audience_typing,
                        self.showcase.audience_examples,
                        self.audience_history,
                        self.features,
                    ),
                    interactive=self.audience,
                )
            )
        slides.append(
            Slide(
                "Wrap-up",
                "Summary",
                lambda: views.closing_view(list(self.runs.values())),
            )
        )
        return slides

    def neighbour(self, index: int, step: int) -> int | None:
        """The next slide in direction ``step`` that is not skipped."""
        index += step
        while 0 <= index < len(self.slides):
            if not self.slides[index].skipped():
                return index
            index += step
        return None

    # ── rendering ────────────────────────────────────────────────────────────

    def render(self) -> RenderableType:
        slide = self.slides[self.index]
        try:
            body = slide.view()
        except Exception as exc:  # never let a rendering bug kill the show
            body = Text(f"rendering error: {exc!r}", style=views.BAD)

        hint = None
        if self.flash and time.monotonic() < self.flash[1]:
            hint = self.flash[0]
        elif slide.blocking and slide.blocking():
            hint = slide.block_hint
        after = self.neighbour(self.index, 1)
        next_name = None
        if after is not None:
            upcoming = self.slides[after]
            same_section = upcoming.section == slide.section
            next_name = (
                upcoming.name
                if same_section
                else f"{upcoming.section} · {upcoming.name}"
            )
        return views.frame(
            self.showcase.title,
            f"{slide.section} · {slide.name}",
            "replay" if self.replay else "live",  # details are in the preflight
            body,
            views.footer(
                next_name,
                hint,
                typing=self.audience_typing and slide.interactive is not None,
            ),
        )

    async def _tick(self, live: Live) -> None:
        # render on the event loop thread: state is only touched from here
        while True:
            live.refresh()
            await asyncio.sleep(1 / 8)

    # ── input ────────────────────────────────────────────────────────────────

    async def next_action(self, slide: Slide) -> str:
        deadline = time.monotonic() + self.auto if self.auto is not None else None
        while True:
            try:
                key = await asyncio.wait_for(self.keys.get(), timeout=0.5)
            except TimeoutError:
                if deadline is not None and time.monotonic() >= deadline:
                    if not (slide.blocking and slide.blocking()):
                        return "next"
                continue
            if key in NEXT:
                if slide.blocking and slide.blocking():
                    self.flash = (slide.block_hint, time.monotonic() + 2)
                    continue
                return "next"
            if key in BACK:
                return "back"
            if key in QUIT:
                return "quit"

    async def audience(self) -> None:
        if self.replay:
            await self._audience_scripted(
                self.backend.recorded_prompts("plan", "audience")  # type: ignore[attr-defined]
            )
            return
        if self.auto is not None:  # unattended: nobody is there to type
            await self._audience_scripted(self.showcase.audience_examples[:1])
            return

        self.audience_typing = True
        self.keys.drain()
        while True:
            key = await self.keys.get()
            if key == "enter":
                prompt = self.audience_buffer.strip()
                self.audience_buffer = ""
                if not prompt:
                    break
                self._plan_for_audience(prompt)
            elif key == "esc":
                break
            elif key == "backspace":
                self.audience_buffer = self.audience_buffer[:-1]
            elif key == "space":
                self.audience_buffer += " "
            elif len(key) == 1 and key.isprintable():
                self.audience_buffer += key
        self.audience_typing = False

    def _plan_for_audience(self, prompt: str) -> None:
        entry_index = len(self.audience_history)
        self.audience_history.append((prompt, None, time.monotonic()))

        async def go() -> None:
            try:
                plan = await self.backend.plan(prompt, "audience")
            except DemoError as exc:
                plan = [f"(failed: {views.short(str(exc), 80)})"]
            self.audience_history[entry_index] = (prompt, plan, time.monotonic())

        task = asyncio.create_task(go())
        self.tasks.add(task)
        task.add_done_callback(self.tasks.discard)

    async def _audience_scripted(self, prompts: list[str]) -> None:
        for prompt in prompts:
            self.audience_typing = True
            self.audience_buffer = ""
            for char in prompt:  # the request is "typed" on screen
                self.audience_buffer += char
                await asyncio.sleep(0.035)
            self.audience_buffer = ""
            self.audience_typing = False
            self._plan_for_audience(prompt)
            action = await self.next_action(Slide("", "", lambda: Text()))
            if action == "quit":
                raise KeyboardInterrupt
            if action == "back":
                break

    # ── preflight ────────────────────────────────────────────────────────────

    async def preflight(self) -> bool:
        c = self.console
        c.print(Text("KIO3 demo · preflight", style=views.ACCENT))

        def check(ok: bool, label: str, detail: str = "", warn: bool = False) -> None:
            if ok:
                mark = Text("  ✓ ", style=views.OK)
            else:
                mark = (
                    Text("  ! ", style=views.RUN)
                    if warn
                    else Text("  ✗ ", style=views.BAD)
                )
            c.print(
                mark
                + Text(label)
                + Text(f"  {detail}" if detail else "", style=views.MUTED)
            )

        width, height = c.size
        check(
            width >= MIN_WIDTH and height >= MIN_HEIGHT,
            f"terminal {width}×{height}",
            ""
            if width >= MIN_WIDTH and height >= MIN_HEIGHT
            else f"recommended at least {MIN_WIDTH}×{MIN_HEIGHT}: enlarge the window or reduce the font size",
            warn=True,
        )
        check(True, "mode", self.backend.description)
        check(True, "examples", f"{len(self.showcase.examples)} requests to show")

        try:
            self.health = await self.backend.health()
            check(True, "KIO3 service reachable", "GET /health/")
            self.tools = await self.backend.tools()
            check(
                True,
                "trace endpoints enabled",
                f"{len(self.tools['tools'])} agent tools registered",
            )
            if isinstance(self.backend, LiveBackend):
                started = time.monotonic()
                await self.backend.plan(
                    "Generate user stories from a short text.", "warmup"
                )
                check(
                    True,
                    "planner warmed up",
                    f"{self.tools['planner_model']} answered in {time.monotonic() - started:.1f}s",
                )
        except DemoError as exc:
            check(False, str(exc))
            c.print()
            c.print(Text(START_HINT, style=views.MUTED))
            return False

        if isinstance(self.backend, LiveBackend) and self.backend.recorder:
            check(True, "recording this show", str(self.backend.recorder.path))
        c.print()
        c.print(Text("Enter ▸ start the show    q quit", style="bold"))
        if self.auto is None:
            while True:
                key = await self.keys.get()
                if key in NEXT:
                    return True
                if key in QUIT:
                    return False
        return True

    # ── main loop ────────────────────────────────────────────────────────────

    async def play(self) -> None:
        self.slides = self.build_slides()
        with Live(
            console=self.console,
            screen=True,
            auto_refresh=False,
            get_renderable=self.render,
        ) as live:
            ticker = asyncio.create_task(self._tick(live))
            try:
                while True:
                    slide = self.slides[self.index]
                    if slide.enter and self.index not in self.entered:
                        self.entered.add(self.index)
                        slide.enter()
                    if slide.interactive:
                        await slide.interactive()
                        action = "next"
                    else:
                        action = await self.next_action(slide)
                    if action == "quit":
                        break
                    target = self.neighbour(self.index, -1 if action == "back" else 1)
                    if target is None:
                        if action == "back":
                            continue
                        break  # past the last slide
                    self.index = target
            finally:
                ticker.cancel()
                for task in list(self.tasks):
                    task.cancel()
