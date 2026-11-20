"""Rich renderables: the live processing view, the output pages, and prompt-side output."""

import json
import re
import time
from collections.abc import Iterable
from typing import Any

from rich import box
from rich.console import Console, ConsoleOptions, Group, RenderableType, RenderResult
from rich.layout import Layout
from rich.padding import Padding
from rich.panel import Panel
from rich.rule import Rule
from rich.segment import Segment
from rich.spinner import Spinner
from rich.table import Table
from rich.text import Text

from kio3_cli.state import RunState

ACCENT = "bold cyan"
TOOL = "cyan"
OK = "green"
RUN = "yellow"
BAD = "red"
MUTED = "grey62"

QUS_CRITERIA = [
    "well_formed",
    "atomic",
    "minimal",
    "conceptually_sound",
    "problem_oriented",
    "unambiguous",
    "full_sentence",
    "estimable",
]

# two-line column headers that fit narrow terminals
_QUS_HEADERS = {
    "well_formed": "well\nformed",
    "atomic": "atomic",
    "minimal": "minimal",
    "conceptually_sound": "concept.\nsound",
    "problem_oriented": "problem\noriented",
    "unambiguous": "unambi-\nguous",
    "full_sentence": "full\nsentence",
    "estimable": "esti-\nmable",
}


# ── helpers ──────────────────────────────────────────────────────────────────


def short(text: str, width: int) -> str:
    text = " ".join(str(text).split())
    return text if len(text) <= width else text[: width - 1] + "…"


def mmss(seconds: float) -> str:
    return f"{int(seconds) // 60:02d}:{int(seconds) % 60:02d}"


def tokens(n: int) -> str:
    return f"{n / 1000:.1f}k" if n >= 1000 else str(n)


def first_line(text: str) -> str:
    return next((line.strip() for line in text.splitlines() if line.strip()), "")


def first_sentence(text: str) -> str:
    sentence = first_line(text).split(". ")[0].rstrip(".")
    return f"{sentence}."


def bar(fraction: float, width: int = 28) -> Text:
    full = round(max(0.0, min(1.0, fraction)) * width)
    colour = OK if fraction >= 0.75 else RUN if fraction >= 0.5 else BAD
    return Text("█" * full, style=colour) + Text("░" * (width - full), style=MUTED)


def frame(
    left: str, right: str, body: RenderableType, footer: RenderableType
) -> Layout:
    """A full-screen view: header, body, one-line footer."""
    header = Table.grid(expand=True)
    header.add_column(ratio=1, no_wrap=True, overflow="ellipsis")
    header.add_column(justify="right", no_wrap=True)
    header.add_row(Text(left, style=ACCENT), Text(right, style="bold"))
    layout = Layout()
    layout.split_column(
        Layout(Group(header, Rule(style=MUTED)), size=2),
        Layout(Padding(body, (1, 1, 0, 1))),
        Layout(footer, size=1),
    )
    return layout


def keys_hint(hint: str | None, *actions: tuple[str, str]) -> Text:
    """Footer: an optional hint, then "key ▸ action" pairs."""
    text = Text()
    if hint:
        text.append(f"{hint}   ", style=RUN)
    for key, action in actions:
        text.append(f"{key} ▸ ", style="bold")
        text.append(f"{action}    ", style=MUTED)
    return text


def pipeline(plan: list[str], features: dict[str, str]) -> Table:
    table = Table.grid(padding=(0, 1))
    table.add_column(justify="right", style=ACCENT)
    table.add_column()
    table.add_column(style=MUTED)
    for index, tool in enumerate(plan, start=1):
        feature = features.get(tool)
        label = (
            "(fallback: nothing to run)"
            if tool == "unknown_tool"
            else f"({feature})"
            if feature
            else ""
        )
        table.add_row(f"{index} ▸", Text(tool, style=f"bold {TOOL}"), label)
    return table


def error_panel(message: str) -> Panel:
    return Panel(
        Text(message, style=BAD),
        title="[bold red]The request failed",
        border_style=BAD,
    )


class Scrolled:
    """A window of ``height`` rows onto pre-rendered lines."""

    def __init__(self, lines: list[list[Segment]], offset: int, height: int) -> None:
        self.lines = lines
        self.offset = offset
        self.height = height

    def __rich_console__(
        self, console: Console, options: ConsoleOptions
    ) -> RenderResult:
        for line in self.lines[self.offset : self.offset + self.height]:
            yield from line
            yield Segment.line()


def render_lines(
    console: Console, renderable: RenderableType, width: int
) -> list[list[Segment]]:
    return console.render_lines(renderable, console.options.update(width=width))


# ── tools (/tools) ───────────────────────────────────────────────────────────


def tools_view(tools: dict[str, Any]) -> RenderableType:
    table = Table(box=box.SIMPLE_HEAD, expand=True, header_style="bold")
    table.add_column("Agent tool", style=f"bold {TOOL}", no_wrap=True)
    table.add_column("Feature", style=MUTED, no_wrap=True)
    table.add_column("What the planner is told it does", ratio=1)
    ordered = sorted(tools["tools"], key=lambda t: t["name"] == "unknown_tool")
    for tool in ordered:
        fallback = tool["name"] == "unknown_tool"
        table.add_row(
            Text(tool["name"], style=MUTED if fallback else f"bold {TOOL}"),
            tool["feature"] if not fallback else "kiotool",
            Text(first_sentence(tool["description"]), style=MUTED if fallback else ""),
        )

    steps = Table.grid(padding=(0, 2))
    steps.add_column(style=ACCENT, no_wrap=True)
    steps.add_column()
    steps.add_row(
        "1  plan",
        f"the planner ({tools['planner_model']}) turns the request into an ordered "
        "list of tools; its output is typed as a list of the names above, so it "
        "cannot invent a tool",
    )
    steps.add_row(
        "2  execute",
        "each tool runs in turn, reading and writing a shared session (working memory)",
    )
    steps.add_row("3  respond", "the outputs of the tools are returned in one response")

    note = Text.assemble(
        ("Each tool is a function decorated with ", MUTED),
        ("@kiotool", ACCENT),
        (" in src/features/<feature>/tools.py, discovered automatically.", MUTED),
    )
    return Group(
        table, note, Text(), Text("How a request is handled", style="bold"), steps
    )


# ── live processing view ─────────────────────────────────────────────────────


_STATUS = {
    "pending": ("·", MUTED),
    "running": ("◐", RUN),
    "done": ("✓", OK),
    "failed": ("✗", BAD),
}


def steps_panel(state: RunState) -> Panel:
    table = Table.grid(padding=(0, 1), expand=True)
    table.add_column(width=1)
    table.add_column(ratio=1)
    table.add_column(justify="right", style=MUTED)
    table.add_column(justify="right", width=6)

    if state.plan is None:
        table.add_row(Spinner("dots", style=RUN), Text("planning…", style=RUN), "", "")
    for step in state.steps:
        icon, colour = _STATUS[step.status]
        elapsed = step.elapsed()
        calls = f"{step.llm_calls} LLM" if step.llm_calls else ""
        table.add_row(
            Text(icon, style=colour),
            Text(
                step.tool,
                style=f"bold {TOOL}"
                if step.status == "running"
                else TOOL
                if step.status == "done"
                else MUTED,
            ),
            calls,
            Text(f"{elapsed:5.1f}s", style=colour) if elapsed is not None else "",
        )
        if step.status == "running" and (step.reads or step.writes):
            flow = Text("   ")
            if step.reads:
                flow.append("reads ", style=MUTED)
                flow.append(", ".join(step.reads), style="bold")
            if step.writes:
                flow.append("  → writes ", style=MUTED)
                flow.append(", ".join(step.writes), style="bold")
            table.add_row("", flow, "", "")

    if state.plan_confirmed:
        title = "[bold]Plan · confirmed by the user"
    else:
        title = f"[bold]Plan · {state.planner_model or 'planner'}"
        if state.plan_seconds is not None:
            title += f" · {state.plan_seconds:.1f}s"
    return Panel(table, title=title, border_style=MUTED, padding=(0, 1))


def session_panel(state: RunState) -> Panel:
    lines: list[Text] = []
    now = time.monotonic()
    width = max((len(key) for key in state.session), default=0)
    for key, entry in state.session.items():
        fresh = now - entry.updated < 2.5
        line = Text(key.ljust(width), style=f"bold {OK}" if fresh else "bold")
        line.append(f"  {entry.summary}", style=OK if fresh else "")
        if fresh:
            line.append("  ← new", style=f"bold {OK}")
        lines.append(line)
        lines.append(Text(f"  by {entry.writer or 'the request'}", style=MUTED))
    if not state.session:
        lines.append(Text("empty", style=MUTED))
    return Panel(
        Group(*lines),
        title="[bold]Session (working memory)",
        border_style=MUTED,
        padding=(0, 1),
    )


def llm_line(state: RunState) -> Panel:
    text = Text()
    models = ", ".join(sorted(state.llm_models)) or "—"
    text.append("LLM calls  ", style="bold")
    text.append(f"{state.llm_done}", style=f"bold {OK}")
    text.append(" done   ", style=MUTED)
    text.append(f"{state.llm_in_flight}", style=f"bold {RUN}")
    text.append(" in flight   ", style=MUTED)
    if state.llm_failed:
        text.append(f"{state.llm_failed} failed   ", style=BAD)
    text.append(
        f"{tokens(state.input_tokens)} tokens in · {tokens(state.output_tokens)} out",
        style=MUTED,
    )
    text.append(f"   models: {models}", style=MUTED)
    if state.llm_in_flight:
        text.append("\n" + "▮" * min(state.llm_in_flight, 60), style=RUN)
    return Panel(text, border_style=MUTED, padding=(0, 1))


def coverage_matrix(state: RunState, width: int) -> Table:
    n = len(state.eval_stories)
    labels = [
        str(s if s is not None else i + 1) for i, s in enumerate(state.eval_stories)
    ]

    def story_columns(labels: list[str]) -> int:
        return n * (max(map(len, labels), default=1) + 2)  # + cell padding

    if story_columns(labels) + 15 > width:
        labels = [str(i + 1) for i in range(n)]  # ordinals when the ids do not fit
    label_width = max(10, min(34, width - 5 - story_columns(labels)))

    table = Table(box=None, padding=(0, 1), header_style="bold")
    table.add_column("text paragraph", no_wrap=True)
    for label in labels:
        table.add_column(label, justify="center", no_wrap=True)
    for i, chunk in enumerate(state.eval_chunks):
        cells: list[Text] = []
        for j in range(n):
            value = state.eval_matrix.get((i, j))
            if value is None:
                cells.append(Text("◌", style=MUTED))
            else:
                cells.append(
                    Text("●", style=f"bold {OK}") if value else Text("·", style=MUTED)
                )
        table.add_row(Text(f"¶{i + 1} {short(chunk, label_width - 3)}"), *cells)
    return table


def evaluation_progress(state: RunState, width: int) -> Panel:
    total_pairs = len(state.eval_chunks) * len(state.eval_stories)
    done_pairs = len(state.eval_matrix)
    caption = Text.assemble(
        ("Does this paragraph justify this story?", "bold"),
        ("  1 LLM call per cell  ", MUTED),
        (f"{done_pairs}/{total_pairs}", RUN if done_pairs < total_pairs else OK),
        ("   QUS checks ", MUTED),
        (
            f"{len(state.eval_qus)}/{len(state.eval_stories)}",
            RUN if len(state.eval_qus) < len(state.eval_stories) else OK,
        ),
    )
    return Panel(
        Group(caption, Text(), coverage_matrix(state, width - 4)),
        title="[bold]Evaluating the user stories",
        border_style=MUTED,
    )


def artifact_preview(tool: str, result: Any, rows: int, width: int) -> RenderableType:
    room = width - 16  # panel borders, padding and the id prefix
    lines: list[Text] = []
    match tool:
        case "generate_user_stories":
            stories = result.get("user_stories", [])
            lines = [
                Text.assemble((f"[{s['id']}] ", ACCENT), short(s["text"], room))
                for s in stories
            ]
            title = f"{len(stories)} user stories generated and stored"
        case "generate_acceptance_criteria":
            entries = result.get("results", [])
            for entry in entries:
                lines.append(
                    Text.assemble(
                        (f"[{entry['user_story']['id']}] ", ACCENT),
                        (short(entry["user_story"]["text"], room), "bold"),
                    )
                )
                lines += [
                    Text(f"    • {short(c, room - 2)}", style=MUTED)
                    for c in entry["acceptance_criteria"][:2]
                ]
            title = f"acceptance criteria for {len(entries)} stories"
        case "evaluate_user_stories":
            lines = [
                Text(
                    f"coverage {result['coverage']:.0%} · correctness {result['correctness']:.0%}",
                    style="bold",
                ),
            ]
            title = "evaluation complete"
        case "generate_requirements":
            reqs = result.get("requirements", [])
            lines = [
                Text.assemble((f"{r['ref']}  ", ACCENT), short(r["title"], room))
                for r in reqs
            ]
            title = f"{len(reqs)} functional requirements"
        case "generate_nf_requirements":
            nfrs = result.get("nf_requirements", [])
            lines = [
                Text.assemble(
                    (f"[{r['id']}] ", ACCENT), short(nfr_summary(r["text"]), room)
                )
                for r in nfrs
            ]
            title = f"{len(nfrs)} performance NFRs"
        case _:
            lines = [Text(short(json.dumps(result), 200), style=MUTED)]
            title = tool
    shown = lines[: max(rows, 1)]
    if len(lines) > len(shown):
        shown.append(Text(f"… +{len(lines) - len(shown)} more", style=MUTED))
    return Panel(
        Group(*shown),
        title=f"[bold]Latest output · {tool}",
        subtitle=title,
        border_style=MUTED,
    )


def dashboard(state: RunState, inputs: str, height: int, width: int) -> RenderableType:
    head = Text()
    head.append(
        "POST /agent/execute" if state.plan_confirmed else "POST /agent/", style="bold"
    )
    if state.session_id:
        head.append(f"   session {state.session_id[:8]}…", style=MUTED)
    if state.done and not state.error:
        head.append(f"   ✓ completed in {state.elapsed:.0f}s", style=f"bold {OK}")
    elif not state.done:
        head.append(f"   {mmss(state.elapsed)}", style=f"bold {RUN}")
    request = Text.assemble(
        ("request  ", MUTED),
        short(state.prompt, width * 2 - 20),
        ("\ninput    ", MUTED),
        (inputs, MUTED),
    )

    top = Table.grid(expand=True, padding=(0, 1))
    top.add_column(ratio=3)
    top.add_column(ratio=2)
    top.add_row(steps_panel(state), session_panel(state))

    parts: list[RenderableType] = [head, request, top, llm_line(state)]
    current = state.current
    detail_rows = max(height - 25 - len(state.steps), 3)
    if state.error:
        parts.append(error_panel(state.error))
    elif (
        state.eval_chunks
        and (current is None or current.tool == "evaluate_user_stories")
        and not state.done
    ):
        parts.append(evaluation_progress(state, width))
    elif state.done and not any((state.response or {}).values()):
        parts.append(
            Text(
                "Nothing was executed: no tool fits this request, and the response is empty.",
                style="bold",
            )
        )
    elif state.last_result:
        parts.append(
            artifact_preview(*state.last_result, rows=detail_rows, width=width)
        )
    return Group(*parts)


# ── plan confirmation (human in the loop) ─────────────────────────────────────


def selected_plan(plan: list[str], off: set[int]) -> list[str]:
    """The plan without the steps (numbered from 1) the user switched off."""
    return [tool for number, tool in enumerate(plan, start=1) if number not in off]


def confirm_view(
    prompt: str,
    inputs: str,
    tools: dict[str, Any],
    proposal: list[str] | None,
    off: set[int],
    planning: str,
    error: str | None,
    width: int,
) -> RenderableType:
    request = Text.assemble(
        ("request  ", MUTED),
        short(prompt, width * 2 - 20),
        ("\ninput    ", MUTED),
        (inputs, MUTED),
    )
    parts: list[RenderableType] = [request, Text()]
    if error:
        parts.append(error_panel(error))
    elif proposal is None:
        parts.append(Spinner("dots", text=Text(f" {planning}", style=RUN)))
    elif proposal == ["unknown_tool"]:
        parts.append(
            Text(
                "The planner found no tool for this request: there is nothing to run.",
                style="bold",
            )
        )
    else:
        descriptions = {
            t["name"]: first_sentence(t["description"]) for t in tools["tools"]
        }
        table = Table.grid(padding=(0, 2))
        table.add_column(no_wrap=True)
        table.add_column(style=ACCENT, justify="right", no_wrap=True)
        table.add_column(no_wrap=True)
        table.add_column(ratio=1)
        for number, tool in enumerate(proposal, start=1):
            kept = number not in off
            table.add_row(
                Text("[x]" if kept else "[ ]", style=OK if kept else MUTED),
                str(number),
                Text(tool, style=f"bold {TOOL}" if kept else f"{MUTED} strike"),
                Text(descriptions.get(tool, ""), style="" if kept else MUTED),
            )
        kept = len(selected_plan(proposal, off))
        parts += [
            Text(f"The planner proposes this plan · {planning}", style="bold"),
            Text(),
            Padding(table, (0, 0, 0, 2)),
            Text(),
            Text(
                f"{kept} of {len(proposal)} steps will run"
                if kept
                else "Every step is switched off: switch one on to run the plan.",
                style=MUTED if kept else BAD,
            ),
        ]
    return Group(*parts)


# ── output pages (complete, scrollable) ──────────────────────────────────────


def stories_page(data: dict[str, Any]) -> RenderableType:
    stories = (data.get("user_stories") or {}).get("user_stories", [])
    table = Table(box=box.SIMPLE_HEAD, expand=True, header_style="bold")
    table.add_column("id", style=ACCENT, justify="right", no_wrap=True)
    table.add_column("User story", ratio=1)
    for story in stories:
        table.add_row(str(story["id"]), story["text"])
    return Group(
        Text(
            f"{len(stories)} user stories, each stored in PostgreSQL with an id",
            style="bold",
        ),
        table,
    )


def acceptance_page(data: dict[str, Any]) -> RenderableType:
    entries = (data.get("acceptance_criteria") or {}).get("results", [])
    parts: list[RenderableType] = [
        Text(f"Acceptance criteria for {len(entries)} user stories", style="bold"),
        Text(),
    ]
    for entry in entries:
        story = entry["user_story"]
        block = Table.grid(padding=(0, 1))
        block.add_column(no_wrap=True, justify="right")
        block.add_column(ratio=1)
        block.add_row(
            Text(f"[{story['id']}]", style=ACCENT), Text(story["text"], style="bold")
        )
        for criterion in entry["acceptance_criteria"]:
            block.add_row(Text("•", style=MUTED), criterion)
        parts += [block, Text()]
    return Group(*parts)


def qus_table(data: dict[str, Any], ids: list[str]) -> Table:
    evaluation = data.get("evaluation") or {}
    table = Table(box=box.SIMPLE_HEAD, header_style="bold", expand=True)
    table.add_column("id", style=ACCENT, no_wrap=True)
    for criterion in QUS_CRITERIA:
        table.add_column(_QUS_HEADERS[criterion], justify="center")
    table.add_column("score", justify="right", style="bold")
    for index, (story, result) in enumerate(evaluation.get("qus_results") or []):
        passed = sum(1 for c in QUS_CRITERIA if result.get(c))
        cells = [
            Text("✓", style=f"bold {OK}")
            if result.get(c)
            else Text("✗", style=f"bold {BAD}")
            for c in QUS_CRITERIA
        ]
        score_style = OK if passed >= 7 else RUN if passed >= 5 else BAD
        table.add_row(
            ids[index] if index < len(ids) else str(index + 1),
            *cells,
            Text(f"{passed}/8", style=score_style),
        )
    return table


def evaluation_page(
    data: dict[str, Any], state: RunState, width: int
) -> RenderableType:
    evaluation = data.get("evaluation") or {}
    headline = Table.grid(padding=(0, 4))
    headline.add_column()
    headline.add_column()
    headline.add_row(
        Group(
            Text(f"{evaluation.get('coverage', 0):.0%}", style=f"bold {OK}"),
            Text("coverage", style="bold"),
            Text("text paragraphs justified\nby at least one story", style=MUTED),
        ),
        Group(
            Text(f"{evaluation.get('correctness', 0):.0%}", style=f"bold {OK}"),
            Text("correctness", style="bold"),
            Text("stories justified by at\nleast one paragraph", style=MUTED),
        ),
    )

    qus = evaluation.get("qus") or {}
    bars = Table.grid(padding=(0, 1))
    bars.add_column(style="bold", no_wrap=True)
    bars.add_column()
    bars.add_column(justify="right")
    for criterion in QUS_CRITERIA:
        if criterion in qus:
            bars.add_row(
                criterion.replace("_", " "),
                bar(qus[criterion]),
                f"{qus[criterion]:.0%}",
            )

    parts: list[RenderableType] = [
        headline,
        Text(),
        Text(
            "Quality User Story (QUS) criteria · share of stories passing", style="bold"
        ),
        bars,
        Text(),
        Text("Per story", style="bold"),
        qus_table(data, [str(s) for s in state.eval_stories]),
    ]
    if state.eval_chunks:
        parts.append(
            Panel(
                coverage_matrix(state, width - 4),
                title="[bold]paragraph × story",
                border_style=MUTED,
            )
        )
    return Group(*parts)


_REQUIREMENT_FIELDS = [
    ("description", "Description"),
    ("goal", "Goal"),
    ("stakeholders", "Stakeholders"),
    ("trigger", "Trigger"),
    ("preconditions", "Preconditions"),
    ("inputs", "Inputs"),
    ("expected_behavior", "Expected behaviour"),
    ("outputs", "Outputs"),
    ("postconditions", "Postconditions"),
]


def requirements_page(data: dict[str, Any]) -> RenderableType:
    requirements = (data.get("requirements") or {}).get("requirements", [])
    parts: list[RenderableType] = [
        Text(
            f"{len(requirements)} functional requirements, structured template",
            style="bold",
        ),
        Text(),
    ]
    for requirement in requirements:
        template = Table.grid(padding=(0, 1))
        template.add_column(style="bold", no_wrap=True)
        template.add_column(ratio=1)
        for key, label in _REQUIREMENT_FIELDS:
            template.add_row(label, str(requirement.get(key, "")))
        parts.append(
            Panel(
                template,
                title=f"[bold]{requirement['ref']} · {requirement['title']}",
                title_align="left",
                border_style=MUTED,
            )
        )
    return Group(*parts)


_FIELD = re.compile(r"^\s*([A-Za-z][A-Za-z ()/-]*?)\s*:\s*(.+)$")


def nfr_fields(text: str) -> dict[str, str]:
    fields: dict[str, str] = {}
    for line in text.splitlines():
        match = _FIELD.match(line)
        if match:
            fields[match.group(1).strip().lower()] = match.group(2).strip()
    return fields


def nfr_summary(text: str) -> str:
    fields = nfr_fields(text)
    return fields.get("statement") or fields.get("title") or text


def nfr_page(data: dict[str, Any], rationale: str | None) -> RenderableType:
    nfrs = (data.get("nf_requirements") or {}).get("nf_requirements", [])
    parts: list[RenderableType] = [
        Text(
            f"{len(nfrs)} performance non-functional requirements (ISO/IEC 25010 performance efficiency)",
            style="bold",
        ),
        Text(),
    ]
    for nfr in nfrs:
        fields = nfr_fields(nfr["text"])
        if not fields:  # not in the template: show it as it came
            parts += [Text.assemble((f"[{nfr['id']}] ", ACCENT), nfr["text"]), Text()]
            continue
        body = Table.grid(padding=(0, 1))
        body.add_column(style="bold", no_wrap=True)
        body.add_column(ratio=1)
        for key, value in fields.items():
            if key not in ("id", "title"):
                body.add_row(key.capitalize(), value)
        title = " · ".join(v for v in (fields.get("id"), fields.get("title")) if v)
        parts.append(
            Panel(
                body,
                title=f"[bold]{title or nfr['id']}",
                title_align="left",
                border_style=MUTED,
            )
        )
    if rationale:
        parts.append(
            Panel(
                Text(rationale, style=MUTED),
                title="[bold]The model's rationale (from the trace)",
                border_style=MUTED,
            )
        )
    return Group(*parts)


def output_pages(
    response: dict[str, Any], state: RunState, width: int
) -> list[tuple[str, RenderableType]]:
    """One page per output the response contains, in pipeline order."""
    pages: list[tuple[str, RenderableType]] = []
    if response.get("user_stories"):
        pages.append(("User stories", stories_page(response)))
    if response.get("acceptance_criteria"):
        pages.append(("Acceptance criteria", acceptance_page(response)))
    if response.get("evaluation"):
        pages.append(("Quality evaluation", evaluation_page(response, state, width)))
    if response.get("requirements"):
        pages.append(("Functional requirements", requirements_page(response)))
    if response.get("nf_requirements"):
        pages.append(
            ("Performance requirements", nfr_page(response, state.nfr_rationale))
        )
    return pages


# ── prompt-side output (printed into the scrollback) ─────────────────────────


def run_summary(number: int, state: RunState) -> Text:
    text = Text()
    if state.error:
        text.append(f"✗ #{number} failed: ", style=f"bold {BAD}")
        text.append(first_line(state.error), style=BAD)
        return text
    text.append(f"✓ #{number} ", style=f"bold {OK}")
    if state.plan_confirmed:
        text.append("confirmed: ", style=MUTED)
    text.append(" → ".join(state.plan or []), style=TOOL)
    text.append(f"   {state.elapsed:.0f}s · {state.llm_done} LLM calls", style=MUTED)
    produced = [
        label if label == "quality evaluation" else f"{len(items)} {label}"
        for label, items in _counts(state.response or {})
        if items
    ]
    text.append("   " + (", ".join(produced) if produced else "no output"), style=MUTED)
    return text


def _counts(response: dict[str, Any]) -> Iterable[tuple[str, list[Any]]]:
    yield "user stories", (response.get("user_stories") or {}).get("user_stories", [])
    yield (
        "stories with acceptance criteria",
        (response.get("acceptance_criteria") or {}).get("results", []),
    )
    yield (
        "quality evaluation",
        [response["evaluation"]] if response.get("evaluation") else [],
    )
    yield (
        "functional requirements",
        (response.get("requirements") or {}).get("requirements", []),
    )
    yield (
        "performance requirements",
        (response.get("nf_requirements") or {}).get("nf_requirements", []),
    )


# ── input prompt enrichment (printed into the scrollback) ────────────────────

_KINDS = {
    "in_domain": ("in-domain", f"bold {RUN}"),
    "technical": ("technical", TOOL),
    "inferable": ("inferable", MUTED),
}
_SOURCES = {
    "given": OK,
    "asked": f"bold {RUN}",
    "assumed": TOOL,
    "inferred": MUTED,
}
SLOT_TITLES = {
    "product": "Product",
    "who": "Who (user roles)",
    "what": "What (capabilities)",
    "why": "Why (value)",
    "rules_scope": "Rules & scope",
    "constraints": "Constraints",
}


def clarification_view(data: dict[str, Any], width: int) -> RenderableType:
    """The gaps of the request, each with its kind and what happens to it."""
    gaps = data.get("gaps") or []
    asked = sum(gap["action"] == "ask" for gap in gaps)
    title = Text.assemble(
        ("Clarification", "bold"),
        (
            f"  patience {data.get('patience')} · {len(data.get('stated') or [])} "
            f"facts stated · {len(gaps)} gaps · {asked} to ask",
            MUTED,
        ),
    )
    table = Table(box=box.SIMPLE_HEAD, padding=(0, 1), header_style=MUTED)
    table.add_column("kind", no_wrap=True, min_width=9)
    table.add_column("slot", style=MUTED, no_wrap=True, min_width=11)
    table.add_column("gap", no_wrap=True, min_width=12)
    table.add_column("impact", style=MUTED, no_wrap=True, min_width=6)
    table.add_column("→", overflow="ellipsis", no_wrap=True)
    room = max(20, width - 78)
    for gap in gaps:
        kind, style = _KINDS.get(gap["kind"], (gap["kind"], ""))
        match gap["action"]:
            case "ask":
                action = Text("ask you", style=f"bold {RUN}")
            case "assume":
                action = Text(f"assume: {short(gap['assumption'], room)}", style=TOOL)
            case _:
                action = Text(f"infer: {short(gap['assumption'], room)}", style=MUTED)
        table.add_row(
            Text(kind, style=style),
            gap["slot"],
            short(gap["topic"], 24),
            gap["impact"],
            action,
        )
    legend = Text(
        "in-domain → ask the human (most impactful first, up to the patience) · "
        "technical → assume a default · inferable → resolve silently",
        style=MUTED,
    )
    return Padding(Group(title, table, legend), (1, 0, 1, 2))


def question_line(number: int, total: int, gap: dict[str, Any]) -> Text:
    return Text.assemble(
        (f"  Q{number}/{total} ", f"bold {RUN}"),
        (gap["question"], "bold"),
        (f"   Enter keeps: {gap['assumption']}", MUTED),
    )


def brief_view(data: dict[str, Any]) -> RenderableType:
    """The enriched brief, each value tagged with where it comes from."""
    items = data.get("items") or []
    body = Text()
    for number, (slot, slot_title) in enumerate(SLOT_TITLES.items(), start=1):
        if number > 1:
            body.append("\n")
        body.append(f"{number}. {slot_title}\n", style="bold")
        slot_items = [item for item in items if item["slot"] == slot]
        for item in slot_items:
            body.append(f"   • {item['text']} ")
            body.append(f"[{item['source']}]\n", style=_SOURCES.get(item["source"], ""))
        if not slot_items:
            body.append("   (nothing specified)\n", style=MUTED)
    counts = "  ".join(
        f"{sum(item['source'] == source for item in items)} {source}"
        for source in _SOURCES
    )
    body.rstrip()
    return Panel(
        body,
        title="[bold]Enriched brief",
        subtitle=f"[{MUTED}]{counts}",
        border_style=ACCENT,
        padding=(0, 1),
    )
