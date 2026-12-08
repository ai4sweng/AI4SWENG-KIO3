# Deploy KIO3 on `server` for KIO1 Integration

KIO3 runs as a self-contained Docker Compose stack (`postgres-db`, one-shot `migrate`, and `kio3`) on the same Docker host and shared Docker network as the KIO1 Orchestrator (`kio1-network` by default). It does not publish host ports and runs detached with `restart: unless-stopped`, so containers continue running independently after closing the SSH session.

No OpenAI API key is required. KIO3 supports swapping between a hosted API (**Groq**, default) and a local model (**Ollama**) via `.env`.

## 1. Prepare the checkout

Connect to the server. On the host you need Git, Make, Docker, and the Docker Compose plugin supporting `up --wait` (no host Python environment is needed).

```bash
git clone -b feat/kio1-integration https://github.com/ai4sweng/AI4SWENG-KIO3.git
cd AI4SWENG-KIO3
```

## 2. Configure `.env`

Copy `.env.template` to `.env` and pick **one** LLM backend:

```bash
cp .env.template .env
```

### Option 1 (default): Groq hosted API

Uses `qwen/qwen3.8-27b` for fast planning and `openai/gpt-oss-120b` for generation (splitting across two Groq models also doubles the free-tier TPM budget since limits are enforced per model):

```dotenv
LOG_LEVEL = "INFO"
API_KEY = "change-me"
API_KEY_HEADER = "X-API-Key"

LLM_PROVIDER = "groq"
LLM_MODEL = "openai/gpt-oss-120b"
PLANNER_PROVIDER = "groq"
PLANNER_MODEL = "qwen/qwen3.8-27b"
GROQ_API_KEY = "gsk_..."

KIO1_AGENT_ID = "KIO3"
# Optional shared bearer secret if KIO1 sends Authorization: Bearer <token>
# KIO1_BEARER_TOKEN = "..."
```

### Option 2: Local model via Ollama

No external API keys required. Pick a single model sized for the server's per-KIO VRAM budget (~5 GB / up to 10B parameters, e.g., `ministral-3:8b`, `qwen2.5:7b`, or `llama3.1:8b`) and leave `PLANNER_*` unset so Ollama only keeps one model loaded in VRAM. Pull it on the host Ollama daemon first (`ollama pull ministral-3:8b`):

```dotenv
LOG_LEVEL = "INFO"
API_KEY = "change-me"
API_KEY_HEADER = "X-API-Key"

LLM_PROVIDER = "ollama"
LLM_MODEL = "ministral-3:8b"

KIO1_AGENT_ID = "KIO3"
```

`docker/docker-compose.kio1.yml` maps `host.docker.internal:host-gateway` and sets `OLLAMA_BASE_URL=http://host.docker.internal:11434` automatically inside the container (override with `OLLAMA_BASE_URL=... make server-run` if Ollama runs on another address).

> **Note on Postgres variables:** `DATABASE_*` values are injected automatically by `docker/docker-compose.kio1.yml` so KIO3 uses its own internal Postgres container (`postgres-db:5432`).

## 3. Replace dummy `kio3` and start KIO3

If `kio1.dummy-kios` is currently running a dummy `kio3` container on `kio1-network`, stop and remove only the dummy `kio3` container so the real `kio3` service can claim the `kio3` DNS name:

```bash
# Run from the kio1.dummy-kios checkout (do NOT stop KIO1 or other dummy KIOs)
docker compose stop kio3 && docker compose rm -f kio3
```

Then from the `AI4SWENG-KIO3` checkout:

```bash
make server-build && make server-run
make status
```

- If KIO1 uses a non-default network name, export `KIO_DUMMY_NETWORK=<network-name>` before running Make targets.
- `make server-run` creates the external network if missing, runs Alembic migrations (`migrate`), starts `kio3` in the background (`-d --wait`), and waits until `/health` passes.
- Containers remain up after SSH logout and restart automatically on host reboot (`restart: unless-stopped`).

## 4. Verify connectivity

From the `AI4SWENG-KIO3` checkout:

```bash
make health
```

Expected response:

```json
{"status": "ok", "agent_id": "KIO3"}
```

If using Ollama, verify the container can reach the host Ollama daemon:

```bash
make ollama-check
```

To verify DNS and HTTP reachability from KIO1 (or another container on `kio1-network`):

```bash
docker exec kio1 python -c "import urllib.request; print(urllib.request.urlopen('http://kio3:8000/health', timeout=3).read().decode())"
```

KIO1 dispatches tasks to `http://kio3:8000/tasks` (the same DNS entry already used in `agents.dummy.json` for `KIO3`).

### Active KIO3 capabilities for the online demo

For the online demo, KIO3 enables only its one-shot text generation/evaluation capabilities (refinement tools and wireframe generation are intentionally disabled):

- `generate_user_stories`
- `generate_acceptance_criteria`
- `evaluate_user_stories`
- `generate_requirements`
- `generate_nf_requirements`

Update KIO3's entry in KIO1's `capabilities.json` accordingly (removing `generate_wireframes` and `refine_user_stories`) so the orchestrator only routes supported capabilities to KIO3.

## 5. Update, logs, and teardown

- **Update:** `git pull --ff-only && make server-build && make server-run && make status`
- **Switch model/provider:** edit `LLM_PROVIDER` / `LLM_MODEL` in `.env`, then run `make server-run` (recreates the `kio3` container with the new env).
- **Logs:** `make logs` (or `docker compose -f docker/docker-compose.kio1.yml logs -f kio3`)
- **Stop:** `make stop`
- **Remove containers (keeps Postgres data & shared network):** `make down`
