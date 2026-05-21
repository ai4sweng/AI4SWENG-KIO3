# AI4SWEng — WirePlanner

**WirePlanner** is an LLM-powered wireframe generator that transforms formal software requirements into structured wireframe specifications, rendered as SVG flow diagrams.


## What it generates

Given a set of formal requirements, WirePlanner produces:
- A **WireframeSpec** — the structured model describing all screens, components, widgets, and navigation flows
- **SVG diagrams** — low-fidelity wireflow diagrams showing screen cards and navigation arrows
- **Validation reports** — structural and semantic issues detected in the generated spec
- **Traceability artifacts** — links from requirements to screens

## Pipeline

```
Requirements JSON → [1. Retrieve UIAKB] → [2. Assemble Prompt] → [3. LLM Generation]
    → [4. Parse + Validate] → [5. Refinement Loop] → [6. Render SVG] → [7. Save Artifacts]
```

| Step | Description |
|------|-------------|
| 1. Retrieve | Score and select relevant UI patterns from the UIAKB (Jaccard + tag overlap) |
| 2. Prompt | Assemble the generation prompt with requirements, AKB context, and JSON Schema |
| 3. Generate | Call the LLM with constrained JSON output for n candidates |
| 4. Validate | Parse JSON + run structural (Pydantic) and semantic (referential integrity) checks |
| 5. Refine | Re-prompt the LLM with specific error lists until validation passes (max N rounds) |
| 6. Render | Convert each valid WireframeSpec to SVG via topological layout + arrow routing |
| 7. Save | Persist all artifacts (JSON, SVG, prompts, metrics) to `output/<run_id>/` |

## Quickstart

### Option 1: CLI

```bash
pip install -e ".[dev]"

export GEMINI_API_KEY="your-key-here"

wireplanner run \
  --requirements data/examples/requirements_min.json \
  --out ./output \
  --provider gemini \
  --model gemini-2.5-flash \
  --refinement-rounds 2
```

Render a previously generated wireframe:

```bash
wireplanner render --spec output/<run_id>/wireframes.json --index 0 --out wireframe.svg
```

### Option 2: REST API (Docker)

```bash
export GEMINI_API_KEY="your-key-here"

docker compose up --build
```

The API will be available at:
- **http://localhost:8000/docs** — Swagger UI (interactive endpoint testing)
- **http://localhost:8000/health** — Health check

### Option 3: REST API (local uvicorn)

```bash
pip install -e .
export GEMINI_API_KEY="your-key-here"

uvicorn ai4sweng_wireplanner.api:app --host 127.0.0.1 --port 8000
```

## API Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| `GET` | `/health` | Health check |
| `POST` | `/wireframes` | Execute the full pipeline. Returns `run_id` + summary |


### Example request (POST /wireframes)

```json
{
  "requirements": [
    {
      "id": "REQ-001",
      "summary": "Product Catalog Browsing",
      "description": "Users shall be able to browse a paginated list of products filtered by category and price.",
      "type": "functional",
      "priority": "must",
      "actors": ["User"],
      "scenario_steps": [
        "1. User navigates to the product listing screen.",
        "2. User applies category and price filters.",
        "3. System shows matching products in a grid.",
        "4. User clicks a product card to view its detail."
      ],
      "acceptance_criteria": [
        "Product listing shows at least a product image, name, and price.",
        "Filters update the list without a full page reload.",
        "Clicking a product navigates to the product detail screen."
      ],
      "tags": ["catalog", "search", "filtering", "e-commerce"]
    },
    {
      "id": "REQ-002",
      "summary": "Shopping Cart Management",
      "description": "Users shall be able to add products to a cart, view cart contents, and proceed to checkout.",
      "type": "functional",
      "priority": "must",
      "actors": ["User"],
      "scenario_steps": [
        "1. User clicks 'Add to Cart' on a product detail screen.",
        "2. User navigates to the cart screen.",
        "3. User reviews items and clicks 'Checkout'.",
        "4. User is redirected to the checkout screen."
      ],
      "acceptance_criteria": [
        "Cart shows all added items with quantity and total price.",
        "User can remove items from the cart.",
        "Checkout button navigates to the checkout screen."
      ],
      "tags": ["cart", "checkout", "e-commerce"]
    }
  ],
  "provider": "gemini",
  "model": "gemini-2.5-flash",
  "temperature": 0.4,
  "n_candidates": 1,
  "max_refinement_rounds": 2
}
```

## Project Structure

```
AI4SWeng-WirePlanner/
├── src/ai4sweng_wireplanner/
│   ├── cli.py               ← CLI entry point (run, render)
│   ├── api.py               ← FastAPI REST layer
│   ├── models/              ← Pydantic metamodel (WireframeSpec, FormalRequirement)
│   ├── pipeline/            ← Orchestration (runner, steps, types)
│   ├── validation/          ← Structural + semantic validation
│   ├── llm/                 ← LLM clients (Gemini, OpenAI, HuggingFace) + prompts
│   ├── akb/                 ← UI pattern knowledge base retrieval
│   ├── diagram/             ← SVG renderer (topological layout, Bezier arrows)
│   └── io/                  ← Load requirements / save artifacts
├── data/
│   ├── akb/                 ← UI Architecture Knowledge Base entries (JSON)
│   └── examples/            ← Sample requirement files for testing
├── test/                    ← pytest test suite 
├── Dockerfile               ← Production container image
├── compose.yaml             ← Docker Compose (port 8000, volumes for output + data)
└── pyproject.toml           ← Package metadata + dependencies
```

## Configuration

### Environment variables

| Variable | Required | Description |
|----------|----------|-------------|
| `GEMINI_API_KEY` | For Gemini provider | Google AI Studio API key |
| `OPENAI_API_KEY` | For OpenAI provider | OpenAI API key |
| `HUGGINGFACE_API_KEY` | For HF provider | HuggingFace token (optional for public models) |

Keys can also be passed per-request via the `api_key` field in the request body or `--api-key` CLI flag.

### CLI flags

| Flag | Default | Description |
|------|---------|-------------|
| `--provider` | `gemini` | LLM provider (`gemini`, `openai`, `huggingface`) |
| `--model` | `gemini-2.5-flash` | Model name |
| `--temp` | `0.4` | Sampling temperature |
| `--n` | `1` | Number of candidates to generate |
| `--refinement-rounds` | `2` | Max refinement iterations per candidate |
| `--no-constraints` | `false` | Disable JSON Schema constrained generation |
| `--akb` | `None` | Path to UIAKB file (uses `data/akb/` if omitted) |

## Technology Stack

| Concern | Technology |
|---|---|
| Language | Python 3.11+ |
| Data modeling | Pydantic v2 (strict models) |
| LLM providers | Google Gemini, OpenAI, HuggingFace (local) |
| Diagram rendering | SVG via `drawsvg` |
| REST API | FastAPI + uvicorn |
| Container | Docker |
| CLI | argparse |
| Testing | pytest |
| Packaging | pyproject.toml (setuptools) |

## Running tests

```bash
pip install -e ".[dev]"
python -m pytest test/ -v
```
