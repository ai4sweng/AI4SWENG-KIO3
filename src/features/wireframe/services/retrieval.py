"""Retrieval of the knowledge-base entries that bear on a run's requirements."""

import re
from collections.abc import Iterable

from src.features.wireframe.domain_models.uikb import UIKBEntry, UIKBItemType
from src.features.wireframe.domain_models.requirements import FormalRequirement
from src.features.wireframe.domain_models.retrieval import UIRetrievalHit

_WORD_RE = re.compile(r"[\w\-\.]+")
_STOPWORDS = {
    "the",
    "a",
    "an",
    "and",
    "or",
    "but",
    "in",
    "on",
    "at",
    "to",
    "for",
    "of",
    "with",
    "by",
    "is",
    "are",
    "was",
    "were",
    "be",
    "been",
    "this",
    "that",
    "it",
    "which",
    "system",
    "shall",
    "must",
    "should",
    "will",
    "user",
    "application",
    "software",
    "feature",
    "function",
    "requirement",
    "data",
    "process",
    "provide",
    "support",
    "screen",
    "page",
    "view",
    "interface",
}


def _tokenize(text: str) -> set[str]:
    return {
        token
        for token in _WORD_RE.findall(text.lower())
        if token not in _STOPWORDS and len(token) > 2
    }


def _requirement_tokens(requirements: Iterable[FormalRequirement]) -> set[str]:
    """Collect the vocabulary of every requirement's descriptive fields.

    Requirements carry no curated tags, so the entry tags are matched against this
    vocabulary instead. Scores are normalised by the entry rather than by the
    requirements, so drawing on more fields can add matches but never dilute them.
    """
    tokens: set[str] = set()
    for requirement in requirements:
        tokens |= _tokenize(
            " ".join(
                [
                    requirement.title,
                    requirement.description,
                    requirement.goal,
                    requirement.stakeholders,
                    requirement.preconditions,
                    requirement.postconditions,
                    requirement.expected_behavior,
                    requirement.trigger,
                    requirement.inputs,
                    requirement.outputs,
                ]
            )
        )
    return tokens


# Curated tags are a stronger signal than incidental prose overlap, so they weigh more.
_TAG_WEIGHT = 0.6
_TEXT_WEIGHT = 0.4


def retrieve(
    requirements: Iterable[FormalRequirement],
    entries: Iterable[UIKBEntry],
    *,
    top_k: int = 8,
    min_score: float = 0.05,
    guaranteed_anti_patterns: int = 3,
) -> list[UIRetrievalHit]:
    """Return the patterns most relevant to the requirements.

    Similarity alone cannot surface design hygiene: an anti-pattern about
    unreachable screens shares no vocabulary with requirements about carts or
    patients, so it always loses to domain matches even though it applies to
    every project. A reserved quota of anti-patterns therefore bypasses the
    ranking, which is why they are scored without the ``min_score`` floor.
    """
    requirement_list = list(requirements)
    if not requirement_list:
        return []

    requirement_tokens = _requirement_tokens(requirement_list)
    hits: list[UIRetrievalHit] = []

    for entry in entries:
        entry_tokens = _tokenize(
            " ".join([entry.description, *entry.benefits, *entry.drawbacks])
        )
        entry_tags = {tag.lower() for tag in entry.tags}
        entry_tags.add(entry.name.lower())

        # Both components measure how much of the entry the requirements cover.
        # Normalising by the entry keeps a score independent of how many
        # requirements were submitted; a Jaccard union would instead shrink every
        # score as the input grows, which says nothing about relevance.
        text_matches = requirement_tokens & entry_tokens
        text_score = len(text_matches) / max(1, len(entry_tokens))
        tag_matches = entry_tags & requirement_tokens
        tag_score = len(tag_matches) / max(1, len(entry_tags))
        score = _TAG_WEIGHT * tag_score + _TEXT_WEIGHT * text_score

        hit = UIRetrievalHit(
            entry=entry,
            score=score,
            matched_tokens=tuple(sorted(text_matches | tag_matches))[:20],
        )
        # Anti-patterns are kept regardless of the floor so the reserved quota below
        # always has candidates to draw from.
        if score >= min_score or entry.type == UIKBItemType.anti_pattern:
            hits.append(hit)

    hits.sort(key=lambda hit: hit.score, reverse=True)
    selected = [hit for hit in hits if hit.score >= min_score][:top_k]

    # Top up with the best anti-patterns the ranking left out.
    missing = guaranteed_anti_patterns - sum(
        1 for hit in selected if hit.entry.type == UIKBItemType.anti_pattern
    )
    if missing > 0:
        chosen_ids = {hit.entry.id for hit in selected}
        selected.extend(
            [
                hit
                for hit in hits
                if hit.entry.type == UIKBItemType.anti_pattern
                and hit.entry.id not in chosen_ids
            ][:missing]
        )

    selected.sort(key=lambda hit: hit.score, reverse=True)
    return selected
