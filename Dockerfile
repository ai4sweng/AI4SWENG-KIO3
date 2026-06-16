# syntax=docker/dockerfile:1
# Start from the official uv image with Python 3.12 pre-installed.
FROM ghcr.io/astral-sh/uv:python3.12-bookworm-slim

WORKDIR /app

# Compile bytecode for faster startup and copy (instead of hardlink) since the
# cache and the project live on different layers/mounts.
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy

# Install dependencies first (without the project) so this layer is cached and
# only re-runs when uv.lock / pyproject.toml change.
RUN --mount=type=cache,target=/root/.cache/uv \
    --mount=type=bind,source=uv.lock,target=uv.lock \
    --mount=type=bind,source=pyproject.toml,target=pyproject.toml \
    uv sync --locked --no-install-project --no-dev

# Copy the application code and install the project itself.
COPY . /app
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --no-dev

# Put the project's virtualenv on PATH so `fastapi`, `alembic`, etc. are runnable.
ENV PATH="/app/.venv/bin:$PATH"

EXPOSE 8000

# Production server (entrypoint: main.py -> `app`). See
# https://fastapi.tiangolo.com/deployment/docker/
CMD ["fastapi", "run", "main.py", "--port", "8000"]
