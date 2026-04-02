import asyncio
import json
import re

from loguru import logger

from src.features.user_story.prompt import (
    EVALUATE_USER_STORIES_TEMPLATE,
    QUS_USER_STORY_TEMPLATE,
)
from src.features.user_story.schemas import UserStoryOut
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


async def _gather_batched(coros: list, batch_size: int) -> list:
    results = []
    for i in range(0, len(coros), batch_size):
        results.extend(await asyncio.gather(*coros[i: i + batch_size]))
    return results


def _chunk_text(text: str, strategy: str) -> list[str]:
    if strategy == "sentence":
        raw = re.split(r"(?<=[.!?])\s+", text.strip())
    elif strategy == "paragraph":
        raw = re.split(r"\n\n+", text.strip())
    else:
        raise ValueError(f"Unknown chunking strategy: '{strategy}'. Supported: sentence, paragraph")
    return [c.strip() for c in raw if c.strip()]


class EvaluateUserStoriesHandler:
    def __init__(self, llm: ILLM) -> None:
        self.llm = llm

    async def _classify_pair(self, chunk: str, user_story: str) -> int:
        prompt = EVALUATE_USER_STORIES_TEMPLATE.format(chunk=chunk, user_story=user_story)
        response = await self.llm.generate(prompt)
        return 1 if response.strip().startswith("1") else 0

    async def _evaluate_qus(self, user_story: str) -> dict[str, bool]:
        prompt = QUS_USER_STORY_TEMPLATE.format(user_story=user_story)
        response = await self.llm.generate(prompt)
        try:
            return json.loads(response.strip())
        except json.JSONDecodeError:
            logger.warning("QUS response could not be parsed as JSON: {}", response)
            return {criterion: False for criterion in _QUS_CRITERIA}

    async def handle(
        self,
        text: str,
        user_stories: list[UserStoryOut],
        chunking_strategy: str,
    ) -> tuple[float, float, dict[str, float]]:
        chunks = _chunk_text(text, chunking_strategy)
        story_texts = [us.text for us in user_stories]
        n_chunks = len(chunks)
        n_stories = len(story_texts)

        logger.debug("evaluating {} chunks × {} user stories", n_chunks, n_stories)

        # --- coverage & correctness ---
        pair_coros = [
            self._classify_pair(chunk, story)
            for chunk in chunks
            for story in story_texts
        ]
        pair_results: list[int] = await _gather_batched(pair_coros, _BATCH_SIZE)

        # matrix[i][j] = 1 iff chunk i matches story j
        matrix = [
            pair_results[i * n_stories: (i + 1) * n_stories]
            for i in range(n_chunks)
        ]

        chunks_matched = sum(1 for row in matrix if any(row))
        coverage = chunks_matched / n_chunks if n_chunks else 0.0

        stories_matched = sum(
            1 for j in range(n_stories)
            if any(matrix[i][j] for i in range(n_chunks))
        )
        correctness = stories_matched / n_stories if n_stories else 0.0

        # --- QUS ---
        qus_results: list[dict[str, bool]] = await _gather_batched(
            [self._evaluate_qus(story) for story in story_texts], _BATCH_SIZE
        )

        qus: dict[str, float] = {
            criterion: sum(1 for r in qus_results if r.get(criterion, False)) / n_stories
            for criterion in _QUS_CRITERIA
        } if n_stories else {criterion: 0.0 for criterion in _QUS_CRITERIA}

        return coverage, correctness, qus
