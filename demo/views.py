"""Rich renderables for every scene of the show (pure functions of the data)."""

import json
import re
import time
from typing import Any

from rich import box
from rich.align import Align
from rich.console import Group, RenderableType
from rich.layout import Layout
from rich.padding import Padding
from rich.panel import Panel
from rich.rule import Rule
from rich.spinner import Spinner
from rich.syntax import Syntax
from rich.table import Table
from rich.text import Text

from demo.scenario import Scenario
from demo.state import RunState

ACCENT = "bold cyan"
TOOL = "cyan"
OK = "green"
RUN = "yellow"
BAD = "red"
MUTED = "grey62"

# body rows from which the roomier layouts (blank lines, connectors) fit
ROOMY_HEIGHT = 30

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


def lines_for(text: str, width: int) -> int:
    """Rows a text needs when word-wrapped at ``width`` (a slightly pessimistic estimate)."""
    usable = max(int(width * 0.85), 1)  # word wrapping leaves ragged line ends
    return max(1, -(-len(text) // usable))


def bar(fraction: float, width: int = 28) -> Text:
    full = round(max(0.0, min(1.0, fraction)) * width)
    colour = OK if fraction >= 0.75 else RUN if fraction >= 0.5 else BAD
    return Text("█" * full, style=colour) + Text("░" * (width - full), style=MUTED)


def frame(
    title: str,
    position: str,
    mode: str,
    body: RenderableType,
    footer: RenderableType,
) -> Layout:
    header = Table.grid(expand=True)
    header.add_column(ratio=1)
    header.add_column(justify="right")
    header.add_row(
        Text(title, style=ACCENT),
        Text(f"{position}  ", style="bold") + Text(mode, style=MUTED),
    )
    layout = Layout()
    layout.split_column(
        Layout(Group(header, Rule(style=MUTED)), size=2),
        Layout(Padding(body, (1, 1, 0, 1))),
        Layout(footer, size=1),
    )
    return layout


def footer(next_name: str | None, hint: str | None, typing: bool = False) -> Text:
    text = Text()
    if hint:
        text.append(f"{hint}   ", style=RUN)
    if typing:
        text.append("type + Enter ▸ ", style="bold")
        text.append("plan it    ", style=MUTED)
        text.append("empty Enter ▸ ", style="bold")
        text.append(next_name or "end", style=MUTED)
        return text
    if next_name:
        text.append("Enter ▸ ", style="bold")
        text.append(f"{next_name}", style=MUTED)
    else:
        text.append("Enter ▸ end", style="bold")
    text.append("    ◂ back    q quit", style=MUTED)
    return text


def envelope(payload: dict[str, Any], compact: bool = False) -> Syntax:
    body = json.dumps(
        {"payload": payload}, indent=None if compact else 2, ensure_ascii=False
    )
    return Syntax(
        body, "json", theme="ansi_dark", word_wrap=True, background_color="default"
    )


def pipeline(plan: list[str], features: dict[str, str], spaced: bool = True) -> Table:
    table = Table.grid(padding=(0, 1))
    table.add_column(justify="right", style=ACCENT)
    table.add_column()
    table.add_column(style=MUTED)
    for index, tool in enumerate(plan, start=1):
        if index > 1 and spaced:
            table.add_row("", Text("│", style=MUTED), "")
        feature = features.get(tool)
        label = (
            "(fallback)"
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
        subtitle="fallback: restart the show with --replay",
        border_style=BAD,
    )


# ── 1. toolbox ───────────────────────────────────────────────────────────────


def toolbox(
    health: dict[str, Any], tools: dict[str, Any], where: str, height: int
) -> RenderableType:
    status = Text("● ", style=OK) + Text("KIO3 service is up", style="bold")
    status.append(f"   {where}   /health/ → {health.get('status')}", style=MUTED)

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

    note = Text.assemble(
        ("Each tool is a function decorated with ", MUTED),
        ("@kiotool", ACCENT),
        (" in src/features/<feature>/tools.py, discovered automatically.\n", MUTED),
        (
            "The planner can only choose from this list: adding a capability = adding a tool.",
            MUTED,
        ),
    )
    spacer = [Text()] if height >= ROOMY_HEIGHT else []
    return Group(status, *spacer, table, note)


# ── 2. input ─────────────────────────────────────────────────────────────────


def brief_panel(scenario: Scenario, roomy: bool = True) -> Panel:
    text = Text()
    for index, paragraph in enumerate(scenario.paragraphs, start=1):
        if index > 1:
            text.append("\n\n" if roomy else "\n")
        text.append(f"¶{index}  ", style=ACCENT)
        text.append(paragraph)
    return Panel(
        text,
        title="[bold]Input · natural-language brief",
        border_style=MUTED,
        padding=(0, 1),
    )


def input_view(scenario: Scenario, height: int) -> RenderableType:
    roomy = height >= ROOMY_HEIGHT
    payload = {
        "prompt": scenario.main_prompt,
        "text": f"‹the brief above: {len(scenario.paragraphs)} paragraphs, {len(scenario.brief)} characters›",
    }
    request = Panel(
        envelope(payload, compact=not roomy),
        title="[bold]The whole integration surface: one request · POST /agent/",
        border_style=MUTED,
    )
    return Group(brief_panel(scenario, roomy), request)


# ── 3. planning ──────────────────────────────────────────────────────────────


def planning_view(
    state: RunState, tools: dict[str, Any], height: int
) -> RenderableType:
    roomy = height >= ROOMY_HEIGHT
    features = {t["name"]: t["feature"] for t in tools["tools"]}

    prompt_lines = Text()
    prompt_lines.append(
        "You are a planning assistant. … using ONLY the available tools listed below.\n",
        style=MUTED,
    )
    for tool in tools["tools"]:
        prompt_lines.append(f"{tool['name']}", style=TOOL)
        prompt_lines.append(
            f": {short(first_sentence(tool['description']), 80)}\n", style=MUTED
        )
    system = Panel(
        prompt_lines,
        title=f"[bold]Planner · {tools['planner_model']} · system prompt built from the registry",
        border_style=MUTED,
    )

    contract = Text.assemble(
        ("Output type  ", "bold"),
        (f"list[Literal[ one of the {len(features)} tool names above ]]", ACCENT),
        ("\n→ the model cannot answer with a tool that does not exist.", MUTED),
    )

    if state.error and state.plan is None:
        result: RenderableType = error_panel(state.error)
    elif state.plan is None:
        waited = time.monotonic() - (state.planning_started or state.started)
        result = Spinner(
            "dots",
            text=Text(f" choosing tools for the request… {waited:4.1f}s", style=RUN),
        )
    else:
        stats = Text(
            f"planned in {state.plan_seconds or 0:.1f}s"
            + (
                f" · {state.plan_tokens[0]:,} tokens in / {state.plan_tokens[1]:,} out"
                if state.plan_tokens
                else ""
            ),
            style=MUTED,
        )
        result = Group(
            Text("The plan", style="bold"),
            Padding(
                pipeline(state.plan, features, spaced=roomy),
                (1, 0, 1, 2) if roomy else (0, 0, 0, 2),
            ),
            stats,
            Text(
                "Execution has already started: the next screen shows it live.",
                style=MUTED,
            ),
        )

    return Group(system, Padding(contract, (0, 1, int(roomy), 1)), result)


# ── 4. live dashboard ────────────────────────────────────────────────────────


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
    table.add_column("brief paragraph", no_wrap=True)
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


def dashboard(state: RunState, height: int, width: int) -> RenderableType:
    head = Text()
    head.append("POST /agent/", style="bold")
    if state.session_id:
        head.append(f"   session {state.session_id[:8]}…", style=MUTED)
    if state.done and not state.error:
        head.append(f"   ✓ completed in {state.elapsed:.0f}s", style=f"bold {OK}")
    else:
        head.append(f"   {mmss(state.elapsed)}", style=f"bold {RUN}")

    top = Table.grid(expand=True, padding=(0, 1))
    top.add_column(ratio=3)
    top.add_column(ratio=2)
    top.add_row(steps_panel(state), session_panel(state))

    parts: list[RenderableType] = [head, top, llm_line(state)]
    current = state.current
    detail_rows = max(height - 22 - len(state.steps), 3)
    if state.error:
        parts.append(error_panel(state.error))
    elif (
        state.eval_chunks
        and (current is None or current.tool == "evaluate_user_stories")
        and not state.done
    ):
        parts.append(evaluation_progress(state, width))
    elif state.last_result:
        parts.append(
            artifact_preview(*state.last_result, rows=detail_rows, width=width)
        )
    return Group(*parts)


# ── 5. results ───────────────────────────────────────────────────────────────


def waiting(state: RunState, height: int, width: int) -> RenderableType:
    return Group(
        Text(
            "The run is still in progress; results appear as soon as it completes.",
            style=RUN,
        ),
        dashboard(state, height, width),
    )


def stories_view(data: dict[str, Any], height: int, width: int) -> RenderableType:
    stories = (data.get("user_stories") or {}).get("user_stories", [])
    table = Table(box=box.SIMPLE_HEAD, expand=True, header_style="bold")
    table.add_column("id", style=ACCENT, justify="right", no_wrap=True)
    table.add_column("User story  (As a … I want … in order to …)", ratio=1)
    budget = height - 5  # title, table header and the "more" line
    shown = 0
    for story in stories:
        cost = lines_for(story["text"], width - 12)
        if cost > budget:
            break
        budget -= cost
        table.add_row(str(story["id"]), story["text"])
        shown += 1
    parts: list[RenderableType] = [
        Text(
            f"{len(stories)} user stories, each persisted in PostgreSQL with a stable id",
            style="bold",
        ),
        table,
    ]
    if len(stories) > shown:
        parts.append(Text(f"… +{len(stories) - shown} more", style=MUTED))
    return Group(*parts)


def acceptance_view(data: dict[str, Any], height: int, width: int) -> RenderableType:
    entries = (data.get("acceptance_criteria") or {}).get("results", [])
    parts: list[RenderableType] = [
        Text(
            f"Acceptance criteria generated for {len(entries)} stories (first ones shown)",
            style="bold",
        ),
        Text(),
    ]
    budget = max(height - 3, 6)
    room = max(width - 10, 40)
    per_story = 3  # criteria shown per story, so that several stories fit
    for shown, entry in enumerate(entries):
        story = entry["user_story"]
        criteria = entry["acceptance_criteria"]
        block = Table.grid(padding=(0, 1))
        block.add_column(no_wrap=True, justify="right")
        block.add_column(ratio=1)
        block.add_row(
            Text(f"[{story['id']}]", style=ACCENT), Text(story["text"], style="bold")
        )
        cost = lines_for(story["text"], room) + 1  # + blank separator
        for criterion in criteria[:per_story]:
            needed = lines_for(criterion, room)
            if shown and cost + needed > budget:
                break
            block.add_row(Text("•", style=MUTED), criterion)
            cost += needed
        if len(criteria) > per_story:
            block.add_row("", Text(f"+{len(criteria) - per_story} more", style=MUTED))
            cost += 1
        if shown and cost > budget:
            break  # the first story is always shown
        budget -= cost
        parts += [block, Text()]
    return Group(*parts)


def evaluation_view(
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
            Text("brief paragraphs justified\nby at least one story", style=MUTED),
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

    left = Group(
        headline,
        Text(),
        Text(
            "Quality User Story (QUS) criteria · share of stories passing", style="bold"
        ),
        bars,
    )
    parts: list[RenderableType] = [left]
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
    ("title", "Title"),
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


def requirement_view(data: dict[str, Any], height: int, width: int) -> RenderableType:
    requirements = (data.get("requirements") or {}).get("requirements", [])
    if not requirements:
        return Text("No functional requirements in this run.", style=MUTED)
    first = requirements[0]

    # the template takes 3/5 of the width; each field gets at most 2 rows
    value_width = max((width - 8) * 3 // 5 - 24, 20)
    rows_per_field = 2 if height >= ROOMY_HEIGHT else 1
    template = Table.grid(padding=(0, 1))
    template.add_column(style="bold", no_wrap=True)
    template.add_column(ratio=1)
    for key, label in _REQUIREMENT_FIELDS:
        template.add_row(label, short(first.get(key, ""), value_width * rows_per_field))

    index = Table.grid(padding=(0, 1))
    index.add_column(style=ACCENT, no_wrap=True)
    index.add_column()
    limit = max(height - 4, 4)
    title_width = max((width - 8) * 2 // 5 - 18, 12)
    for requirement in requirements[:limit]:
        index.add_row(requirement["ref"], short(requirement["title"], title_width))
    if len(requirements) > limit:
        index.add_row("", Text(f"… +{len(requirements) - limit} more", style=MUTED))

    grid = Table.grid(expand=True, padding=(0, 2))
    grid.add_column(ratio=3)
    grid.add_column(ratio=2)
    grid.add_row(
        Panel(
            template,
            title=f"[bold]{first['ref']} · structured template",
            border_style=MUTED,
        ),
        Panel(
            index,
            title=f"[bold]{len(requirements)} functional requirements",
            border_style=MUTED,
        ),
    )
    return grid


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


def nfr_view(
    data: dict[str, Any], rationale: str | None, height: int, width: int
) -> RenderableType:
    nfrs = (data.get("nf_requirements") or {}).get("nf_requirements", [])
    table = Table.grid(padding=(0, 2))
    table.add_column(style=ACCENT, no_wrap=True)
    table.add_column(ratio=1)

    room = max(width - 20, 30)
    budget = height - 3 - (6 if rationale else 0)
    shown = 0
    for nfr in nfrs:
        fields = nfr_fields(nfr["text"])
        statement = short(fields.get("statement") or nfr["text"], room * 2)
        meta = Text()
        if fields.get("target value"):
            meta.append("target ", style=MUTED)
            meta.append(fields["target value"], style="bold")
        if fields.get("verification metric"):
            meta.append("  ·  verified by ", style=MUTED)
            meta.append(fields["verification metric"], style=MUTED)
        meta.truncate(room, overflow="ellipsis")
        cost = lines_for(statement, room) + (1 if meta else 0) + 1
        if shown and cost > budget:
            break
        budget -= cost
        table.add_row(fields.get("id", str(nfr["id"])), Group(Text(statement), meta))
        table.add_row("", "")
        shown += 1

    parts: list[RenderableType] = [
        Text(
            f"{len(nfrs)} performance non-functional requirements (ISO/IEC 25010 performance efficiency)",
            style="bold",
        ),
        Text(),
        table,
    ]
    if len(nfrs) > shown:
        parts.append(Text(f"… +{len(nfrs) - shown} more", style=MUTED))
    if rationale:
        parts.append(
            Panel(
                Text(short(rationale, (width - 6) * 3), style=MUTED),
                title="[bold]The model's rationale (from the trace)",
                border_style=MUTED,
            )
        )
    return Group(*parts)


# ── 6. your own stories ──────────────────────────────────────────────────────


def own_stories_input(scenario: Scenario) -> RenderableType:
    table = Table(box=box.SIMPLE_HEAD, expand=True, header_style="bold")
    table.add_column("id", style=ACCENT, no_wrap=True)
    table.add_column("Human-written user story", ratio=1)
    for story in scenario.own_stories:
        table.add_row(story.id, story.text)
    payload = {
        "prompt": scenario.own_stories_prompt,
        "text": "‹the same brief›",
        "user_stories": f"‹the {len(scenario.own_stories)} stories above, as {{id, text}} objects›",
    }
    return Group(
        Text(
            "Same endpoint, different request: we bring our own stories. Two are good, two are deliberately flawed.",
            style="bold",
        ),
        table,
        Panel(envelope(payload), title="[bold]POST /agent/", border_style=MUTED),
    )


def qus_table(data: dict[str, Any], ids: list[str]) -> Table:
    evaluation = data.get("evaluation") or {}
    table = Table(box=box.SIMPLE_HEAD, header_style="bold", expand=True)
    table.add_column("id", style=ACCENT, no_wrap=True)
    for criterion in QUS_CRITERIA:
        table.add_column(criterion.replace("_", "\n", 1), justify="center")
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


def own_stories_run(
    state: RunState,
    scenario: Scenario,
    features: dict[str, str],
    height: int,
    width: int,
) -> RenderableType:
    ids = [s.id for s in scenario.own_stories]
    plan: RenderableType
    if state.plan is None:
        plan = Spinner("dots", text=Text(" planning…", style=RUN))
    else:
        plan = Group(
            Text("The plan", style="bold"),
            Padding(pipeline(state.plan, features), (0, 0, 0, 2)),
        )
    parts: list[RenderableType] = [plan, llm_line(state)]
    if state.error:
        parts.append(error_panel(state.error))
    elif state.done and state.response:
        evaluation = state.response.get("evaluation") or {}
        parts.append(qus_table(state.response, ids))
        parts.append(
            Text.assemble(
                ("coverage of the brief ", MUTED),
                (f"{evaluation.get('coverage', 0):.0%}", "bold"),
                ("   correctness ", MUTED),
                (f"{evaluation.get('correctness', 0):.0%}", "bold"),
                (f"   · completed in {state.elapsed:.0f}s", MUTED),
            )
        )
    elif state.eval_chunks:
        parts.append(evaluation_progress(state, width))
    return Group(*parts)


# ── 7. out of scope ──────────────────────────────────────────────────────────


def off_topic_view(state: RunState, features: dict[str, str]) -> RenderableType:
    parts: list[RenderableType] = [
        Panel(
            Text(state.prompt, style="bold"), title="[bold]Request", border_style=MUTED
        ),
    ]
    if state.error:
        parts.append(error_panel(state.error))
    elif state.plan is None:
        parts.append(Spinner("dots", text=Text(" planning…", style=RUN)))
    else:
        parts.append(
            Group(
                Text("The plan", style="bold"),
                Padding(pipeline(state.plan, features), (0, 0, 1, 2)),
            )
        )
    if state.done and state.response is not None:
        produced = [key for key, value in state.response.items() if value]
        parts.append(
            Text(
                "Nothing was executed: no tool fits, and the response carries no artefacts."
                if not produced
                else f"Artefacts produced: {', '.join(produced)}",
                style="bold",
            )
        )
    return Group(*parts)


# ── 8. audience ──────────────────────────────────────────────────────────────


def audience_view(
    buffer: str,
    typing: bool,
    examples: list[str],
    history: list[tuple[str, list[str] | None, float]],
    features: dict[str, str],
) -> RenderableType:
    box_text = Text(buffer, style="bold")
    if typing:
        box_text.append("▌", style=RUN)
    parts: list[RenderableType] = [
        Text(
            "Ask KIO3 for a plan: the planner only decides, nothing is executed (POST /agent/plan).",
            style="bold",
        ),
        Panel(
            box_text, title="[bold]Your request", border_style=RUN if typing else MUTED
        ),
    ]
    if typing and not buffer:
        parts.append(Text("e.g.  " + "   ·   ".join(examples), style=MUTED))
    for prompt, plan, started in reversed(history[-2:]):
        if plan is None:
            parts.append(
                Spinner(
                    "dots",
                    text=Text(
                        f" planning “{short(prompt, 60)}”… {time.monotonic() - started:4.1f}s",
                        style=RUN,
                    ),
                )
            )
        else:
            parts.append(Text(f"“{short(prompt, 90)}”", style=MUTED))
            parts.append(Padding(pipeline(plan, features), (0, 0, 1, 2)))
    parts.append(
        Text("type a request + Enter  ·  empty Enter to continue", style=MUTED)
    )
    return Group(*parts)


# ── 9. closing ───────────────────────────────────────────────────────────────


def closing_view(runs: list[RunState], main: dict[str, Any] | None) -> RenderableType:
    llm_calls = sum(r.llm_done for r in runs)
    tokens_in = sum(
        r.input_tokens + (r.plan_tokens[0] if r.plan_tokens else 0) for r in runs
    )
    tokens_out = sum(
        r.output_tokens + (r.plan_tokens[1] if r.plan_tokens else 0) for r in runs
    )
    main = main or {}

    def count(key: str, inner: str) -> int:
        return len((main.get(key) or {}).get(inner, []))

    table = Table.grid(padding=(0, 3))
    table.add_column(justify="right", style=f"bold {OK}")
    table.add_column()
    table.add_row(str(count("user_stories", "user_stories")), "user stories")
    table.add_row(
        str(count("acceptance_criteria", "results")), "stories with acceptance criteria"
    )
    table.add_row(str(count("requirements", "requirements")), "functional requirements")
    table.add_row(
        str(count("nf_requirements", "nf_requirements")),
        "performance non-functional requirements",
    )
    table.add_row(str(len(runs)), "agent runs in this demo")
    table.add_row(
        str(llm_calls),
        f"LLM calls · {tokens(tokens_in)} tokens in · {tokens(tokens_out)} out",
    )

    takeaways = Text.assemble(
        ("One endpoint  ", ACCENT),
        ("POST /agent/ turns a request into a plan over registered tools\n", ""),
        ("Constrained   ", ACCENT),
        ("the planner can only choose tools that exist, or say it cannot help\n", ""),
        ("Inspectable   ", ACCENT),
        ("plan, working memory and every LLM call are observable live\n", ""),
        ("Extensible    ", ACCENT),
        ("a partner adds a capability by adding one @kiotool function", ""),
    )
    return Align.center(
        Group(
            Text("KIO3 · what we just saw", style=ACCENT, justify="center"),
            Text(),
            Align.center(table),
            Text(),
            Panel(takeaways, border_style=MUTED, padding=(1, 2)),
            Text(),
            Text("Thank you", style="bold", justify="center"),
        ),
        vertical="middle",
    )
