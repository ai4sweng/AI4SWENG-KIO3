# KIO3 demo · POST /agent/ by example

A presenter-paced terminal show: a few example requests are sent to the real
`POST /agent/` endpoint, one after the other. For each one the screen shows the
request, then live what happens inside (the planner's choice of tools, each
tool running, the session filling up, every LLM call, the evaluation matrix),
then the output. About 8–10 minutes.

The requests are in [`examples.toml`](examples.toml): an instruction, and
optionally a short sample text and user stories, exactly as sent to the
endpoint. Edit or replace them freely, then rehearse.

Every live run is recorded. `--replay` plays a recording back offline, with the
original timing and identical screens, for when the network, OpenAI or the
laptop setup fails at the venue.

## One-time setup

```bash
uv sync
cp .env.template .env      # set OPENAI_API_KEY, and DEMO_TRACE = "true"
```

`DEMO_TRACE=true` enables two read-only endpoints used by the show,
`GET /agent/tools` and `GET /agent/trace`. Without it they do not exist and
`POST /agent/` is unaffected either way.

## Before the plenary: rehearse and keep a fallback

1. Start KIO3 (next section) and run the show once end to end.
2. The run is saved under `demo/recordings/`. Keep a good one as the fallback:

   ```bash
   cp demo/recordings/show-<timestamp>.jsonl demo/fallback.jsonl
   ```

3. Check that the fallback plays: `uv run python -m demo --replay`.

Rehearse after any change to `examples.toml`: the planner's choices depend on
the exact wording of the instructions.

## On the day

Terminal 1, KIO3 (from the repository root):

```bash
docker compose -f docker/docker-compose.yml up -d postgres-db
uv run alembic upgrade head
uv run fastapi run main.py        # with DEMO_TRACE = "true" in .env
```

Terminal 2, the show (full screen, large font, at least 100×30 characters):

```bash
uv run python -m demo
```

The preflight checks that KIO3 is reachable, that tracing is on and that the
planner answers (this also warms it up), then waits for Enter.

If anything goes wrong, quit with `q` and play the recording instead:

```bash
uv run python -m demo --replay
```

## Keys

| Key | Action |
|---|---|
| Enter, Space, →, PageDown | next slide (presentation clickers send these) |
| ←, PageUp | previous slide (requests are not sent again) |
| q | quit |

On the *Ask the planner* slide you type a request and press Enter to see its
plan; an empty Enter moves on.

## Options

| Option | Effect |
|---|---|
| `--replay [FILE]` | play a recording (default `demo/fallback.jsonl`) |
| `--speed 2` | replay twice as fast |
| `--auto 8` | advance by itself every 8 s (unattended loop, e.g. a booth) |
| `--no-audience` | skip the *Ask the planner* slide |
| `--base-url URL` | KIO3 elsewhere than `http://localhost:8000` |
| `--examples FILE` | a different set of example requests |
| `--no-record` | do not record the live run |

## Slides

| Section | Slides |
|---|---|
| Intro | the tools registered with `@kiotool`, as the planner sees them; how a request is handled (plan → execute → respond) |
| Each example | the request → *Running*: plan, session, LLM calls and evaluation matrix, live → one slide per output the response contains |
| Try it | requests typed by the audience, plan only (`POST /agent/plan`) |
| Wrap-up | totals and takeaways |

The example requests in `examples.toml`:

1. **Write user stories**: instruction and a two-sentence text.
2. **Only the performance requirements**: the planner picks a single tool.
3. **Check existing user stories**: four stories sent with the request (two
   deliberately poor) are evaluated, nothing is generated.
4. **The full chain**: five tools in one request, with the evaluation matrix
   filling up live.
5. **Outside KIO3's scope**: the planner answers `unknown_tool`, nothing runs.

What to say on each slide: [SPEAKER_NOTES.md](SPEAKER_NOTES.md).
