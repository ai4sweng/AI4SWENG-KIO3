"""
types.py
────────
Pipeline configuration and run artifact dataclasses.

"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from typing import Any
    from ..models.wireframe_model import WireframeSpec
    from ..models.requirement_model import FormalRequirement
    from ..akb.types import UIRetrievalHit
    from ..validation.wireframe_model_validation import WireframeValidationIssue


@dataclass
class PipelineConfig:
    """All tunable parameters for a WirePlanner pipeline run."""

    output_dir: Path
    run_id: str | None = None

    # LLM settings
    provider: str = "gemini"  # gemini | openai | groq | ollama | huggingface
    model_name: str = "gemini-2.5-flash"
    temperature: float = 0.4  # lower than ArchPlanner — less creative needed
    api_key: str | None = field(default=None, repr=False)  # keep keys out of logs
    base_url: str | None = None
    n_candidates: int = 1  # wireframes benefit less from diversity

    # Generation constraints
    use_constraints: bool = True  # JSON Schema constrained generation
    max_refinement_rounds: int = 2


@dataclass
class RunArtifacts:
    """Aggregates all outputs produced by a pipeline run."""

    run_id: str
    output_dir: Path

    # Inputs
    requirements: list[FormalRequirement]
    akb_hits: list[UIRetrievalHit]
    prompt: str

    # LLM outputs
    llm_raw_responses: list[str]

    # Processed outputs
    wireframes: list[WireframeSpec]
    initial_validation_issues: list[list[WireframeValidationIssue]]
    validation_issues: list[list[WireframeValidationIssue]]
    refinement_history: list[dict[str, Any]]

    # Rendered diagrams (SVG strings)
    diagrams_svg: list[str]

    # Metrics
    metrics: dict[str, Any]
