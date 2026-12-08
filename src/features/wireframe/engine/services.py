"""
services.py
───────────
Business logic functions called by the API endpoints.

Each function encapsulates one operation. The API layer (api.py) handles
HTTP concerns (status codes, response formats); this module handles
the actual work (pipeline execution, file reads, rendering).
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Any

from loguru import logger

from .io.load import load_requirements_from_api, load_uiakb
from .pipeline.runner import run_pipeline
from .pipeline.types import PipelineConfig

if TYPE_CHECKING:
    from src.features.wireframe.schemas import GenerateWireframesIn

# Default paths — same as the ones used by the CLI
FEATURE_ROOT = Path(__file__).resolve().parents[1]
OUTPUT_DIR = Path("output")
AKB_DIR = FEATURE_ROOT / "data" / "akb"


def execute_pipeline(req: GenerateWireframesIn) -> dict[str, Any]:
    """
    Run the full wireframe generation pipeline.

    Receives the already-validated PipelineRequest from the endpoint.
    Returns a dict matching PipelineResponse schema.
    """
    # 1. Convert API requirements to FormalRequirement objects
    requirements = load_requirements_from_api(req)

    # 2. Load AKB entries
    try:
        akb_entries = load_uiakb(AKB_DIR)
    except FileNotFoundError:
        akb_entries = []

    # 3. Build pipeline config
    config = PipelineConfig(
        output_dir=OUTPUT_DIR,
        provider=req.provider,
        model_name=req.model,
        temperature=req.temperature,
        api_key=req.api_key,
        base_url=req.base_url,
        n_candidates=req.n_candidates,
        use_constraints=req.use_constraints,
        max_refinement_rounds=req.max_refinement_rounds,
    )
    logger.debug(f"Pipeline config: {config}")

    # 4. Execute pipeline
    artifacts = run_pipeline(requirements, akb_entries, config)

    # 5. Build response
    total_errors = sum(
        sum(1 for x in iss if x.severity == "error")
        for iss in artifacts.validation_issues
    )

    return {
        "run_id": artifacts.run_id,
        "n_wireframes": len(artifacts.wireframes),
        "n_diagrams": len(artifacts.diagrams_svg),
        "errors_total": total_errors,
        "output_dir": str(artifacts.output_dir / artifacts.run_id),
    }
