# KIO3 plenary demo

A presenter-paced terminal show that calls the real `POST /agent/` endpoint and
shows, live, what happens inside: the planner's choice of tools, each tool
running, the session (the agent's working memory) filling up, every LLM call,
and the evaluation matrix being computed. About 9 minutes.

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

Rehearse after any change to `demo/scenario.toml`: the planner's choices depend
on the exact wording of the prompts.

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
| ←, PageUp | previous slide (runs are not repeated) |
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
| `--scenario FILE` | a different brief and prompts (see `scenario.toml`) |
| `--no-record` | do not record the live run |

## Slides

| # | Slide | What happens |
|---|---|---|
| 1 | Toolbox | the tools registered with `@kiotool`, as the planner sees them |
| 2 | Input | the brief and the single request sent to `POST /agent/` |
| 3 | Planning | the request is sent; the planner's tool chain appears |
| 4 | Live execution | steps, session, LLM calls and the coverage matrix, live |
| 5–9 | Results | user stories, acceptance criteria, quality evaluation, functional and performance requirements |
| 10–11 | Your own stories | four human-written stories (two flawed) are evaluated only |
| 12 | Out of scope | an unrelated request: the planner answers `unknown_tool` |
| 13 | Ask the planner | requests from the audience, plan only |
| 14 | Wrap-up | numbers and takeaways |

What to say on each slide: [SPEAKER_NOTES.md](SPEAKER_NOTES.md).
