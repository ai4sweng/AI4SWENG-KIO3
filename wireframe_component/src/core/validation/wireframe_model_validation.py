"""
metamodel_validation.py
────────────────────────
Structural and semantic validation for WireframeSpec objects.

Mirrors ArchPlanner's metamodel_validation.py in organisation:

  validate_structure(payload)  — Pydantic parse → WireframeSpec or errors
  validate_semantics(spec)     — cross-reference checks, coverage rules
  validate_wireframe(payload)  — combined shortcut

Semantic rules implemented (v2 schema):
  A. Duplicate screen IDs
  B. Duplicate component / widget IDs across the full spec
  C. Duplicate flow IDs
  D. Duplicate trace link IDs
  E. flow_ref on components/widgets references a declared NavigationFlow
  F. NavigationFlow.from_screen / to_screen reference declared screens
  G. NavigationFlow.trigger_component references a declared component/widget
  H. TraceLink.from_requirement references a declared requirement
  I. TraceLink.to_screen references a declared screen
  J. MUST requirement coverage — each must requirement has ≥1 trace link
  K. Orphan screens — screens with no incoming AND no outgoing flows (warning)
  L. Empty screens — screens with no components (warning)
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal

from pydantic import ValidationError

from ..models.wireframe_model import WireframeSpec, UIComponent, UIWidget
from ..models.architecture_types import RequirementPriority

# Mode = Literal["draft", "strict"]


@dataclass(frozen=True)
class WireframeValidationIssue:
    """A single validation finding — mirrors ArchPlanner's ValidationIssue."""
    layer: Literal["structure", "semantics"]
    path: str           # JSON-pointer-ish path, e.g. "/screens/0/components/1/flow_ref"
    message: str
    code: str = "invalid"
    severity: Literal["error", "warning"] = "error"


def validate_structure(
    payload: Any,
) -> tuple[WireframeSpec | None, list[WireframeValidationIssue]]:
    """
    Attempt to parse the raw dict into a WireframeSpec using Pydantic.

    Returns (spec, []) on success, or (None, [issues]) on failure.
    Pydantic ValidationErrors are converted to WireframeValidationIssue objects.
    """
    try:
        spec = WireframeSpec.model_validate(payload)
        return spec, []
    except ValidationError as exc:
        issues = []
        for err in exc.errors():
            loc_path = "/" + "/".join(str(p) for p in err["loc"])
            msg = err["msg"]
            if err["type"] == "string_pattern_mismatch":
                val = err.get("input", "")
                pat = err.get("ctx", {}).get("pattern", "")
                msg = f"Invalid format '{val}'. Expected pattern: '{pat}'"
            elif err["type"] == "value_error":
                msg = msg.removeprefix("Value error, ")
            issues.append(WireframeValidationIssue(
                layer="structure",
                path=loc_path,
                message=msg,
                code=err["type"],
                severity="error",
            ))
        return None, issues


def validate_semantics(
    spec: WireframeSpec,
    mode: Mode = "strict",
) -> list[WireframeValidationIssue]:
    """
    Run semantic checks on a structurally valid WireframeSpec.

    Parameters
    ----------
    spec:
        A Pydantic-validated WireframeSpec.
    mode:
        ``"strict"`` — warnings are elevated to errors (default).
        ``"draft"``  — warnings remain warnings; useful during LLM generation.

    Returns
    -------
    list[WireframeValidationIssue]
        Empty list means the spec is semantically valid.
    """
    issues: list[WireframeValidationIssue] = []

    def _err(path: str, message: str, code: str = "invalid") -> None:
        issues.append(WireframeValidationIssue(
            layer="semantics", path=path, message=message,
            code=code, severity="error",
        ))

    def _warn(path: str, message: str, code: str = "warning") -> None:
        sev = "error" if mode == "strict" else "warning"
        issues.append(WireframeValidationIssue(
            layer="semantics", path=path, message=message,
            code=code, severity=sev,
        ))

    # ── Collect all declared IDs ───────────────────────────────────────────────
    screen_ids: set[str] = set()
    component_ids: set[str] = set()  # includes widget IDs
    flow_ids: set[str] = set()
    trace_ids: set[str] = set()
    req_ids: set[str] = {r.id for r in spec.requirements}

    # ── A — Duplicate screen IDs ───────────────────────────────────────────────
    for i, screen in enumerate(spec.screens):
        path = f"/screens/{i}/id"
        if screen.id in screen_ids:
            _err(path, f"Duplicate screen id '{screen.id}'.", "duplicate_id")
        screen_ids.add(screen.id)

    # ── B — Duplicate component / widget IDs ──────────────────────────────────
    for si, screen in enumerate(spec.screens):
        for ci, comp in enumerate(screen.components):
            cpath = f"/screens/{si}/components/{ci}/id"
            if comp.id in component_ids:
                _err(cpath, f"Duplicate component id '{comp.id}'.", "duplicate_id")
            component_ids.add(comp.id)
            for wi, widget in enumerate(comp.widgets):
                wpath = f"/screens/{si}/components/{ci}/widgets/{wi}/id"
                if widget.id in component_ids:
                    _err(wpath, f"Duplicate widget id '{widget.id}'.", "duplicate_id")
                component_ids.add(widget.id)

    # ── C — Duplicate flow IDs ────────────────────────────────────────────────
    for fi, flow in enumerate(spec.flows):
        fpath = f"/flows/{fi}/id"
        if flow.id in flow_ids:
            _err(fpath, f"Duplicate flow id '{flow.id}'.", "duplicate_id")
        flow_ids.add(flow.id)

    # ── D — Duplicate trace IDs ───────────────────────────────────────────────
    for ti, trace in enumerate(spec.trace_links):
        tpath = f"/trace_links/{ti}/id"
        if trace.id in trace_ids:
            _err(tpath, f"Duplicate trace id '{trace.id}'.", "duplicate_id")
        trace_ids.add(trace.id)

    # ── E — flow_ref on components/widgets references a declared flow ─────────
    for si, screen in enumerate(spec.screens):
        for ci, comp in enumerate(screen.components):
            if comp.flow_ref is not None and comp.flow_ref not in flow_ids:
                _err(
                    f"/screens/{si}/components/{ci}/flow_ref",
                    f"Component '{comp.id}' has flow_ref '{comp.flow_ref}' "
                    f"which is not declared in flows[].",
                    "unresolved_ref",
                )
            for wi, widget in enumerate(comp.widgets):
                if widget.flow_ref is not None and widget.flow_ref not in flow_ids:
                    _err(
                        f"/screens/{si}/components/{ci}/widgets/{wi}/flow_ref",
                        f"Widget '{widget.id}' has flow_ref '{widget.flow_ref}' "
                        f"which is not declared in flows[].",
                        "unresolved_ref",
                    )

    # ── F — NavigationFlow from/to_screen reference declared screens ──────────
    for fi, flow in enumerate(spec.flows):
        if flow.from_screen not in screen_ids:
            _err(
                f"/flows/{fi}/from_screen",
                f"Flow '{flow.id}' references from_screen '{flow.from_screen}' "
                f"which is not declared in screens[].",
                "unresolved_ref",
            )
        if flow.to_screen not in screen_ids:
            _err(
                f"/flows/{fi}/to_screen",
                f"Flow '{flow.id}' references to_screen '{flow.to_screen}' "
                f"which is not declared in screens[].",
                "unresolved_ref",
            )

    # ── G — NavigationFlow.trigger_component references a known element ────────
    for fi, flow in enumerate(spec.flows):
        if flow.trigger_component is not None:
            if flow.trigger_component not in component_ids:
                _err(
                    f"/flows/{fi}/trigger_component",
                    f"Flow '{flow.id}' trigger_component '{flow.trigger_component}' "
                    f"is not declared in any screen's components or widgets.",
                    "unresolved_ref",
                )

    # ── H — TraceLink.from_requirement references a declared requirement ───────
    for ti, trace in enumerate(spec.trace_links):
        if trace.from_requirement not in req_ids:
            _err(
                f"/trace_links/{ti}/from_requirement",
                f"TraceLink '{trace.id}' references requirement '{trace.from_requirement}' "
                f"which is not in requirements[].",
                "unresolved_ref",
            )

    # ── I — TraceLink.to_screen references a declared screen ─────────────────
    for ti, trace in enumerate(spec.trace_links):
        if trace.to_screen not in screen_ids:
            _err(
                f"/trace_links/{ti}/to_screen",
                f"TraceLink '{trace.id}' references screen '{trace.to_screen}' "
                f"which is not declared in screens[].",
                "unresolved_ref",
            )

    # ── J — MUST requirement coverage ─────────────────────────────────────────
    covered_req_ids: set[str] = {t.from_requirement for t in spec.trace_links}
    for req in spec.requirements:
        if req.priority == RequirementPriority.must and req.id not in covered_req_ids:
            _warn(
                f"/requirements",
                f"MUST requirement '{req.id}' ({req.summary!r}) has no trace link to any screen.",
                "uncovered_requirement",
            )

    # ── K — Orphan screens ────────────────────────────────────────────────────
    screens_with_outgoing: set[str] = {f.from_screen for f in spec.flows}
    screens_with_incoming: set[str] = {f.to_screen for f in spec.flows}
    for si, screen in enumerate(spec.screens):
        has_flow = (
            screen.id in screens_with_outgoing or screen.id in screens_with_incoming
        )
        if not has_flow and len(spec.screens) > 1:
            _warn(
                f"/screens/{si}",
                f"Screen '{screen.id}' ({screen.name!r}) has no incoming or outgoing "
                f"flows — it is unreachable from all other screens.",
                "orphan_screen",
            )

    # ── L — Empty screens ─────────────────────────────────────────────────────
    for si, screen in enumerate(spec.screens):
        if not screen.components:
            _warn(
                f"/screens/{si}/components",
                f"Screen '{screen.id}' ({screen.name!r}) has no components.",
                "empty_screen",
            )

    return issues