"""
retrieval.py
────────────
Heuristic retrieval of UIAKBEntry objects relevant to a set of requirements.

Uses the same tag + text Jaccard similarity scoring as ArchPlanner's
akb/retrieval.py, adapted for UIAKBEntry fields.

Scoring weights (identical to ArchPlanner for consistency):
    40% tag overlap   — UIAKBEntry.tags + name vs requirement tags + tokens
    40% text Jaccard  — entry description + benefits vs requirement text
    +15% per quality/UX attribute match from UIApplicability.requirement_types
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import TYPE_CHECKING, Iterable

if TYPE_CHECKING:
    from ..models.requirement_model import FormalRequirement
    from ..models.akb_model import UIAKBEntry

_WORD_RE = re.compile(r"[\w\-\.]+")

STOPWORDS = {
    "the", "a", "an", "and", "or", "but", "in", "on", "at", "to", "for", "of", "with",
    "by", "is", "are", "was", "were", "be", "been", "this", "that", "it", "which",
    "system", "shall", "must", "should", "will", "user", "application", "software",
    "feature", "function", "requirement", "data", "process", "provide", "support",
    "screen", "page", "view", "interface",
}


def _tokenize(text: str) -> set[str]:
    if not text:
        return set()
    raw = _WORD_RE.findall(text.lower())
    return {t for t in raw if t not in STOPWORDS and len(t) > 2}


def _requirement_tokens(
    requirements: Iterable[FormalRequirement],
) -> tuple[set[str], set[str]]:
    """Return (all_tokens, all_tags) extracted from the requirements list."""
    tokens: set[str] = set()
    tags: set[str] = set()
    for r in requirements:
        text = f"{r.summary} {r.description} {' '.join(r.acceptance_criteria)}"
        tokens |= _tokenize(text)
        for t in r.tags:
            tags.add(t.lower())
    return tokens, tags


@dataclass(frozen=True)
class UIRetrievalHit:
    """A scored UIAKB entry retrieved for a set of requirements."""
    entry: UIAKBEntry
    score: float
    matched_tokens: tuple[str, ...]


def retrieve_uiakb(
    requirements: Iterable[FormalRequirement],
    akb_entries: Iterable[UIAKBEntry],
    *,
    top_k: int = 5,
    min_score: float = 0.05,
) -> list[UIRetrievalHit]:
    """
    Score and rank UIAKBEntry objects against the input requirements.

    Scoring (same weights as ArchPlanner):
        40% tag overlap  (entry.tags + entry.name vs requirement tags + tokens)
        40% text Jaccard (entry description + benefits vs requirement text)
        +15% per requirement_type match in UIApplicability

    Parameters
    ----------
    requirements:
        Iterable of FormalRequirement objects.
    akb_entries:
        Iterable of UIAKBEntry objects from the UI knowledge base.
    top_k:
        Maximum number of hits to return.
    min_score:
        Minimum composite score threshold; entries below this are discarded.

    Returns
    -------
    list[UIRetrievalHit]
        Sorted descending by score, at most ``top_k`` entries.
    """
    req_list = list(requirements)
    if not req_list:
        return []

    req_tokens, req_tags = _requirement_tokens(req_list)

    hits: list[UIRetrievalHit] = []

    for entry in akb_entries:
        # ── Text content tokens ────────────────────────────────────────────────
        benefits_text = " ".join(entry.benefits)
        drawbacks_text = " ".join(entry.drawbacks)
        entry_text = f"{entry.description} {benefits_text} {drawbacks_text}"
        entry_tokens = _tokenize(entry_text)

        # ── Tag + name tokens ─────────────────────────────────────────────────
        entry_tags: set[str] = {t.lower() for t in entry.tags}
        entry_tags.add(entry.name.lower())          # name is a high-value tag

        # ── A. Text Jaccard (40%) ─────────────────────────────────────────────
        intersection = req_tokens & entry_tokens
        union = req_tokens | entry_tokens
        text_score = len(intersection) / max(1, len(union))

        # ── B. Tag overlap (40%) ──────────────────────────────────────────────
        # Entry tags matched against requirement tags OR requirement text tokens
        tag_matches = entry_tags & (req_tags | req_tokens)
        tag_score = len(tag_matches) / max(1, len(entry_tags))

        # ── Composite score ───────────────────────────────────────────────────
        final_score = 0.4 * tag_score + 0.4 * text_score

        if final_score >= min_score:
            all_matches = intersection | tag_matches
            hits.append(UIRetrievalHit(
                entry=entry,
                score=final_score,
                matched_tokens=tuple(sorted(all_matches))[:20],
            ))

    hits.sort(key=lambda h: h.score, reverse=True)
    return hits[:top_k]
