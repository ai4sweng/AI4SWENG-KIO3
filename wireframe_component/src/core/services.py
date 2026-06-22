"""
services.py
───────────
Business logic functions called by the API endpoints.

Each function encapsulates one operation. The API layer (api.py) handles
HTTP concerns (status codes, response formats); this module handles
the actual work (pipeline execution, file reads, rendering).
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

# ── These imports will work once you move the pipeline modules into core/ ─────
# from core.models.wireframe_metamodel import WireframeSpec
from core.io.load import load_requirements_from_api, load_uiakb
from core.pipeline.types import PipelineConfig
from core.pipeline.runner import run_pipeline

# from core.diagram.wireframe_renderer import render_wireframe_svg

# Default paths — same as the ones used by the CLI
OUTPUT_DIR = Path("output")
AKB_DIR = Path("data/akb")


def execute_pipeline(req) -> dict:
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
        n_candidates=req.n_candidates,
        use_constraints=req.use_constraints,
        max_refinement_rounds=req.max_refinement_rounds,
    )
    print(f"Pipeline config: {config}")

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

