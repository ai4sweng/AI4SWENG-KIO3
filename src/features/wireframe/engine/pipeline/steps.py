"""
steps.py
────────
Pure functions — one per pipeline step.
Each function takes explicit inputs and returns explicit outputs with no
side effects (no file I/O, no global state).

Analogous to ArchPlanner's pipeline/steps.py.
Implementation to be completed in Phase 2.
"""
from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ..models.wireframe_model import WireframeSpec
    from ..models.requirement_model import FormalRequirement
    from ..models.akb_model import UIAKBEntry
    from ..akb.types import UIRetrievalHit
    from ..llm.client import LLMClient
    from ..validation.wireframe_model_validation import WireframeValidationIssue


def retrieve_step(
    requirements: list[FormalRequirement],
    akb_entries: list[UIAKBEntry],
    top_k: int = 5,
) -> list[UIRetrievalHit]:
    """
    Step 1 — Retrieve the most relevant UIAKB entries for the given requirements.

    Uses tag + text Jaccard similarity (see akb/retrieval.py).
    """
    from ..akb.retrieval import retrieve_uiakb
    return retrieve_uiakb(requirements, akb_entries, top_k=top_k)


def prompt_step(
    requirements: list[FormalRequirement],
    akb_hits: list[UIRetrievalHit],
) -> str:
    """
    Step 2 — Assemble the LLM prompt from requirements and AKB context.
    """
    from ..llm.prompts import assemble_prompt
    return assemble_prompt(requirements, akb_hits)


def generation_step(
    client: LLMClient,
    prompt: str,
    n: int,
    temperature: float,
    use_constraints: bool = True,
) -> list[str]:
    """
    Step 3 — Call the LLM to generate n wireframe spec candidates.

    If use_constraints=True, passes the WireframeSpec JSON Schema to
    enable structured/constrained output generation.
    """
    from ..models.wireframe_model import WireframeSpec
    schema = WireframeSpec.model_json_schema() if use_constraints else None
    return client.generate_wireframes(
        prompt=prompt,
        n_candidates=n,
        temperature=temperature,
        schema=schema,
    )


def processing_step(
    raw_responses: list[str],
) -> tuple[list[WireframeSpec], list[list[WireframeValidationIssue]]]:
    """
    Step 4 — Parse raw LLM strings into WireframeSpec objects and validate them.

    Returns:
        wireframes  — successfully parsed + structurally valid specs
        all_issues  — validation issues per candidate (aligned with raw_responses)
    """
    from ..llm.parsing import extract_json
    from ..validation.wireframe_model_validation import validate_structure, validate_semantics

    wireframes: list[WireframeSpec] = []
    all_issues: list[list[WireframeValidationIssue]] = []

    for raw in raw_responses:
        issues: list[WireframeValidationIssue] = []
        spec: WireframeSpec | None = None

        try:
            data = extract_json(raw)
            spec, struct_issues = validate_structure(data)
            issues.extend(struct_issues)

            if spec:
                sem_issues = validate_semantics(spec)
                issues.extend(sem_issues)
                wireframes.append(spec)

        except Exception as exc:
            from ..validation.wireframe_model_validation import WireframeValidationIssue
            issues.append(WireframeValidationIssue(
                layer="structure",
                path="",
                message=f"JSON parsing failed: {exc}",
                code="json_error",
            ))

        all_issues.append(issues)

    return wireframes, all_issues


def refinement_step(
    client: LLMClient,
    previous_response: str,
    issues: list[WireframeValidationIssue],
    temperature: float,
    use_constraints: bool = True,
) -> str:
    """
    Step 5 — Ask the LLM to fix a candidate that failed validation.

    Returns the refined raw response string (may still contain errors).
    """
    from ..llm.prompts import assemble_refinement_prompt
    from ..models.wireframe_model import WireframeSpec

    prompt = assemble_refinement_prompt(previous_response, issues)
    schema = WireframeSpec.model_json_schema() if use_constraints else None

    responses = client.generate_wireframes(
        prompt=prompt,
        n_candidates=1,
        temperature=temperature,
        schema=schema,
    )
    return responses[0] if responses else previous_response


def diagram_step(
    wireframes: list[WireframeSpec],
) -> list[str]:
    """
    Step 6 — Render each WireframeSpec into an SVG string.

    Returns a list of SVG strings, one per wireframe.
    """
    from ..diagram.wireframe_renderer import render_wireframe_svg
    return [render_wireframe_svg(wf) for wf in wireframes]
