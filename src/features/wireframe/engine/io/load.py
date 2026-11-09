from __future__ import annotations

import json
from pathlib import Path
from typing import TYPE_CHECKING

from loguru import logger

from ..models.requirement_model import FormalRequirement
from ..models.akb_model import UIAKBEntry

if TYPE_CHECKING:
    from src.features.wireframe.schemas import GenerateWireframesIn


def load_requirements_from_path(path: str | Path) -> list[FormalRequirement]:
    """
    Loads a list of FormalRequirement objects from a JSON file.
    """
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(f"Requirements file not found: {p}")

    with p.open("r", encoding="utf-8") as f:
        data = json.load(f)

    if not isinstance(data, list):
        raise ValueError(
            f"Expected a JSON list of requirements in {p}, got {type(data).__name__}"
        )

    return [FormalRequirement.model_validate(item) for item in data]


def load_requirements_from_api(req: GenerateWireframesIn) -> list[FormalRequirement]:
    """
    Convert API input requirements to a list of FormalRequirement objects.
    """
    return [FormalRequirement.model_validate(r.model_dump()) for r in req.requirements]


def load_uiakb(akb_path_str: str | Path) -> list[UIAKBEntry]:
    """
    Load UIAKBEntry objects from a JSON file or a directory of JSON files.

    - If ``akb_path`` is a file, load it directly (single entry or list).
    - If ``akb_path`` is a directory, load all *.json files inside it.
    """
    akb_path = Path(akb_path_str)
    if not akb_path.exists():
        logger.warning(f"AKB directory {akb_path} not found. Returning empty AKB.")
        return []

    entries: list[UIAKBEntry] = []
    for file_path in akb_path.glob("*.json"):
        try:
            with file_path.open("r", encoding="utf-8") as f:
                data = json.load(f)
            items = data if isinstance(data, list) else [data]
            for item in items:
                entries.append(UIAKBEntry.model_validate(item))
        except Exception as exc:
            logger.warning(f"Failed to load UIAKB entry from {file_path}: {exc}")

    logger.info(f"Loaded {len(entries)} UIAKB entries from {akb_path}")
    return entries
