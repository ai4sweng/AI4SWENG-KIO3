import asyncio
import re
from typing import Any

from loguru import logger

from src.core import tracing
from src.core.exceptions.base import ValidationException
from src.features.user_story import structured_output
from src.features.user_story.models import UserStory
from src.features.user_story.prompt import (
    EVALUATE_USER_STORIES_TEMPLATE,
    QUS_USER_STORY_TEMPLATE,
)
from src.services.interfaces import ILLM

_BATCH_SIZE = 15

_QUS_CRITERIA = [
    "well_formed",
    "atomic",
    "minimal",
    "conceptually_sound",
    "problem_oriented",
    "unambiguous",
    "full_sentence",
    "estimable",
]


# TODO: move to async utility?
async def _gather_batched(coros: list[Any], batch_size: int) -> list[Any]:
    results: list[Any] = []
    for i in range(0, len(coros), batch_size):
        results.extend(await asyncio.gather(*coros[i : i + batch_size]))
    return results


# TODO: move to chunking service?
def _chunk_text(text: str, strategy: str) -> list[str]:
    if strategy == "sentence":
        raw = re.split(r"(?<=[.!?])\s+", text.strip())
    elif strategy == "paragraph":
        raw = re.split(r"\n\n+", text.strip())
    else:
        raise ValidationException(
            message=f"Unknown chunking strategy: '{strategy}'",
            details={"allowed": ["sentence", "paragraph"]},
        )
    return [c.strip() for c in raw if c.strip()]


class EvaluateUserStoriesHandler:
    def __init__(self, llm: ILLM) -> None:
        self.llm = llm

    async def handle(
        self,
        text: str,
        user_stories: list[UserStory],
        chunking_strategy: str,
    ) -> tuple[
        float,
        float,
        dict[str, list[str]],
        list[tuple[str, dict[str, bool]]],
        dict[str, float],
    ]:
        chunks = _chunk_text(text, chunking_strategy)
        story_texts = [us.text for us in user_stories]
        n_chunks = len(chunks)
        n_stories = len(story_texts)

        logger.debug("evaluating {} chunks x {} user stories", n_chunks, n_stories)
        tracing.emit(
            "eval_grid",
            chunks=chunks,
            stories=[us.id for us in user_stories],
        )

        # --- coverage & correctness ---
        pair_coros = [
            self._classify_pair(chunk, story, chunk_idx, story_idx)
            for chunk_idx, chunk in enumerate(chunks)
            for story_idx, story in enumerate(story_texts)
        ]
        pair_results: list[int] = await _gather_batched(pair_coros, _BATCH_SIZE)

        # matrix[i][j] = 1 iff chunk i matches story j
        matrix: list[list[int]] = [
            pair_results[i * n_stories : (i + 1) * n_stories] for i in range(n_chunks)
        ]

        matches: dict[str, list[str]] = {}
        for chunk_idx, stories in enumerate(matrix):
            chunk_matches: list[str] = []
            for story_idx in range(len(stories)):
                if matrix[chunk_idx][story_idx] == 0:
                    continue
                chunk_matches.append(story_texts[story_idx])
            matches[chunks[chunk_idx]] = chunk_matches

        chunks_matched = sum(1 for row in matrix if any(row))
        coverage = chunks_matched / n_chunks if n_chunks else 0.0

        stories_matched = sum(
            1 for j in range(n_stories) if any(matrix[i][j] for i in range(n_chunks))
        )
        correctness = stories_matched / n_stories if n_stories else 0.0

        # --- QUS ---
        qus_results_dicts: list[dict[str, bool]] = await _gather_batched(
            [
                self._evaluate_qus(story, story_idx)
                for story_idx, story in enumerate(story_texts)
            ],
            _BATCH_SIZE,
        )
        qus_results = [
            (story, qus_results_dicts[idx]) for idx, story in enumerate(story_texts)
        ]

        qus: dict[str, float] = (
            {
                criterion: sum(1 for _, r in qus_results if r.get(criterion, False))
                / n_stories
                for criterion in _QUS_CRITERIA
            }
            if n_stories
            else {criterion: 0.0 for criterion in _QUS_CRITERIA}
        )

        return coverage, correctness, matches, qus_results, qus

    async def _classify_pair(
        self, chunk: str, user_story: str, chunk_idx: int, story_idx: int
    ) -> int:
        prompt = EVALUATE_USER_STORIES_TEMPLATE.format(
            chunk=chunk, user_story=user_story
        )
        response = await self.llm.generate(prompt)
        match = 1 if response.strip().startswith("1") else 0
        tracing.emit("eval_pair", chunk=chunk_idx, story=story_idx, match=bool(match))
        return match

    async def _evaluate_qus(self, user_story: str, story_idx: int) -> dict[str, bool]:
        prompt = QUS_USER_STORY_TEMPLATE.format(user_story=user_story)
        try:
            result = await self.llm.generate_structured(
                prompt, structured_output.QUSEvaluation
            )
            qus = result.model_dump()
        except Exception:
            # Keep one bad story from breaking the whole batch evaluation.
            logger.warning("QUS evaluation failed for user story: {}", user_story)
            qus = {criterion: False for criterion in _QUS_CRITERIA}

        tracing.emit("eval_qus", story=story_idx, result=qus)
        return qus
