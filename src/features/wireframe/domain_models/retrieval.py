"""A knowledge-base entry that retrieval picked for a run, with its score."""

from dataclasses import dataclass

from src.features.wireframe.domain_models.uikb import UIKBEntry


@dataclass(frozen=True)
class UIRetrievalHit:
    """
    Knowledge-base entry selected as relevant to the input requirements.
    """

    entry: UIKBEntry
    score: float
    matched_tokens: tuple[str, ...]
