"""
schemas.py
──────────
Pydantic models that define the API contract (request/response bodies).

"""
from __future__ import annotations

from pydantic import BaseModel, Field


# ─── Request schemas ──────────────────────────────────────────────────────────

class RequirementIn(BaseModel):
    """A single formal requirement as received from the API client."""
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
    """Body for POST /wireframes — mirrors the CLI 'run' arguments."""
    requirements: list[RequirementIn]
    provider: str = "gemini"
    model: str = "gemini-2.5-flash"
    temperature: float = 0.4
    api_key: str | None = None
    n_candidates: int = 1
    use_constraints: bool = True
    max_refinement_rounds: int = 2


# ─── Response schemas ─────────────────────────────────────────────────────────

class PipelineResponse(BaseModel):
    """Summary returned after a successful pipeline run."""
    run_id: str
    n_wireframes: int
    n_diagrams: int
    errors_total: int
    output_dir: str
