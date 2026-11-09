# AGENTS.md

This file provides guidance to AI coding agents (Claude Code, Cursor, GitHub
Copilot, Codex, Gemini CLI, and others) when working with code in this
repository. It is the single source of truth; `CLAUDE.md` is a symlink to this
file for Claude Code compatibility.

## Overview

KIO3 is a FastAPI microservice that turns natural-language requirements text into
structured software-engineering artifacts (user stories, acceptance criteria,
requirements) using LLMs, and exposes an agentic planner that chains these
capabilities together. It uses an MVC + feature-slicing architecture backed by
PostgreSQL.

## Commands

Dependency management and execution go through `uv` (Python 3.12).

```bash
uv sync                                                   # install/sync deps (incl. dev group)
docker compose -f docker/docker-compose.yml up -d postgres-db   # start only Postgres
uv run alembic upgrade head                               # apply migrations
uv run fastapi dev                                        # run app locally (host), reload on
uv run fastapi run main.py --port 8000                   # run app production-style
```

Full stack in containers (Postgres → one-shot `migrate` job → `server`):

```bash
docker compose -f docker/docker-compose.yml up -d --build
docker compose -f docker/docker-compose.yml down [-v]     # -v also drops the DB volume
```

Tests and linting:

```bash
uv run pytest                                             # all tests
uv run pytest tests/features/user_story                   # one feature's tests
uv run pytest tests/features/requirement/test_generate_requirements_handler.py::test_name
uv run ruff check                                         # lint
uv run ruff format                                        # format
```

Migrations:

```bash
uv run alembic revision --autogenerate -m "message"      # generate a migration from model changes
uv run alembic upgrade head
```

Note: a new feature's models must be imported in `alembic/env.py` for
autogenerate to detect them (see the existing model imports there).

## Configuration

All settings come from environment variables loaded into `Config`
(`src/core/config.py`) via pydantic-settings, read from `.env` (copy
`.env.template`). Required: `LOG_LEVEL`, `API_KEY`, `API_KEY_HEADER`,
`OPENAI_API_KEY`, and the `DATABASE_*` vars. Optional: `WIREFRAME_PROVIDER`
(`openai` by default, or `gemini`), `WIREFRAME_MODEL` and `GEMINI_API_KEY`, the
LLM used by wireframe generation when a request does not choose one.
`DATABASE_URL` is derived from the `DATABASE_*` parts. Under Docker Compose the
`DATABASE_*` values are injected by the compose file, so `.env` only needs the
app secrets. Access config via the `ConfigDep` FastAPI dependency or
`read_config()` (cached singleton).

## Typing & structural compliance

General expectations for code you add or modify:

- **Prefer typed Python.** Annotate function parameters, return values,
  attributes, and non-trivial locals. Favor precise types over `Any`, and use
  `T | None`, generics (e.g. `KioRequest[T]`), and the `Protocol` interfaces in
  `src/services/interfaces.py` where they fit. Leaving something untyped is fine
  when typing it is genuinely impractical (e.g. some dynamic metaprogramming).
  `# type: ignore` is acceptable for the occasional unavoidable case — just
  don't lean on it to paper over fixable issues.
- **Follow the established conventions.** Aim to fit new code into the
  architecture described below rather than introducing a parallel style: respect
  the `router → controller → handler → services` layering, keep new domains as
  feature slices under `src/features/<feature>/` with the standard file layout,
  prefer the `Protocol` interfaces and the DI aliases in
  `src/core/dependencies.py` over instantiating concretes directly, raise
  `KioException` subclasses for errors, and use the `KioRequest`/`KioResponse`
  envelopes for I/O.
- **Match the local idiom.** Mirror the naming, structure, and patterns of the
  surrounding code, and reuse existing helpers and base classes instead of
  reimplementing them.
- **Keep it clean.** Run `uv run ruff check` and `uv run ruff format` before
  considering a change done.

## Architecture

### Request flow

`main.py` builds the app, registers exception handlers and the `LoggingMiddleware`,
and mounts feature routers. The `user_story`, `requirement`, `nf_requirement` and
`wireframe` routers are guarded by `WithAuthentication` (API-key header check in
`src/core/authentication.py`); `health` and `agent` are open.

Each request flows: **router → controller → handler(s) → services**. Routers do
HTTP wiring only; controllers orchestrate domain logic and shape responses (they
also act as presenter); handlers are HTTP-agnostic domain actions and may be
reused across controllers; services are the shared integrations (LLMs,
repositories, session).

Requests/responses use the generic envelopes `KioRequest[T]` / `KioResponse[R]`
from `src/core/schemas.py` — the actual payload lives under `.payload` / `.data`.

### Feature slices (`src/features/<feature>/`)

Code is partitioned by domain, not technical layer. Standard files:
`router.py`, `controller.py`, `handlers/` (or a single handler module),
`models.py` (SQLAlchemy ORM), `schemas.py` (request/response Pydantic),
`structured_output.py` (Pydantic schemas guiding LLM structured output),
`prompts/` (Jinja2 templates; reusable fragments under `prompts/blocks/` pulled
in via `{% include %}`), and `tools.py` (agent tool registration — see below).
Internal structure may vary per feature where it helps.

### Dependency injection & services

`src/services/interfaces.py` declares `Protocol` interfaces (`ILLM`,
`ILLMFactory`, `ISession`, `I*Repository`). Concrete implementations live under
`src/services/` (`llms/`, `repositories/`, `session/`). The wiring from interface
to implementation happens **once** in `src/core/dependencies.py` as `Annotated[...,
Depends(Concrete)]` aliases (e.g. `LLMFactoryDep`, `UserStoryRepositoryDep`,
`SessionDep`). Controllers depend on these aliases, so swapping an implementation
is a one-line change there.

LLMs are obtained via `LLMFactory.get(provider, model)` — only `"openai"` is
currently supported; unknown providers raise `ValidationException`. Known
exception: the wireframe engine (`src/features/wireframe/engine/`, ported from
a standalone project) keeps its own OpenAI and Gemini clients, because it needs
raw JSON-schema constrained output and several candidates per call;
`GenerateWireframesHandler` passes it the provider, model and API key resolved
from `Config` (`WIREFRAME_*` settings).

`InMemorySession` is a mock (process-global dict) used to pass state (e.g. input
`text`, generated `user_stories`) between agent tool calls — not production-grade.

### Agent / kiotool (`src/kiotool/`)

An agentic planner-executor exposed at `/agent`. Any feature can publish a tool by
decorating an async `(deps: ToolDependencies, session_id: str) -> ...` function
with `@kiotool(name, description)` in its `tools.py`. At startup `discover_tools()`
imports every `src/features/<feature>/tools.py` so the decorators register tools
into `_TOOL_REGISTRY` / `TOOL_MAP`. The planning agent (pydantic-ai over OpenAI)
is built lazily and cached by `get_plan_agent()`; its `output_type` is a `Literal`
of the registered tool names, so it can only plan with existing tools. `POST
/agent/` plans then executes the tool chain (passing state via the session);
`POST /agent/plan` returns the plan only.

When adding a new agent-callable capability, add a `tools.py` entry — no central
registry edit is needed.

### Database

Async SQLAlchemy 2.0 + asyncpg. `src/core/database.py` defines the engine, the
`AsyncSessionLocal` sessionmaker, the declarative `Base`, and `get_db_session`
(`AsyncSessionDep`) which opens a transaction per request and maps DB errors to
`KioException`/`ServiceUnavailableException`. Repositories receive `AsyncSessionDep`
and contain all query logic. Migrations are managed by Alembic (`alembic/`).

### Errors & logging

All domain errors subclass `KioException` (`src/core/exceptions/base.py`) carrying
`code`/`type`/`message`/`details`; handlers in `src/core/exceptions/handlers.py`
serialize them into `KioErrorResponse`. Logging uses `loguru`, configured by
`setup_logging(LOG_LEVEL)` at import time in `main.py`.

## Testing notes

Tests live under `tests/` mirroring the `src/features/` layout. The pattern is to
override FastAPI dependencies with in-memory mocks via `app.dependency_overrides`
(keyed by the **concrete** class, e.g. `LLMFactory`, `UserStoryRepository`, and
`_with_authentication`) and drive the app with `TestClient` — see
`tests/conftest.py` (root `make_client`/`client` fixtures) and per-feature
`conftest.py`. Handlers are also unit-tested directly with hand-rolled doubles.
Async tests require an explicit `@pytest.mark.asyncio` marker.
