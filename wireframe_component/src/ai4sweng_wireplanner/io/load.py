"""
load.py
───────
Load FormalRequirement and UIAKBEntry objects from JSON files.
"""
from __future__ import annotations

import json
from pathlib import Path

from ..models.requirement_model import FormalRequirement
from ..models.akb_model import UIAKBEntry


def load_requirements(path: str | Path) -> list[FormalRequirement]:
    """Load a JSON array of FormalRequirement objects from a file."""
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(f"Requirements file not found: {p}")
    with p.open("r", encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, list):
        raise ValueError(f"Expected a JSON list in {p}, got {type(data).__name__}")
    return [FormalRequirement.model_validate(item) for item in data]


def load_uiakb(akb_path: str | Path) -> list[UIAKBEntry]:
    """
    Load UIAKBEntry objects from a JSON file or a directory of JSON files.

    - If ``akb_path`` is a file, load it directly (single entry or list).
    - If ``akb_path`` is a directory, load all *.json files inside it.
    """
    p = Path(akb_path)
    if not p.exists():
        return []

    paths = [p] if p.is_file() else list(p.glob("*.json"))

    entries: list[UIAKBEntry] = []
    for path in paths:
        try:
            with path.open("r", encoding="utf-8") as f:
                data = json.load(f)
            items = data if isinstance(data, list) else [data]
            for item in items:
                entries.append(UIAKBEntry.model_validate(item))
        except Exception as exc:
            print(f"Warning: Failed to load UIAKB entry from {path}: {exc}")

    return entries
