import json
from collections.abc import Sequence
from pathlib import Path

from loguru import logger

from src.features.wireframe.schemas import RequirementIn, UserStoryIn
from src.features.wireframe.domain_models.requirements import FormalRequirement
from src.features.wireframe.domain_models.user_stories import FormalUserStory
from src.features.wireframe.domain_models.uikb import UIKBEntry


def prepare_requirements(
    requirements: Sequence[RequirementIn],
) -> list[FormalRequirement]:
    """Re-validate API-contract requirements into the stricter domain model.

    "RequirementIn" (schemas.py) is the KIO3 shape as received; this
    upgrades each one to "FormalRequirement" (StrictModel: rejects unknown
    fields, strips whitespace), the type consumed by retrieval and prompt
    building. Requirements are identified by their "ref" from here on.

    Args:
        requirements: Requirements exactly as received in the API request.

    Returns:
        The same requirements, validated and normalized.
    """
    return [
        FormalRequirement.model_validate(requirement.model_dump())
        for requirement in requirements
    ]


def prepare_user_stories(
    user_stories: Sequence[UserStoryIn],
) -> list[FormalUserStory]:
    """Re-validate API-contract user stories into the stricter domain model.

    "UserStoryIn" (schemas.py) is a loose request-body shape; this
    upgrades each one to "FormalUserStory" (StrictModel: rejects unknown
    fields, strips whitespace), the type consumed by retrieval and prompt
    building.

    Args:
        user_stories: User stories exactly as received in the API request.

    Returns:
        The same user stories, validated and normalized.
    """
    # KIO3 numbers user stories. Normalising the identifier to text here means every
    # later comparison sees one type: a model asked to cite either a number or a
    # string may return "185" where 185 was expected, and the trace would no longer
    # resolve.
    return [
        FormalUserStory.model_validate(
            {**user_story.model_dump(), "id": str(user_story.id)}
        )
        for user_story in user_stories
    ]


def serialize_requirements(
    requirements: Sequence[FormalRequirement],
) -> list[dict]:
    """Serialize prepared requirements for JSONB persistence.

    Args:
        requirements: Requirements already validated by ``prepare_requirements``.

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
        user_stories: User stories already validated by ``prepare_user_stories``.

    Returns:
        Plain JSON-safe dicts, stored verbatim in ``Wireframe.input_user_stories``
        as an audit trail of what was supplied to the generation request.
    """
    return [user_story.model_dump(mode="json") for user_story in user_stories]


def load_knowledge_base(path: Path) -> list[UIKBEntry]:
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
