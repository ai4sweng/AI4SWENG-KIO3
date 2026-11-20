# kio3 · KIO3 from the terminal

`kio3` starts KIO3 and gives you a prompt. Type a request in plain English: the
planner proposes a plan, you confirm it (or switch steps off), and the screen
then shows, live, what the agent does (each tool running, the session filling
up, every LLM call, the evaluation matrix) and, when it is done, the outputs.

```
kio3 › Generate user stories for an app that lets people book gym classes
```

## Setup (once)

```bash
uv sync
cp .env.template .env        # set OPENAI_API_KEY
```

Docker must be running: `kio3` starts PostgreSQL in a container if it is not
already reachable.

## Start

```bash
uv run kio3
```

It checks the configuration, starts PostgreSQL (Docker), applies the database
migrations, starts the KIO3 service with tracing on (log in `.kio3/server.log`),
warms up the planner, and opens the prompt. Quitting (`/quit` or Ctrl-D) stops
the service; PostgreSQL keeps running for next time.

Use a full-screen terminal with a large font, at least 100×30 characters.

## At the prompt

Anything that does not start with `/` is a request. By default it goes through
a human-in-the-loop step:

1. `POST /agent/plan`: the planner proposes a plan, shown with what each tool does;
2. you press Enter to run it, number keys to switch steps off (and on again),
   or `n` to cancel;
3. `POST /agent/execute` runs exactly the confirmed plan, live.

`/mode auto` skips the confirmation (requests go straight to `POST /agent/`,
which plans and runs in one go); `/mode confirm` brings it back. The prompt
shows `(auto)` in that mode.

Unless you attach a text, the request itself is also the text the tools work
on, so a request can simply describe what you want and for what:

```
Generate user stories for an app that lets people book gym classes
Write the performance requirements for a web shop that must survive Black Friday
Evaluate the quality of the provided user stories
Book me a train ticket to Brussels            ← out of scope: the planner declines
```

| Command | Effect |
|---|---|
| `/mode [confirm\|auto]` | confirm each plan before it runs (default), or run directly |
| `/patience [off\|0-5\|low\|medium\|high]` | enrich each request into a brief before planning, asking at most N questions (off by default; low = 0, medium = 2, high = 5) |
| `/text` | attach an input text: paste it, then a line with only `.` |
| `/load FILE` | attach an input text from a file |
| `/stories FILE` | attach user stories (one per line, or a JSON list) for requests like "evaluate the provided user stories" |
| `/clear` | detach the text and the stories |
| `/plan REQUEST` | only ask the planner which tools it would use; nothing runs |
| `/tools` | what KIO3 can do, and how a request is handled |
| `/last` | browse the outputs of the last request again |
| `/save [FILE]` | save the last request, its plan and its outputs as JSON |
| `/help`, `/quit` | |

The prompt has history (↑) and line editing.

## Input prompt enrichment (`/patience`)

With `/patience N` set, a request that comes without an attached text is first
turned into an **enriched brief**, and that brief is the text the tools work on:

1. `POST /clarification/` checks the request against a six-slot brief template
   (product, who, what, why, rules & scope, constraints) and lists the gaps,
   each classified as **in-domain** (only the stakeholder can decide it),
   **technical** (an engineering default) or **inferable** (follows from the
   request or the domain);
2. the N in-domain gaps with the highest impact are asked at the prompt (Enter
   keeps the proposed default); every other gap is assumed or inferred;
3. `POST /clarification/brief` composes the brief, each value tagged
   `[given]`, `[asked]`, `[assumed]` or `[inferred]`; Enter goes on to the plan.

```
kio3 › /patience 2
kio3 (patience 2) › Build ShopLite, an online shop for small retailers. Customers buy products, retailers manage them.
```

`/patience 0` enriches without asking anything; `/patience off` sends requests
as they are. Recordings include the clarification and the answers, so a replay
shows them too.

## While a request runs, and after

| Screen | Keys |
|---|---|
| plan confirmation | Enter (or → PgDn) run · 1–9 switch a step off/on · n cancel |
| live view | Enter/q once it has completed · Ctrl-C stops following it |
| outputs, one page per output | ↑ ↓ PgUp PgDn scroll · ← → pages · Enter next page · q back to the prompt |

PgDn/PgUp scroll and then turn the page, so presentation clickers work.

## Offline fallback: record and replay

Every session is recorded in `.kio3/recordings/`. To show a recorded session
without network, OpenAI or KIO3:

```bash
uv run kio3 --replay                 # the most recent session
uv run kio3 --replay FILE --speed 2
```

Each Enter sends the next recorded request, which is shown with the original
timing and outputs. Rehearse once on the presentation laptop and keep that
recording.

## Other options

| Option | Effect |
|---|---|
| `--url URL` | use a KIO3 that is already running (it needs `DEMO_TRACE=true`) instead of starting one |
| `--port N` | port for the KIO3 started by `kio3` (default: a free one) |
| `--no-record` | do not record the session |

## Notes

- Switching off a step that a later step needs (e.g. the user stories before
  the acceptance criteria) makes `POST /agent/execute` answer with a clear
  error naming the tool and the missing input.
- Acceptance criteria are looked up by database id, so they are generated for
  stories KIO3 created itself, not for stories attached with `/stories`.
- Evaluation compares the stories with the text paragraph by paragraph: attach
  the source text (`/load`) when evaluating your own stories.
