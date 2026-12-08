"""
runner.py
─────────
Pipeline orchestrator — mirrors ArchPlanner's runner.py in structure.
Coordinates all steps, handles incremental checkpointing, and returns
a RunArtifacts object.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import TYPE_CHECKING

from loguru import logger

from .types import PipelineConfig, RunArtifacts
from .steps import (
    retrieve_step,
    prompt_step,
    generation_step,
    processing_step,
    refinement_step,
    diagram_step,
)
from ..io.save import ensure_run_dir, save_run_artifacts

if TYPE_CHECKING:
    from ..models.requirement_model import FormalRequirement
    from ..models.akb_model import UIAKBEntry


def run_pipeline(
    requirements: list[FormalRequirement],
    akb_entries: list[UIAKBEntry],
    config: PipelineConfig,
) -> RunArtifacts:
    """
    Execute the full WirePlanner pipeline.

    Steps:
        0. Setup      — generate run_id, create output directory
        1/7. Retrieve  — score and select relevant UIAKB entries
        2/7. Prompt    — assemble the LLM prompt
        3/7. Generate  — call the LLM for n_candidates wireframes
        4/7. Process   — parse JSON + validate (structure + semantics)
        5/7. Refine    — iterative error correction loop
        6/7. Render    — generate SVG diagrams
        7/7. Save      — persist all artifacts to output_dir/<run_id>/
    """
    # ── 0. Setup ──────────────────────────────────────────────────────────────
    run_id = config.run_id or (
        f"run_{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}"
        f"_{uuid.uuid4().hex[:8]}"
    )
    logger.info(f">>> Starting WirePlanner pipeline run: {run_id}")
    run_dir = ensure_run_dir(config.output_dir, run_id)
    logger.info(f"    Checkpoint directory: {run_dir}")

    # ── 1. Retrieve ────────────────────────────────────────────────────────────
    logger.info(
        f"--- Step 1/7: Retrieving UIAKB context ({len(requirements)} requirements)..."
    )
    hits = retrieve_step(requirements, akb_entries)
    logger.info(f"    Found {len(hits)} relevant UI patterns.")

    # ── 2. Prompt ──────────────────────────────────────────────────────────────
    logger.info("--- Step 2/7: Assembling LLM prompt...")
    prompt = prompt_step(requirements, hits)

    # ── 3. Generate ────────────────────────────────────────────────────────────
    logger.info(
        f"--- Step 3/7: Generating {config.n_candidates} candidate(s) via "
        f"{config.provider} ({config.model_name})..."
    )
    from ..llm.client import GeminiClient, OpenAIClient, HuggingFaceClient

    if config.provider == "openai":
        client = OpenAIClient(
            model_name=config.model_name,
            api_key=config.api_key,
            base_url=config.base_url,
        )
    elif config.provider == "groq":
        client = OpenAIClient(
            model_name=config.model_name,
            api_key=config.api_key,
            base_url=config.base_url or "https://api.groq.com/openai/v1",
            schema_mode="none",
            supports_n=False,
        )
    elif config.provider == "ollama":
        client = OpenAIClient(
            model_name=config.model_name,
            api_key=config.api_key or "ollama",
            base_url=config.base_url or "http://localhost:11434/v1",
            schema_mode="json_schema",
            supports_n=False,
        )
    elif config.provider == "huggingface":
        client = HuggingFaceClient(model_name=config.model_name, api_key=config.api_key)
    else:
        client = GeminiClient(model_name=config.model_name, api_key=config.api_key)

    raw_responses = generation_step(
        client,
        prompt,
        n=config.n_candidates,
        temperature=config.temperature,
        use_constraints=config.use_constraints,
    )
    logger.info(f"    Received {len(raw_responses)} response(s).")

    # ── 4. Process ────────────────────────────────────────────────────────────
    logger.info("--- Step 4/7: Parsing and validating candidates...")
    wireframes, issues = processing_step(raw_responses)
    initial_issues = [list(iss) for iss in issues]

    for i, iss in enumerate(issues):
        n_err = sum(1 for x in iss if x.severity == "error")
        status = "OK" if n_err == 0 else "FAIL"
        logger.info(
            f"    Candidate {i}: {status} ({n_err} errors, {len(iss) - n_err} warnings)"
        )

    # ── 5. Refine ─────────────────────────────────────────────────────────────
    refinement_history: list[dict] = []
    max_rounds = config.max_refinement_rounds

    if max_rounds > 0:
        logger.info(f"--- Step 5/7: Refinement loop (max {max_rounds} round(s))...")
        for i in range(len(raw_responses)):
            current_raw = raw_responses[i]
            current_issues = issues[i]
            errors = [x for x in current_issues if x.severity == "error"]

            for rnd in range(max_rounds):
                if not errors:
                    break
                logger.info(
                    f"    Refining candidate {i} — round {rnd + 1} "
                    f"({len(errors)} error(s))..."
                )
                entry: dict = {
                    "candidate_index": i,
                    "round": rnd + 1,
                    "errors_before": [
                        {"layer": e.layer, "path": e.path, "message": e.message}
                        for e in errors
                    ],
                }
                refined_raw = refinement_step(
                    client,
                    current_raw,
                    errors,
                    temperature=config.temperature,
                    use_constraints=config.use_constraints,
                )
                refined_wfs, refined_iss_list = processing_step([refined_raw])
                if refined_wfs:
                    new_issues = refined_iss_list[0]
                    new_errors = [x for x in new_issues if x.severity == "error"]
                    logger.info(f"      Errors: {len(errors)} → {len(new_errors)}")
                    entry["success"] = True
                    entry["errors_after"] = [
                        {"layer": e.layer, "path": e.path, "message": e.message}
                        for e in new_errors
                    ]
                    raw_responses[i] = refined_raw
                    issues[i] = new_issues
                    current_raw = refined_raw
                    current_issues = new_issues
                    errors = new_errors
                else:
                    logger.warning(
                        "      Refinement produced unparseable JSON — keeping current."
                    )
                    entry["success"] = False
                    entry["errors_after"] = entry["errors_before"]
                refinement_history.append(entry)

            if errors:
                logger.warning(
                    f"    Candidate {i}: still {len(errors)} error(s) after refinement."
                )
    else:
        logger.info("--- Step 5/7: Refinement skipped (rounds=0).")

    # Re-parse final raw responses to rebuild wireframes list
    wireframes, issues = processing_step(raw_responses)

    unresolved = [
        i for i, iss in enumerate(issues) if any(x.severity == "error" for x in iss)
    ]
    if unresolved:
        logger.warning(f"    {len(unresolved)} candidate(s) still have errors.")

    # ── 6. Render ─────────────────────────────────────────────────────────────
    logger.info(f"--- Step 6/7: Rendering {len(wireframes)} SVG diagram(s)...")
    svgs = diagram_step(wireframes)
    logger.info(f"    Rendered {len(svgs)} SVG(s).")

    # ── 7. Metrics + Artifacts ────────────────────────────────────────────────
    n_total_errors = sum(sum(1 for x in iss if x.severity == "error") for iss in issues)
    metrics: dict = {
        "n_requested": config.n_candidates,
        "n_generated": len(raw_responses),
        "n_parsed": len(wireframes),
        "valid_structure_rate": len(wireframes) / max(1, len(raw_responses)),
        "total_errors_after_refinement": n_total_errors,
        "refinement_rounds_max": max_rounds,
        "refinement_rounds_total": len(refinement_history),
    }

    artifacts = RunArtifacts(
        run_id=run_id,
        output_dir=config.output_dir,
        requirements=requirements,
        akb_hits=hits,
        prompt=prompt,
        llm_raw_responses=raw_responses,
        wireframes=wireframes,
        initial_validation_issues=initial_issues,
        validation_issues=issues,
        refinement_history=refinement_history,
        diagrams_svg=svgs,
        metrics=metrics,
    )

    logger.info(f"--- Step 7/7: Saving artifacts to {run_dir}...")
    save_run_artifacts(artifacts)
    logger.info(f">>> Pipeline complete. Run ID: {run_id}")
    return artifacts
