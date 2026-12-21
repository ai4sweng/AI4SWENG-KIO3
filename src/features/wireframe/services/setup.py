"""Preparation of a run: its inputs as they are stored, and the UI knowledge base."""

import json
from collections.abc import Sequence
from pathlib import Path

from loguru import logger

from src.features.wireframe.domain_models.requirements import FormalRequirement
from src.features.wireframe.domain_models.user_stories import FormalUserStory
from src.features.wireframe.domain_models.uikb import UIKBEntry


def serialize_requirements(
    requirements: Sequence[FormalRequirement],
) -> list[dict]:
    """Serialize prepared requirements for JSONB persistence.

    Args:
        requirements: Requirements as the domain model holds them.

    Returns:
        Plain JSON-safe dicts, stored verbatim in ``Wireframe.input_requirements``
        as an audit trail of what was supplied to the generation request.
    """
    return [requirement.model_dump(mode="json") for requirement in requirements]


def serialize_user_stories(
    user_stories: Sequence[FormalUserStory],
) -> list[dict]:
    """Serialize prepared user stories for JSONB persistence.

    Args:
        user_stories: User stories as the domain model holds them.

    Returns:
        Plain JSON-safe dicts, stored verbatim in ``Wireframe.input_user_stories``
        as an audit trail of what was supplied to the generation request.
    """
    return [user_story.model_dump(mode="json") for user_story in user_stories]


def load_knowledge_base(path: Path) -> list[UIKBEntry]:
    """Load every valid entry of the UI knowledge base in a folder of JSON files.

    A file that cannot be read, or an entry that does not match the model, is
    skipped with a warning rather than failing the run.
    """
    if not path.exists():
        logger.warning("UI knowledge base directory not found: {}", path)
        return []

    entries: list[UIKBEntry] = []
    for file_path in path.glob("*.json"):
        try:
            data = json.loads(file_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            logger.warning(
                "Unable to read UI knowledge base file {}: {}", file_path, exc
            )
            continue

        items = data if isinstance(data, list) else [data]
        for index, item in enumerate(items):
            try:
                entries.append(UIKBEntry.model_validate(item))
            except ValueError as exc:
                entry_id = (
                    item.get("id", "<unknown>")
                    if isinstance(item, dict)
                    else "<unknown>"
                )
                logger.warning(
                    "Skipping invalid UIKB entry {!r} (index {}) in {}: {}",
                    entry_id,
                    index,
                    file_path,
                    exc,
                )

    return entries
