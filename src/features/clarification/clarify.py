"""Input prompt enrichment: template-based clarification with a patience budget.

1. ``AnalyzePromptHandler`` (LLM) fills the brief template from the prompt and
   lists the gaps, each classified as in-domain, technical or inferable.
2. ``triage`` (deterministic) decides each gap's action: the ``patience`` most
   impactful in-domain gaps are asked, every other gap is assumed or inferred.
3. ``compose_brief`` (deterministic) merges the stated facts, the answers and
   the defaults into the enriched brief, tagging where each value comes from.
"""

from src.features.clarification import prompts
from src.features.clarification.schemas import (
    Action,
    BriefItem,
    BriefOut,
    ClarifyOut,
    GapOut,
    Source,
)
from src.features.clarification.structured_output import (
    Gap,
    GapKind,
    PromptAnalysis,
    SlotName,
)
from src.services.interfaces import ILLM

SLOT_TITLES: dict[SlotName, str] = {
    "product": "Product",
    "who": "Who (user roles)",
    "what": "What (capabilities)",
    "why": "Why (value)",
    "rules_scope": "Rules & scope",
    "constraints": "Constraints",
}

_IMPACT_RANK = {"high": 0, "medium": 1, "low": 2}
_DEFAULT_ACTION: dict[GapKind, Action] = {
    "in_domain": "assume",  # asked only within the patience budget
    "technical": "assume",
    "inferable": "infer",
}


class AnalyzePromptHandler:
    def __init__(self, llm: ILLM) -> None:
        self.llm = llm

    async def handle(self, prompt: str) -> PromptAnalysis:
        rendered = prompts.render(prompts.ANALYZE_PROMPT, prompt=prompt)
        return await self.llm.generate_structured(rendered, PromptAnalysis)


def triage(prompt: str, analysis: PromptAnalysis, patience: int) -> ClarifyOut:
    """Ask the ``patience`` most impactful in-domain gaps; assume or infer the rest."""
    in_domain = [gap for gap in analysis.gaps if gap.kind == "in_domain"]
    ranked = sorted(in_domain, key=lambda gap: _IMPACT_RANK[gap.impact])
    asked = {id(gap) for gap in ranked[:patience]}

    # questions first (by impact), then assumptions, then what is inferred
    def order(gap: Gap) -> tuple[int, int]:
        action = _action(gap, asked)
        return (["ask", "assume", "infer"].index(action), _IMPACT_RANK[gap.impact])

    gaps = [
        GapOut(
            id=f"G{index}",
            action=_action(gap, asked),
            **gap.model_dump(exclude={"assumption"}),
            assumption=_without_topic(gap.topic, gap.assumption),
        )
        for index, gap in enumerate(sorted(analysis.gaps, key=order), start=1)
    ]
    return ClarifyOut(
        prompt=prompt, patience=patience, stated=analysis.stated, gaps=gaps
    )


def _action(gap: Gap, asked: set[int]) -> Action:
    return "ask" if id(gap) in asked else _DEFAULT_ACTION[gap.kind]


def _without_topic(topic: str, assumption: str) -> str:
    """The LLM sometimes starts the assumption with "<topic>:" again."""
    prefix = f"{topic}:"
    if assumption.lower().startswith(prefix.lower()):
        return assumption[len(prefix) :].strip()
    return assumption


def compose_brief(clarification: ClarifyOut, answers: dict[str, str]) -> BriefOut:
    """The enriched brief: the template filled with facts, answers and defaults."""
    items = [
        BriefItem(slot=fact.slot, text=fact.text, source="given")
        for fact in clarification.stated
    ]
    for gap in clarification.gaps:
        answer = answers.get(gap.id, "").strip()
        if gap.action == "ask" and answer:
            items.append(_item(gap, answer, "asked"))
        elif gap.action == "infer":
            items.append(_item(gap, gap.assumption, "inferred"))
        else:  # assumed by default, or asked but left unanswered
            items.append(_item(gap, gap.assumption, "assumed"))

    lines = [f"Project brief for the request: {clarification.prompt}"]
    for number, (slot, title) in enumerate(SLOT_TITLES.items(), start=1):
        lines.append("")
        lines.append(f"{number}. {title}")
        slot_items = [item for item in items if item.slot == slot]
        lines.extend(f"- {item.text} [{item.source}]" for item in slot_items)
        if not slot_items:
            lines.append("- (nothing specified)")

    return BriefOut(brief="\n".join(lines), items=items)


def _item(gap: GapOut, value: str, source: Source) -> BriefItem:
    return BriefItem(slot=gap.slot, text=f"{gap.topic}: {value}", source=source)
