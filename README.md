# AI4SWENG-KIO3

## How to start the demo

You need [uv](https://docs.astral.sh/uv/), Docker running, and an OpenAI API key.

```bash
uv sync
cp .env.template .env        # then set OPENAI_API_KEY in .env
uv run kio3
```

`uv run kio3` starts PostgreSQL (Docker), the migrations and the service, then
opens a prompt where each request to the agent is shown live while it is
processed, followed by its outputs. Requirements, replay without network and
troubleshooting: [`DEMO.md`](DEMO.md); full reference:
[`kio3_cli/README.md`](kio3_cli/README.md).

## Description

FastAPI microservice using a MVC-based architecture with feature slicing.

## Dependencies

Environment:

- *Docker*: used to containerize the application and backing services.

Core backend stack:

- *uv*: the Python package installer and resolver used for fast and reliable dependency management;
- *Python 3.12*: the core language version;
- *FastAPI*: the core web framework for routing, building APIs and OpenAPI generation.

Database:

- *PostgreSQL*: the relational database powering the microservice state;
- *SQLAlchemy*: the Python SQL toolkit and Object Relational Mapper;
- *Alembic*: lightweight database migrations tool for SQLAlchemy.

## How to run

### Local development

Below are the commands to bootstrap and run the application locally (app on the
host, Postgres in Docker).

Sync dependencies:

```bash
uv sync
```

Handle environment variables:

```bash
cp .env.template .env # then edit the file accordingly
```

Start only the database (from the repo root):

```bash
docker compose -f docker/docker-compose.yml up -d postgres-db
```

Run database migrations (this ensures your database schema is up-to-date with your models):

```bash
uv run alembic upgrade head
```

Start the microservice (development):

```bash
uv run fastapi dev
```

### Dockerized (full stack)

Runs everything in containers: Postgres, a one-shot migration job, and the
production server.

Make sure a `.env` exists with at least `LOG_LEVEL`, `API_KEY`, `API_KEY_HEADER`
and `OPENAI_API_KEY` (the database coordinates are supplied by Compose, so they
do **not** need to be in `.env`):

```bash
cp .env.template .env # then edit the file accordingly
```

Build the image and start the stack (from the repo root):

```bash
docker compose -f docker/docker-compose.yml up -d --build
```

Compose brings the services up in order: `postgres-db` becomes healthy →
`migrate` applies `alembic upgrade head` and exits → `server` starts once the
migration has completed successfully. The API is then available at
`http://localhost:8000` (interactive docs at `/docs`, health at `/health`).

Follow the server logs:

```bash
docker compose -f docker/docker-compose.yml logs -f server
```

Stop the stack (add `-v` to also drop the database volume):

```bash
docker compose -f docker/docker-compose.yml down
```

## Structure

### core

The `src/core` folder contains the base definitions and infrastructural code for the application:

- *App Lifecycle* (`lifespan.py`): handles startup and shutdown events for the FastAPI app.
- *Exception Handling* (`exceptions/`): common errors and custom exception schemas.
- *Logging* (`logging.py`): configured logging setup, routing application telemetry.
- *Database* (`database.py`): database engine, session makers, and base ORM classes.
- *Configuration* (`config.py`): environment loading, centralized Pydantic settings.
- *Dependencies* (`dependencies.py`): core FastAPI dependency injections (wiring abstract interfaces to concrete implementations).
- *Middlewares* (`middlewares/`) and *Authentication* (`authentication.py`).
- *Schemas (`schemas.py`)*: base or shared Pydantic models.
- *Prompts* (`prompts.py`): Jinja2 renderer factory shared by feature prompt packages.

### services

The `src/services` folder defines business capabilities and integrations shared across different features:

- **Interfaces (`interfaces.py`)**: abstract base classes and protocols declaring shared services interfaces. This relies on dependency inversion to decouple domain logic from specific integrations.
- **Concrete implementations**: contained inside relative folders (e.g., `llms/`, `repositories/`), providing specific engines or database access techniques.

Note: the final wiring to the routing layer is then done in the `src/core/dependencies.py` module.

### feature

The project uses a MVC-based architecture with feature slicing. This means the codebase is partitioned by domains/components rather than technical concerns (e.g., all models together vs. all controllers together). Each feature resides in its own folder under `src/features`.

#### Example (example feature) 

Code inside: `src/features/example_feature`

Standard structure:

- `router.py`: the FastAPI router definition tying paths to handler logic;
- `controller.py`: the Controller that orchestrates domain logic, requests data from services, and applies business rules. The controller also act as a Presenter;
- `handlers/`: specialized domain actions or specific sub-routines. As handlers **must not** rely on any HTTP specific feature or schema, they could be potentially shared between different feature controllers;
- `models.py`: data layer Models;
- `schemas.py`: schemas validating the feature request and response payloads;
- `prompts/`: Jinja2 templates rendered into LLM prompts via the shared renderer in `src/core/prompts.py`; reusable fragments live under `prompts/blocks/` and are pulled in with `{% include %}`;
- `structured_output.py`: Pydantic schemas guiding LLM structured-output generation.

Additional files are allowed where necessary.

Different implementations architecture are allowed inside the single modules in order to maximize development flexibility.

## AI agent guidance

[`AGENTS.md`](AGENTS.md) holds the guidance for AI coding agents (commands,
architecture, conventions) and is the single source of truth, following the
cross-tool `AGENTS.md` convention. `CLAUDE.md` is a symlink to it for Claude Code
compatibility, so both files always stay in sync — edit `AGENTS.md` only.

Note: the symlink relies on filesystem symlink support. On Windows, enable
`git config core.symlinks true` (and Developer Mode) before cloning, otherwise
`CLAUDE.md` will appear as a plain text file containing the link target.
