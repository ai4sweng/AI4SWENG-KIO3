"""
save.py
───────
Persist pipeline artifacts to the run output directory.

Files written by save_run_artifacts():
    input_requirements.json     — input FormalRequirement list
    akb_selected.json           — retrieved UIAKBEntry hits
    prompt.txt                  — assembled LLM prompt
    llm_raw.txt                 — concatenated raw LLM responses
    wireframes.json             — list of parsed WireframeSpec dicts
    initial_validation_report.json
    validation_report.json
    refinement_history.json
    diagram_<N>.svg             — one SVG per rendered candidate
    metrics.json                — run metrics
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from ..pipeline.types import RunArtifacts


def _default(obj: Any) -> Any:
    if hasattr(obj, "model_dump"):
        return obj.model_dump()
    if hasattr(obj, "value"):           # Enum
        return obj.value
    return str(obj)


def _write_json(path: Path, data: Any) -> None:
    path.write_text(json.dumps(data, indent=2, default=_default), encoding="utf-8")


def _write_text(path: Path, text: str) -> None:
    path.write_text(text, encoding="utf-8")


def ensure_run_dir(output_dir: Path, run_id: str) -> Path:
    """Create and return output_dir/<run_id>/."""
    run_dir = output_dir / run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    return run_dir


def save_run_artifacts(artifacts: RunArtifacts) -> None:
    """
    Persist all RunArtifacts fields to the run output directory.

    Parameters
    ----------
    artifacts : RunArtifacts
        The complete run artifacts returned by run_pipeline().
    """
    run_dir = ensure_run_dir(artifacts.output_dir, artifacts.run_id)

    # ── Input data ────────────────────────────────────────────────────────────
    _write_json(
        run_dir / "input_requirements.json",
        [r.model_dump() for r in artifacts.requirements],
    )

    # ── AKB hits ──────────────────────────────────────────────────────────────
    _write_json(
        run_dir / "akb_selected.json",
        [
            {
                "id": h.entry.id,
                "name": h.entry.name,
                "score": round(h.score, 4),
                "matched_tokens": list(h.matched_tokens),
            }
            for h in artifacts.akb_hits
        ],
    )

    # ── Prompt ────────────────────────────────────────────────────────────────
    _write_text(run_dir / "prompt.txt", artifacts.prompt)

    # ── Raw LLM responses ─────────────────────────────────────────────────────
    separator = "\n" + "=" * 80 + "\n"
    _write_text(
        run_dir / "llm_raw.txt",
        separator.join(
            f"--- Candidate {i} ---\n{resp}"
            for i, resp in enumerate(artifacts.llm_raw_responses)
        ),
    )

    # ── Parsed wireframes ─────────────────────────────────────────────────────
    _write_json(
        run_dir / "wireframes.json",
        [wf.model_dump() for wf in artifacts.wireframes],
    )

    # ── Validation reports ────────────────────────────────────────────────────
    def _serialise_issues(issues_per_candidate):
        return [
            [
                {
                    "layer": iss.layer,
                    "path": iss.path,
                    "message": iss.message,
                    "code": iss.code,
                    "severity": iss.severity,
                }
                for iss in candidate_issues
            ]
            for candidate_issues in issues_per_candidate
        ]

    _write_json(
        run_dir / "initial_validation_report.json",
        _serialise_issues(artifacts.initial_validation_issues),
    )
    _write_json(
        run_dir / "validation_report.json",
        _serialise_issues(artifacts.validation_issues),
    )

    # ── Refinement history ────────────────────────────────────────────────────
    _write_json(run_dir / "refinement_history.json", artifacts.refinement_history)

    # ── SVG diagrams ──────────────────────────────────────────────────────────
    for i, svg_str in enumerate(artifacts.diagrams_svg):
        _write_text(run_dir / f"diagram_{i}.svg", svg_str)

    # ── Metrics ───────────────────────────────────────────────────────────────
    _write_json(run_dir / "metrics.json", artifacts.metrics)
