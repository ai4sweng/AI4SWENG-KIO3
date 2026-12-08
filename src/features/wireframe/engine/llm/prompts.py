"""
prompts.py
──────────
Assemble LLM prompts for wireframe generation and refinement.

Prompt structure (mirrors ArchPlanner for consistency):
  1. Role definition
  2. Formal requirements (JSON)
  3. Relevant UI patterns from the UIAKB
  4. WireframeSpec JSON Schema (so the LLM knows the exact output contract)
  5. Step-by-step instructions
  6. Output sentinel
"""
from __future__ import annotations

import json
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ..models.requirement_model import FormalRequirement
    from ..akb.retrieval import UIRetrievalHit
    from ..validation.wireframe_model_validation import WireframeValidationIssue


def _schema_snippet() -> str:
    """Return a compact JSON Schema for WireframeSpec (lazy import to avoid circulars)."""
    from ..models.wireframe_model import WireframeSpec

    schema = WireframeSpec.model_json_schema()
    return json.dumps(schema, separators=(",", ":"))


def assemble_prompt(
    requirements: list[FormalRequirement],
    akb_hits: list[UIRetrievalHit],
) -> str:
    """
    Build the initial wireframe generation prompt.

    Structure:
        1. Role definition
        2. Formal requirements (JSON)
        3. Relevant UI patterns from the UIAKB (text summary)
        4. WireframeSpec JSON Schema
        5. Step-by-step instructions
        6. Output format reminder
    """
    reqs_json = json.dumps([r.model_dump() for r in requirements], indent=2)

    # ── UIAKB context block ───────────────────────────────────────────────────
    akb_block = ""
    if akb_hits:
        lines = ["\n### Relevant UI Patterns (from UI Knowledge Base):\n"]
        for hit in akb_hits:
            e = hit.entry
            lines.append(f"**{e.name}** ({e.type.value})  — score: {hit.score:.2f}")
            lines.append(f"  {e.description}")
            if e.benefits:
                lines.append(f"  Benefits: {', '.join(e.benefits[:3])}")
            if e.profile and e.profile.suggested_screens:
                screen_names = [s.name_hint for s in e.profile.suggested_screens[:4] if s.name_hint]
                if screen_names:
                    lines.append(f"  Suggested screens: {', '.join(screen_names)}")
            if e.profile and e.profile.suggested_component_types:
                comp_names = [c.value for c in e.profile.suggested_component_types[:6]]
                lines.append(f"  Suggested components: {', '.join(comp_names)}")
            if e.profile and e.profile.typical_flows:
                lines.append(f"  Typical flows: {', '.join(e.profile.typical_flows[:2])}")
            if e.effects and e.effects.ux_effects:
                lines.append(f"  UX effects: {', '.join(e.effects.ux_effects[:3])}")
            if e.effects and e.effects.structural_effects:
                lines.append(f"  Structural effects: {', '.join(e.effects.structural_effects[:2])}")
            if e.effects and e.effects.flow_effects:
                lines.append(f"  Flow effects: {', '.join(e.effects.flow_effects[:2])}")
            lines.append("")
        akb_block = "\n".join(lines)

    schema_json = _schema_snippet()

    prompt = f"""\
You are an expert UX designer and front-end architect.
Your task is to design a low-fidelity wireframe for a web application based on the
formal requirements provided below.

### Formal Requirements:
```json
{reqs_json}
```
{akb_block}
### WireframeSpec JSON Schema (your output MUST conform to this):
```json
{schema_json}
```

### Instructions:
1. Create a `WireframeSpec` that covers all MUST requirements.
2. Design screens (UIScreen objects). Every screen MUST have:
    - A unique `id` matching the schema pattern (e.g. `SCR-001` or `SCR-AUTH-01`)
   - A non-empty `description` (1–2 sentences justifying the screen's existence)
   - A `route` string (e.g. `/login`, `/products/:id`)
   - `components` (UIComponent objects)
3. Components use `flow_ref` (NOT `navigates_to`) to reference navigation flows.
   - `flow_ref` must be the `id` of a NavigationFlow declared in `flows[]`.
   - Leave `flow_ref` null for components that do not trigger navigation.
4. Each component may have 1–6 `widgets` (UIWidget leaf elements).
   - Widgets also use `flow_ref` when they are the specific element triggering navigation.
5. Declare all navigation in `flows[]`:
   - Every flow must have a valid `trigger` (enum: button_click, form_submit,
     link_click, card_click, icon_click, auto_redirect, page_load, back_navigation).
   - Set `is_primary: false` for back-navigation and error paths.
6. Add trace links in `trace_links[]` connecting each MUST requirement to
   at least one screen.
7. Use only component types from the UIComponentType enum defined in the schema.
8. Do NOT specify pixel positions — the renderer computes layout automatically.

### Output:
Respond with a single valid JSON object conforming to the WireframeSpec schema.
Do not include any explanation or markdown outside the JSON fence.

```json
"""
    return prompt


def assemble_refinement_prompt(
    previous_response: str,
    issues: list[WireframeValidationIssue],
) -> str:
    """
    Build a refinement prompt that asks the LLM to fix validation issues.

    Includes:
        - Numbered list of validation issues (layer, path, message, severity)
        - The previous raw LLM response
        - Instruction to fix issues while preserving correct elements
    """
    issue_lines = []
    for i, issue in enumerate(issues, start=1):
        sev = issue.severity.upper()
        issue_lines.append(
            f"{i}. [{sev}] [{issue.layer}] {issue.path}: {issue.message}"
        )
    issues_text = "\n".join(issue_lines) if issue_lines else "(none)"

    prompt = f"""\
The wireframe candidate you generated has the following validation issues:

{issues_text}

Please fix ALL issues above and return the corrected WireframeSpec JSON.
Keep all screens, components, widgets, and flows that are already correct.
Do not remove elements unless they are specifically flagged as invalid.

Common fixes:
- Unresolved `flow_ref` → add the missing flow to `flows[]` or set `flow_ref` to null.
- Missing NavigationFlow screen → add the screen to `screens[]`.
- Missing `description` on a screen → add a 1–2 sentence description.
- Unknown trigger value → use one of: button_click, form_submit, link_click,
  card_click, icon_click, auto_redirect, page_load, back_navigation.
- Duplicate IDs → rename the duplicate with a unique suffix.

Previous response:
{previous_response}

Output the corrected WireframeSpec JSON:
```json
"""
    return prompt
