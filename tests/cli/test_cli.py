import asyncio
import json
from pathlib import Path
from typing import Any

import pytest
from rich.console import Console

from kio3_cli import server, views
from kio3_cli.backend import Kio3Error, ReplayBackend
from kio3_cli.repl import Repl, describe_inputs, parse_stories, prompt_for
from kio3_cli.state import RunState

PLAN = ["generate_user_stories", "evaluate_user_stories"]
STORIES = [
    {"id": 7, "text": "As a user, I want A so that B."},
    {"id": 8, "text": "As a user, I want C so that D."},
]

EVENTS: list[dict[str, Any]] = [
    {"event": "run_start", "run": "r1", "tool": None, "session_id": "abc"},
    {
        "event": "session_write",
        "run": "r1",
        "tool": None,
        "key": "text",
        "summary": "90 chars",
    },
    {"event": "plan_start", "run": "r1", "tool": None, "model": "gpt-5.4"},
    {
        "event": "plan_end",
        "run": "r1",
        "tool": None,
        "plan": PLAN,
        "seconds": 1.2,
        "input_tokens": 900,
        "output_tokens": 12,
    },
    {"event": "tool_start", "run": "r1", "tool": "generate_user_stories"},
    {
        "event": "session_read",
        "run": "r1",
        "tool": "generate_user_stories",
        "key": "text",
    },
    {
        "event": "llm_start",
        "run": "r1",
        "tool": "generate_user_stories",
        "call_id": 1,
        "model": "gpt-5.4-mini",
    },
    {
        "event": "llm_end",
        "run": "r1",
        "tool": "generate_user_stories",
        "call_id": 1,
        "ok": True,
        "input_tokens": 300,
        "output_tokens": 40,
    },
    {
        "event": "session_write",
        "run": "r1",
        "tool": "generate_user_stories",
        "key": "user_stories",
        "summary": "2 items",
    },
    {
        "event": "tool_end",
        "run": "r1",
        "tool": "generate_user_stories",
        "seconds": 2.0,
        "result": {"user_stories": STORIES},
    },
    {"event": "tool_start", "run": "r1", "tool": "evaluate_user_stories"},
    {
        "event": "eval_grid",
        "run": "r1",
        "tool": "evaluate_user_stories",
        "chunks": ["P1", "P2"],
        "stories": [7, 8],
    },
    {
        "event": "eval_pair",
        "run": "r1",
        "tool": "evaluate_user_stories",
        "chunk": 0,
        "story": 1,
        "match": True,
    },
    {
        "event": "eval_qus",
        "run": "r1",
        "tool": "evaluate_user_stories",
        "story": 0,
        "result": {"atomic": True},
    },
]

RESPONSE: dict[str, Any] = {
    "user_stories": {"user_stories": STORIES},
    "evaluation": {
        "coverage": 0.5,
        "correctness": 0.5,
        "matches": {"P1": [STORIES[1]["text"]], "P2": []},
        "qus_results": [
            [STORIES[0]["text"], {c: True for c in views.QUS_CRITERIA}],
            [STORIES[1]["text"], {c: False for c in views.QUS_CRITERIA}],
        ],
        "qus": {c: 0.5 for c in views.QUS_CRITERIA},
    },
    "acceptance_criteria": None,
    "requirements": None,
    "nf_requirements": {
        "nf_requirements": [
            {
                "id": 1,
                "text": "ID: PERF-NFR-001\nTitle: Search\nStatement: Search shall answer within 1 s.\nTarget value: <= 1 s",
            }
        ]
    },
}


def _state() -> RunState:
    state = RunState(prompt="p")
    for event in EVENTS:
        state.apply(event)
    return state


def _render(renderable: Any, width: int = 100) -> str:
    console = Console(width=width, color_system=None)
    with console.capture() as capture:
        console.print(renderable)
    return capture.get()


def test_run_state_folds_trace_events() -> None:
    state = _state()

    assert state.session_id == "abc"
    assert state.plan == PLAN
    assert [s.status for s in state.steps] == ["done", "running"]
    assert state.steps[0].llm_calls == 1
    assert state.steps[0].reads == ["text"]
    assert state.steps[0].writes == ["user_stories"]
    assert state.current is not None and state.current.tool == "evaluate_user_stories"
    assert (state.input_tokens, state.output_tokens) == (300, 40)
    assert state.session["user_stories"].writer == "generate_user_stories"
    assert state.eval_matrix == {(0, 1): True}
    assert state.eval_qus == {0: {"atomic": True}}

    state.finish(RESPONSE)
    assert state.done and all(s.status == "done" for s in state.steps)


def test_output_pages_follow_the_response() -> None:
    state = _state()
    state.finish(RESPONSE)

    pages = views.output_pages(RESPONSE, state, 100)

    assert [title for title, _ in pages] == [
        "User stories",
        "Quality evaluation",
        "Performance requirements",
    ]
    text = "".join(_render(body) for _, body in pages)
    for story in STORIES:
        assert story["text"] in text
    assert "Search shall answer within 1 s." in text
    assert "8/8" in text and "0/8" in text  # per-story QUS scores


def test_output_pages_render_the_full_requirements() -> None:
    response = {
        "requirements": {
            "requirements": [
                {
                    "id": 1,
                    "ref": f"SW-FUNC-00{i}",
                    "title": f"Requirement {i}",
                    "description": "x " * 200,
                    "goal": "g",
                    "stakeholders": "s",
                    "preconditions": "pre",
                    "postconditions": "post",
                    "expected_behavior": "b",
                    "trigger": "t",
                    "inputs": "i",
                    "outputs": "o",
                }
                for i in range(1, 4)
            ]
        }
    }
    [(title, body)] = views.output_pages(response, RunState(prompt="p"), 100)

    text = _render(body)
    assert title == "Functional requirements"
    assert all(f"SW-FUNC-00{i}" in text for i in range(1, 4))
    assert text.count("x") >= 600  # nothing truncated: the pager scrolls


def test_dashboard_and_summary_render() -> None:
    state = _state()
    assert "evaluate_user_stories" in _render(
        views.dashboard(state, "text: the request itself", 30, 100)
    )
    state.finish(RESPONSE)
    summary = views.run_summary(1, state).plain
    assert "generate_user_stories → evaluate_user_stories" in summary
    assert "2 user stories" in summary


def test_scrolled_shows_a_window_of_lines() -> None:
    console = Console(width=40, color_system=None)
    lines = views.render_lines(console, "\n".join(f"line {i}" for i in range(10)), 40)

    text = _render(views.Scrolled(lines, offset=3, height=2), width=40)

    assert "line 3" in text and "line 4" in text
    assert "line 2" not in text and "line 5" not in text


def test_nfr_fields_parses_the_template() -> None:
    fields = views.nfr_fields(
        "ID: PERF-NFR-001\nTitle: Search\nStatement: Search shall answer within 1 s.\nTarget value: <= 1 s"
    )
    assert fields["id"] == "PERF-NFR-001"
    assert fields["statement"] == "Search shall answer within 1 s."
    assert fields["target value"] == "<= 1 s"


def test_parse_stories_from_lines_and_json() -> None:
    lines = (
        "- As a user, I want A.\n\n2. As a user, I want B.\n* As a user, I want C.\n"
    )
    assert parse_stories(lines, is_json=False) == [
        {"id": "S1", "text": "As a user, I want A."},
        {"id": "S2", "text": "As a user, I want B."},
        {"id": "S3", "text": "As a user, I want C."},
    ]

    as_json = json.dumps(
        ["As a user, I want A.", {"id": "X9", "text": "As a user, I want B."}]
    )
    assert parse_stories(as_json, is_json=True) == [
        {"id": "S1", "text": "As a user, I want A."},
        {"id": "X9", "text": "As a user, I want B."},
    ]


def test_describe_inputs() -> None:
    assert describe_inputs({"prompt": "p", "text": "p"}) == "text: the request itself"
    described = describe_inputs(
        {"prompt": "p", "text": "a\n\nb", "user_stories": [{"id": "S1", "text": "s"}]},
        "notes.txt",
    )
    assert described == "text: notes.txt, 2 paragraphs, 4 characters · user stories: 1"


def test_replay_steps_skip_the_warmup_and_keep_the_order(tmp_path: Path) -> None:
    recording = tmp_path / "session.jsonl"
    records = [
        {"call": "health", "result": {"status": "ok"}},
        {
            "call": "plan",
            "label": "warmup",
            "prompt": "w",
            "result": ["x"],
            "seconds": 0,
        },
        {
            "call": "run",
            "label": "step-1",
            "payload": {"prompt": "first", "text": "first"},
            "events": [{"dt": 0.0, "e": e} for e in EVENTS],
            "result": RESPONSE,
            "seconds": 0.0,
        },
        {
            "call": "plan",
            "label": "step-2",
            "prompt": "second",
            "result": PLAN,
            "seconds": 0,
        },
        {
            "call": "run",
            "label": "step-3",
            "payload": {"prompt": "third"},
            "events": [],
            "error": "500 boom",
            "seconds": 0.0,
        },
    ]
    recording.write_text("\n".join(json.dumps(r) for r in records))
    backend = ReplayBackend(recording, speed=100)

    steps = backend.steps()
    assert [(s.call, s.label, s.prompt) for s in steps] == [
        ("run", "step-1", "first"),
        ("plan", "step-2", "second"),
        ("run", "step-3", "third"),
    ]

    async def play() -> RunState:
        state = RunState(prompt="first")
        state.finish(await backend.run(steps[0].payload, "step-1", state.apply))
        assert await backend.plan("second", "step-2") == PLAN
        with pytest.raises(Kio3Error, match="boom"):
            await backend.run(steps[2].payload, "step-3", state.apply)
        return state

    state = asyncio.run(play())
    assert state.plan == PLAN and state.response == RESPONSE


def test_read_config_rejects_the_template_api_key(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "openai-api-key")
    with pytest.raises(Kio3Error, match="OPENAI_API_KEY"):
        server.read_config()


def test_free_port_is_bindable() -> None:
    port = server.free_port()
    assert 1024 < port < 65536
    assert not server.port_open("127.0.0.1", port, timeout=0.2)


TOOLS = {
    "planner_model": "gpt-5.4",
    "tools": [
        {"name": name, "description": f"{name} does things.", "feature": "f"}
        for name in [*PLAN, "unknown_tool"]
    ],
}


def test_selected_plan_drops_the_switched_off_steps() -> None:
    plan = ["a", "b", "c"]
    assert views.selected_plan(plan, set()) == plan
    assert views.selected_plan(plan, {2}) == ["a", "c"]
    assert views.selected_plan(plan, {1, 2, 3}) == []


def test_confirm_view_shows_the_proposal_and_the_switched_off_steps() -> None:
    def render(proposal: list[str] | None, off: set[int]) -> str:
        return _render(
            views.confirm_view(
                "p", "text: the request itself", TOOLS, proposal, off, "gpt", None, 100
            )
        )

    assert "gpt" in render(None, set())  # still planning
    shown = render(PLAN, {2})
    assert "[x]" in shown and "[ ]" in shown
    assert "1 of 2 steps will run" in shown
    assert "switch one on" in render(PLAN, {1, 2})
    assert "nothing to run" in render(["unknown_tool"], set())


def test_prompt_shows_the_mode() -> None:
    assert "(auto)" in prompt_for("auto")
    assert "(auto)" not in prompt_for("confirm")


def test_replay_pairs_a_proposal_with_its_confirmed_run(tmp_path: Path) -> None:
    recording = tmp_path / "session.jsonl"
    records = [
        {"call": "plan", "label": "step-1-proposal", "prompt": "p", "result": PLAN},
        {
            "call": "run",
            "label": "step-1",
            "endpoint": "/agent/execute",
            "payload": {"prompt": "p", "text": "p", "plan": PLAN[:1]},
            "events": [],
            "result": RESPONSE,
            "seconds": 0.0,
        },
        # confirmation cancelled: a proposal without a run
        {"call": "plan", "label": "step-2-proposal", "prompt": "q", "result": PLAN},
    ]
    recording.write_text("\n".join(json.dumps(r) for r in records))

    steps = ReplayBackend(recording, speed=100).steps()

    assert [(s.call, s.label, s.proposal) for s in steps] == [
        ("run", "step-1", "step-1-proposal")
    ]


def test_confirmed_runs_are_marked() -> None:
    state = RunState(prompt="p")
    state.apply({"event": "plan_end", "run": "r", "plan": PLAN, "confirmed": True})
    state.finish(RESPONSE)

    assert state.plan_confirmed
    assert "confirmed by the user" in _render(views.steps_panel(state))
    assert "confirmed:" in views.run_summary(1, state).plain


CLARIFICATION = {
    "prompt": "Build ShopLite, an online shop.",
    "patience": 1,
    "stated": [{"slot": "product", "text": "ShopLite, an online shop"}],
    "gaps": [
        {
            "id": "G1",
            "slot": "rules_scope",
            "kind": "in_domain",
            "impact": "high",
            "topic": "Payment methods",
            "question": "Which payment methods?",
            "assumption": "card only",
            "action": "ask",
        },
        {
            "id": "G2",
            "slot": "constraints",
            "kind": "technical",
            "impact": "medium",
            "topic": "Platform",
            "question": "Web or mobile?",
            "assumption": "responsive web app",
            "action": "assume",
        },
    ],
}
BRIEF = {
    "brief": "Project brief for the request: Build ShopLite, an online shop.",
    "items": [
        {"slot": "product", "text": "ShopLite, an online shop", "source": "given"},
        {
            "slot": "rules_scope",
            "text": "Payment methods: card and PayPal",
            "source": "asked",
        },
        {
            "slot": "constraints",
            "text": "Platform: responsive web app",
            "source": "assumed",
        },
    ],
}


def test_prompt_shows_the_patience() -> None:
    assert "patience 2" in prompt_for("confirm", 2)
    assert "(auto, patience 0)" in prompt_for("auto", 0)
    assert "patience" not in prompt_for("confirm")


def test_clarification_and_brief_views_render() -> None:
    shown = _render(views.clarification_view(CLARIFICATION, 100))
    assert "in-domain" in shown and "ask you" in shown
    assert "assume: responsive web app" in shown
    brief = _render(views.brief_view(BRIEF))
    assert "Payment methods: card and PayPal [asked]" in brief
    assert "(nothing specified)" in brief  # e.g. the Why slot


def test_replay_shows_the_recorded_clarification(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    recording = tmp_path / "session.jsonl"
    records = [
        {"call": "clarify", "label": "step-1", "result": CLARIFICATION, "seconds": 0},
        {
            "call": "brief",
            "label": "step-1",
            "answers": {"G1": "card and PayPal"},
            "result": BRIEF,
        },
    ]
    recording.write_text("\n".join(json.dumps(r) for r in records) + "\n")
    backend = ReplayBackend(recording, speed=100)
    console = Console(width=100, color_system=None, record=True)
    monkeypatch.setattr("builtins.input", lambda *_: "")

    with asyncio.Runner() as runner:
        repl = Repl(console, backend, runner, replay_steps=[])
        assert repl.backend.recorded("clarify", "step-1") is not None  # type: ignore[attr-defined]
        brief = repl.clarify(CLARIFICATION["prompt"], "step-1")

    assert brief == BRIEF["brief"]
    shown = console.export_text()
    assert "Which payment methods?" in shown
    assert "› card and PayPal" in shown  # the recorded answer, not typed again
    assert backend.records == []  # both calls consumed
