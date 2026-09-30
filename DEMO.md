# Running the KIO3 demo

How to run the `kio3` terminal demo from the `demo/plenary` branch. For every
command and key, see [`kio3_cli/README.md`](kio3_cli/README.md).

## What you need

- **uv**: <https://docs.astral.sh/uv/>. It installs Python 3.12 by itself.
- **Docker Desktop, running**: `kio3` starts PostgreSQL in a container on port
  `35431`.
- **An OpenAI API key** with access to `gpt-5.4` (the planner) and
  `gpt-5.4-mini` (the tools).
- **Optional, for wireframes only**: a `GEMINI_API_KEY` exported in the shell.
  The wireframe tool reads it from the environment, not from `.env`.
- **Internet access**, or a recorded session to replay (see below).
- **A large terminal**: full-screen, big font, at least 100×30 characters.

## Setup (once)

```bash
git clone git@github.com:ai4sweng/AI4SWENG-KIO3.git
cd AI4SWENG-KIO3
git checkout demo/plenary
uv sync
cp .env.template .env        # then set OPENAI_API_KEY in .env
```

Leave the rest of `.env` as it is. `DEMO_TRACE` can stay `"false"`: `kio3`
turns tracing on for the service it starts.

## Run

```bash
export GEMINI_API_KEY=...    # only if you want wireframes
uv run kio3
```

`kio3` checks `.env`, starts PostgreSQL, applies the migrations, starts KIO3
(log in `.kio3/server.log`), and opens a prompt. Type a request in plain
English, for example:

```
kio3 › Generate user stories for an app that lets people book gym classes
```

The planner proposes a plan. Press Enter to run it, press a number to switch a
step off, or press `n` to cancel. The run is shown live, then its outputs.
`/help` lists the commands. `/quit` or Ctrl-D stops KIO3.

PostgreSQL keeps running after you quit. To stop it:

```bash
docker compose -f docker/docker-compose.yml stop postgres-db
```

## Without network: replay

Every session is recorded in `.kio3/recordings/`. To play one back without
OpenAI, Docker or KIO3:

```bash
uv run kio3 --replay                 # the most recent session
uv run kio3 --replay FILE --speed 2
```

Rehearse once on the presentation laptop, so a recording of that rehearsal is
there as a fallback.

## If it does not start

| Message | Fix |
|---|---|
| `KIO3 is not configured: … copy .env.template to .env` | create `.env` (see Setup) |
| `set a real OPENAI_API_KEY` | put your key in `.env` |
| `Docker is not running` | start Docker Desktop and retry |
| `KIO3 stopped while starting` | read `.kio3/server.log` |
| a wireframe step fails with `GEMINI_API_KEY not found` | `export GEMINI_API_KEY=...` before `uv run kio3` |
