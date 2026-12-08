.DEFAULT_GOAL := help

DOCKER ?= docker
KIO_DUMMY_NETWORK ?= kio1-network
OLLAMA_BASE_URL ?= http://host.docker.internal:11434
export KIO_DUMMY_NETWORK
export OLLAMA_BASE_URL

COMPOSE := $(DOCKER) compose -f docker/docker-compose.kio1.yml

.PHONY: help build network run up server-build server-run logs status health stop down ollama-check test lint format

help: ## Show available Make targets
	@grep -E '^[a-zA-Z0-9_-]+:.*##' $(MAKEFILE_LIST) \
		| awk 'BEGIN {FS = ":.*##"}; {printf "  %-14s %s\n", $$1, $$2}'

build: ## Build the KIO3 Docker image
	$(COMPOSE) build

network: ## Create the shared KIO1 Docker network if missing
	$(DOCKER) network inspect "$(KIO_DUMMY_NETWORK)" >/dev/null 2>&1 || $(DOCKER) network create "$(KIO_DUMMY_NETWORK)"

run: network ## Start KIO3 + Postgres in the foreground (dev/debugging)
	$(COMPOSE) up --no-log-prefix --no-color

up: network ## Start KIO3 + Postgres detached in the background and wait until healthy
	$(COMPOSE) up -d --wait

server-build: build ## Build the server image (alias for build)

server-run: up ## Start KIO3 independently in the background (alias for up)

logs: ## Follow KIO3 stack logs
	$(COMPOSE) logs -f --no-log-prefix --no-color

status: ## Show running container status
	$(COMPOSE) ps

health: ## Verify the KIO3 /health endpoint from inside the container
	$(COMPOSE) exec -T kio3 python -c "import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=3).read().decode())"

ollama-check: ## Verify host Ollama connectivity from inside the KIO3 container
	$(COMPOSE) exec -T kio3 python -c "import os, urllib.request; print('Ollama:', urllib.request.urlopen(os.environ['OLLAMA_BASE_URL'] + '/api/tags', timeout=5).status)"

stop: ## Stop KIO3 containers without removing them
	$(COMPOSE) stop

down: ## Stop and remove KIO3 containers (preserves Postgres volume and external network)
	$(COMPOSE) down

test: ## Run the unit test suite via uv
	uv run pytest

lint: ## Run ruff linter and format check via uv
	uv run ruff check
	uv run ruff format --check

format: ## Format code via ruff
	uv run ruff format
