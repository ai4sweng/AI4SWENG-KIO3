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
from demo.keys import BACK, NEXT, QUIT, KeyReader
from demo.scenario import Scenario
from demo.state import RunState

MIN_WIDTH, MIN_HEIGHT = 100, 30

START_HINT = """\
Start KIO3 with tracing enabled (from the repository root):
  docker compose -f docker/docker-compose.yml up -d postgres-db
  uv run alembic upgrade head
  DEMO_TRACE=true uv run fastapi run main.py
or play the recorded show offline:
  uv run python -m demo --replay"""


@dataclass
class Slide:
    name: str
    view: Callable[[], RenderableType]
    enter: Callable[[], None] | None = None
    blocking: Callable[[], bool] | None = None
    block_hint: str = "the run is still in progress"
    interactive: Callable[[], Any] | None = None


class Show:
    def __init__(
        self,
        console: Console,
        backend: Backend,
        scenario: Scenario,
        keys: KeyReader,
        *,
        auto: float | None,
        audience: bool,
    ) -> None:
        self.console = console
        self.backend = backend
        self.scenario = scenario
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

    def result(
        self, label: str, render: Callable[[dict[str, Any]], RenderableType]
    ) -> RenderableType:
        state = self.run_state(label)
        if state.error:
            return Group(views.error_panel(state.error))  # no full-height stretch
        if not state.done or state.response is None:
            return views.waiting(state, self.height, self.width)
        return render(state.response)

    # ── slides ───────────────────────────────────────────────────────────────

    def build_slides(self) -> list[Slide]:
        s = self.scenario
        h = lambda: self.height  # noqa: E731
        main = lambda: self.run_state("main")  # noqa: E731
        own = lambda: self.run_state("own_stories")  # noqa: E731
        off = lambda: self.run_state("off_topic")  # noqa: E731

        slides = [
            Slide(
                "Toolbox",
                lambda: views.toolbox(
                    self.health, self.tools, self.backend.description, h()
                ),
            ),
            Slide("Input", lambda: views.input_view(s, h())),
            Slide(
                "Planning",
                lambda: views.planning_view(main(), self.tools, h()),
                enter=lambda: self.start_run(
                    "main", {"prompt": s.main_prompt, "text": s.brief}
                ),
            ),
            Slide(
                "Live execution",
                lambda: views.dashboard(main(), h(), self.width),
                blocking=lambda: not main().done,
                block_hint="running… results are available when it completes",
            ),
            Slide(
                "User stories",
                lambda: self.result(
                    "main", lambda d: views.stories_view(d, h(), self.width)
                ),
            ),
            Slide(
                "Acceptance criteria",
                lambda: self.result(
                    "main", lambda d: views.acceptance_view(d, h(), self.width)
                ),
            ),
            Slide(
                "Quality evaluation",
                lambda: self.result(
                    "main", lambda d: views.evaluation_view(d, main(), self.width)
                ),
            ),
            Slide(
                "Functional requirements",
                lambda: self.result(
                    "main", lambda d: views.requirement_view(d, h(), self.width)
                ),
            ),
            Slide(
                "Performance requirements",
                lambda: self.result(
                    "main",
                    lambda d: views.nfr_view(d, main().nfr_rationale, h(), self.width),
                ),
            ),
            Slide(
                "Your own stories",
                lambda: views.own_stories_input(s),
                enter=lambda: self.start_run(
                    "own_stories",
                    {
                        "prompt": s.own_stories_prompt,
                        "text": s.brief,
                        "user_stories": [
                            {"id": st.id, "text": st.text} for st in s.own_stories
                        ],
                    },
                ),
            ),
            Slide(
                "Evaluating your stories",
                lambda: views.own_stories_run(own(), s, self.features, h(), self.width),
                blocking=lambda: not own().done,
            ),
            Slide(
                "Out of scope",
                lambda: views.off_topic_view(off(), self.features),
                enter=lambda: self.start_run(
                    "off_topic", {"prompt": s.off_topic_prompt}
                ),
                blocking=lambda: not off().done,
            ),
        ]
        if self.audience_enabled and (
            not self.replay or self.backend.recorded_prompts("plan", "audience")  # type: ignore[attr-defined]
        ):
            slides.append(
                Slide(
                    "Ask the planner",
                    lambda: views.audience_view(
                        self.audience_buffer,
                        self.audience_typing,
                        s.audience_examples,
                        self.audience_history,
                        self.features,
                    ),
                    interactive=self.audience,
                )
            )
        slides.append(
            Slide(
                "Wrap-up",
                lambda: views.closing_view(list(self.runs.values()), main().response),
            )
        )
        return slides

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
        next_name = (
            self.slides[self.index + 1].name
            if self.index + 1 < len(self.slides)
            else None
        )
        return views.frame(
            self.scenario.title,
            f"{self.index + 1}/{len(self.slides)} · {slide.name}",
            self.backend.description,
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
            await self._audience_replay()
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

    async def _audience_replay(self) -> None:
        prompts = self.backend.recorded_prompts("plan", "audience")  # type: ignore[attr-defined]
        for prompt in prompts:
            self.audience_typing = True
            self.audience_buffer = ""
            for char in prompt:  # recorded requests are "typed" again
                self.audience_buffer += char
                await asyncio.sleep(0.035)
            self.audience_buffer = ""
            self.audience_typing = False
            self._plan_for_audience(prompt)
            action = await self.next_action(Slide("audience", lambda: Text()))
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
                while self.index < len(self.slides):
                    slide = self.slides[self.index]
                    if slide.enter and self.index not in self.entered:
                        self.entered.add(self.index)
                        slide.enter()
                    if slide.interactive:
                        await slide.interactive()
                        self.index += 1
                        continue
                    action = await self.next_action(slide)
                    if action == "quit":
                        break
                    if action == "back":
                        self.index = max(0, self.index - 1)
                    else:
                        self.index += 1
            finally:
                ticker.cancel()
                for task in list(self.tasks):
                    task.cancel()
