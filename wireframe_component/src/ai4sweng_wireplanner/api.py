"""
api.py
──────
FastAPI REST layer for WirePlanner.

Exposes the same pipeline that the CLI uses, but via HTTP endpoints.
Run with:  uvicorn ai4sweng_wireplanner.api:app --host 0.0.0.0 --port 8000
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, Field

from .io.load import load_requirements, load_uiakb
from .pipeline.runner import run_pipeline
from .pipeline.types import PipelineConfig


# ─── App ──────────────────────────────────────────────────────────────────────

app = FastAPI(
    title="WirePlanner API",
    version="0.1.0",
    description=(
        "LLM-powered wireframe generator. "
        "Submit formal requirements and receive validated WireframeSpecs + SVG diagrams."
    ),
)

# Default paths — overridable via env/config in production
OUTPUT_DIR = Path("output")
AKB_DIR = Path("data/akb")


# ─── Request / Response schemas ───────────────────────────────────────────────

class RequirementIn(BaseModel):
    """Minimal representation of a formal requirement for the API."""
    id: str
    summary: str
    description: str
    type: str = "functional"
    priority: str = "must"
    actors: list[str] = Field(default_factory=list)
    scenario_steps: list[str] = Field(default_factory=list)
    acceptance_criteria: list[str] = Field(default_factory=list)
    tags: list[str] = Field(default_factory=list)


class PipelineRequest(BaseModel):
    """Body for POST /wireframes — mirrors CLI arguments."""
    requirements: list[RequirementIn]
    akb_path: str | None = Field(
        default=None,
        description="Path to UIAKB JSON file. If null, uses data/akb/ directory.",
    )
    provider: str = "gemini"
    model: str = "gemini-2.5-flash"
    temperature: float = 0.4
    api_key: str | None = None
    n_candidates: int = 1
    use_constraints: bool = True
    max_refinement_rounds: int = 2


class PipelineResponse(BaseModel):
    """Summary returned after a successful pipeline run."""
    run_id: str
    n_wireframes: int
    n_diagrams: int
    errors_total: int
    output_dir: str


class RenderRequest(BaseModel):
    """Body for POST /render — accepts a raw WireframeSpec dict."""
    spec: dict


# ─── Endpoints ────────────────────────────────────────────────────────────────

@app.get("/health")
def health():
    """Health check for Docker / load balancers."""
    return {"status": "ok"}


@app.post("/wireframes", response_model=PipelineResponse)
def create_wireframe(req: PipelineRequest):
    """
    Execute the full WirePlanner pipeline.

    Accepts a list of formal requirements as JSON and returns
    a summary with the run_id. Use GET /wireframes/{run_id}
    to retrieve the full results.
    """
    from .models.requirement_model import FormalRequirement

    # Parse requirements from the request body
    requirements = [
        FormalRequirement.model_validate(r.model_dump())
        for r in req.requirements
    ]

    # Load AKB entries
    akb_path = Path(req.akb_path) if req.akb_path else AKB_DIR
    try:
        akb_entries = load_uiakb(akb_path)
    except FileNotFoundError:
        akb_entries = []

    config = PipelineConfig(
        output_dir=OUTPUT_DIR,
        provider=req.provider,
        model_name=req.model,
        temperature=req.temperature,
        api_key=req.api_key,
        n_candidates=req.n_candidates,
        use_constraints=req.use_constraints,
        max_refinement_rounds=req.max_refinement_rounds,
    )

    try:
        artifacts = run_pipeline(requirements, akb_entries, config)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))

    total_errors = sum(
        sum(1 for x in iss if x.severity == "error")
        for iss in artifacts.validation_issues
    )

    return PipelineResponse(
        run_id=artifacts.run_id,
        n_wireframes=len(artifacts.wireframes),
        n_diagrams=len(artifacts.diagrams_svg),
        errors_total=total_errors,
        output_dir=str(artifacts.output_dir / artifacts.run_id),
    )


