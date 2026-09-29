import asyncio
import json
from pathlib import Path
from typing import Any

import pytest
from rich.console import Console

from demo import views
from demo.backend import DemoError, ReplayBackend
from demo.examples import load_examples
from demo.show import Show
from demo.state import RunState

PLAN = ["generate_user_stories", "evaluate_user_stories"]

EVENTS: list[dict[str, Any]] = [
    {"event": "run_start", "tool": None, "session_id": "abc"},
    {"event": "session_write", "tool": None, "key": "text", "summary": "90 chars"},
    {"event": "plan_start", "tool": None, "model": "gpt-5.4"},
    {
        "event": "plan_end",
        "tool": None,
        "plan": PLAN,
        "seconds": 1.2,
        "input_tokens": 900,
        "output_tokens": 12,
    },
    {"event": "tool_start", "tool": "generate_user_stories"},
    {"event": "session_read", "tool": "generate_user_stories", "key": "text"},
    {
        "event": "llm_start",
        "tool": "generate_user_stories",
        "call_id": 1,
        "model": "gpt-5.4-mini",
    },
    {
        "event": "llm_end",
        "tool": "generate_user_stories",
        "call_id": 1,
        "ok": True,
        "input_tokens": 300,
        "output_tokens": 40,
    },
    {
        "event": "session_write",
        "tool": "generate_user_stories",
        "key": "user_stories",
        "summary": "2 items",
    },
    {
        "event": "tool_end",
        "tool": "generate_user_stories",
        "seconds": 2.0,
        "result": {
            "user_stories": [
                {"id": 7, "text": "As a user, I want A."},
                {"id": 8, "text": "As a user, I want B."},
            ]
        },
    },
    {"event": "tool_start", "tool": "evaluate_user_stories"},
    {
        "event": "eval_grid",
        "tool": "evaluate_user_stories",
        "chunks": ["P1", "P2"],
        "stories": [7, 8],
    },
    {
        "event": "eval_pair",
        "tool": "evaluate_user_stories",
        "chunk": 0,
        "story": 1,
        "match": True,
    },
    {
        "event": "eval_qus",
        "tool": "evaluate_user_stories",
        "story": 0,
        "result": {"atomic": True},
    },
]

RESPONSE: dict[str, Any] = {
    "user_stories": {
        "user_stories": [
            {"id": 7, "text": "As a user, I want A."},
            {"id": 8, "text": "As a user, I want B."},
        ]
    },
    "evaluation": {
        "coverage": 0.5,
        "correctness": 0.5,
        "matches": {"P1": ["As a user, I want B."], "P2": []},
        "qus_results": [
            ["As a user, I want A.", {c: True for c in views.QUS_CRITERIA}]
        ],
        "qus": {c: 0.5 for c in views.QUS_CRITERIA},
    },
    "acceptance_criteria": None,
    "requirements": None,
    "nf_requirements": {
        "nf_requirements": [
            {
                "id": 1,
                "text": "ID: PERF-NFR-001\nStatement: It shall be fast.\nTarget value: 1 ms",
            }
        ]
    },
}


def _state() -> RunState:
    state = RunState(prompt="p")
    for event in EVENTS:
        state.apply(event)
    return state


def test_run_state_folds_trace_events() -> None:
    state = _state()

    assert state.session_id == "abc"
    assert state.plan == PLAN
    assert [s.status for s in state.steps] == ["done", "running"]
    assert state.steps[0].llm_calls == 1
    assert state.steps[0].reads == ["text"] and state.steps[0].writes == [
        "user_stories"
    ]
    assert state.current is not None and state.current.tool == "evaluate_user_stories"
    assert (state.input_tokens, state.output_tokens) == (300, 40)
    assert state.session["user_stories"].writer == "generate_user_stories"
    assert state.eval_matrix == {(0, 1): True}
    assert state.eval_qus == {0: {"atomic": True}}
    assert (
        state.last_result is not None
        and state.last_result[0] == "generate_user_stories"
    )

    state.finish(RESPONSE)
    assert state.done and all(s.status == "done" for s in state.steps)


def test_nfr_fields_parses_the_template() -> None:
    fields = views.nfr_fields(
        "ID: PERF-NFR-001\nTitle: Search\nStatement: Search shall answer within 1 s.\nTarget value: <= 1 s"
    )
    assert fields["id"] == "PERF-NFR-001"
    assert fields["statement"] == "Search shall answer within 1 s."
    assert fields["target value"] == "<= 1 s"
    assert views.nfr_summary("plain text requirement") == "plain text requirement"


def test_examples_are_request_payloads() -> None:
    showcase = load_examples()

    assert showcase.examples
    assert showcase.audience_examples
    for example in showcase.examples:
        payload = example.payload
        assert payload["prompt"] == example.prompt
        assert set(payload) <= {"prompt", "text", "user_stories"}
        for story in payload.get("user_stories", []):
            assert set(story) == {"id", "text"}


def test_output_slides_are_skipped_when_the_response_lacks_them(
    tmp_path: Path,
) -> None:
    showcase = load_examples()
    recording = tmp_path / "empty.jsonl"
    recording.write_text("")
    show = Show(
        Console(),
        ReplayBackend(recording, speed=1),
        showcase,
        keys=None,  # type: ignore[arg-type]
        auto=None,
        audience=False,
    )
    slides = show.example_slides(1, showcase.examples[0])
    outputs = [s for s in slides if s.skip is not None]

    assert not any(s.skipped() for s in outputs)  # not decided while running

    state = _state()
    state.finish(RESPONSE)
    show.runs["example-1"] = state
    shown = [s.name for s in outputs if not s.skipped()]
    assert shown == [
        "Output · User stories",
        "Output · Quality evaluation",
        "Output · Performance requirements",
    ]


@pytest.mark.parametrize(("width", "height"), [(100, 30), (140, 40)])
def test_views_render_within_the_screen(width: int, height: int) -> None:
    showcase = load_examples()
    state = _state()
    body_height, body_width = height - 5, width - 2
    tools = {
        "planner_model": "gpt-5.4",
        "system_prompt": "…",
        "tools": [
            {"name": t, "description": f"{t} does things.", "feature": "user_story"}
            for t in [*PLAN, "unknown_tool"]
        ],
    }
    renderables = [
        views.toolbox({"status": "ok"}, tools, "live", body_height),
        views.how_it_works(tools, body_height, body_width),
        *(views.request_view(e, body_height) for e in showcase.examples),
        views.dashboard(state, body_height, body_width),
        views.stories_view(RESPONSE, body_height, body_width),
        views.evaluation_view(RESPONSE, state, body_width),
        views.nfr_view(RESPONSE, "because", body_height, body_width),
        views.closing_view([state]),
    ]
    console = Console(width=body_width, force_terminal=True)
    for renderable in renderables:
        with console.capture() as capture:
            console.print(renderable)
        assert capture.get().count("\n") <= height - 4


def test_replay_serves_recorded_calls_in_scene_order(tmp_path: Path) -> None:
    recording = tmp_path / "show.jsonl"
    records = [
        {"call": "health", "result": {"status": "ok"}},
        {
            "call": "plan",
            "label": "warmup",
            "prompt": "w",
            "result": ["unknown_tool"],
            "seconds": 0.0,
        },
        {
            "call": "run",
            "label": "example-1",
            "payload": {"prompt": "p"},
            "events": [{"dt": 0.0, "e": e} for e in EVENTS],
            "result": RESPONSE,
            "seconds": 0.0,
        },
        {
            "call": "run",
            "label": "example-2",
            "payload": {"prompt": "x"},
            "events": [],
            "error": "500 boom",
            "seconds": 0.0,
        },
    ]
    recording.write_text("\n".join(json.dumps(r) for r in records))
    backend = ReplayBackend(recording, speed=100)

    async def play() -> RunState:
        assert await backend.health() == {"status": "ok"}
        state = RunState(prompt="p")
        state.finish(await backend.run({"prompt": "p"}, "example-1", state.apply))
        with pytest.raises(DemoError, match="boom"):
            await backend.run({"prompt": "x"}, "example-2", state.apply)
        with pytest.raises(DemoError):
            await backend.run({"prompt": "p"}, "example-3", state.apply)
        return state

    state = asyncio.run(play())
    assert state.plan == PLAN and state.response == RESPONSE
