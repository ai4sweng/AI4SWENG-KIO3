"""
types.py
───────
Retrieval hit dataclass for UIAKB entries.

"""


from __future__ import annotations

from dataclasses import dataclass

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ..models.akb_model import UIAKBEntry


@dataclass(frozen=True)
class UIRetrievalHit:
    """A scored UIAKB entry retrieved for a set of requirements."""
    entry: UIAKBEntry
    score: float
    matched_tokens: tuple[str, ...]