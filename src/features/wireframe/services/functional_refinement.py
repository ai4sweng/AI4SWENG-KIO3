"""Functional refinement: the LLM fixes the judge's necessary findings.

Each attempt asks the LLM to fix the findings the judge marked as necessary, then
validates and repairs the candidate and judges it again. A candidate is kept only
when the judge finds it better, and the attempts are bounded.
"""

from collections.abc import Sequence

from loguru import logger
from src.services.interfaces import ILLM
from src.features.wireframe.domain_models.judgement import (
    AssessmentStatus,
    JudgementFinding,
    JudgementSeverity,
    RecommendationStrength,
    WireframeJudgement,
)
from src.features.wireframe.domain_models.requirements import FormalRequirement
from src.features.wireframe.domain_models.user_stories import FormalUserStory
from src.features.wireframe.domain_models.validation import WireframeValidationIssue
from src.features.wireframe.services.judgement import judge_skeleton
from src.features.wireframe.services.navigation import drop_redundant_flows
from src.features.wireframe.services.prompting import build_functional_refinement_prompt
from src.features.wireframe.services.integrity_repair import (
    validate_and_repair_skeleton,
)
from src.features.wireframe.structured_output import WireframeSkeletonSpec


MAX_FUNCTIONAL_REFINEMENT_ATTEMPTS = 2


def select_required_findings(
    judgement: WireframeJudgement,
) -> list[JudgementFinding]:
    """Return findings whose recommendations require an architecture change."""
    return [
        finding
        for finding in judgement.findings
        if finding.recommendation_strength == RecommendationStrength.necessary
    ]


def judgement_score(
    judgement: WireframeJudgement,
) -> tuple[int, int, int, int, int, int]:
    """Return a lexicographic quality score where lower values are better."""
    # Requirements carry no priority, so any missing requirement counts in full.
    missing_requirements = sum(
        assessment.status == AssessmentStatus.missing
        for assessment in judgement.requirement_assessments
    )
    missing_user_stories = sum(
        assessment.status == AssessmentStatus.missing
        for assessment in judgement.user_story_assessments
    )
    partially_covered = sum(
        assessment.status == AssessmentStatus.partially_covered
        for assessment in [
            *judgement.requirement_assessments,
            *judgement.user_story_assessments,
        ]
    )
    return (
        sum(
            finding.severity == JudgementSeverity.critical
            for finding in judgement.findings
        ),
        missing_requirements,
        missing_user_stories,
        sum(
            finding.severity == JudgementSeverity.error
            for finding in judgement.findings
        ),
        partially_covered,
        sum(
            finding.severity == JudgementSeverity.warning
            for finding in judgement.findings
        ),
    )


async def refine_from_judgement(
    llm: ILLM,
    prompt: str,
) -> WireframeSkeletonSpec:
    """Request a complete skeleton that addresses selected judgement findings."""
    candidate = await llm.generate_structured(prompt, WireframeSkeletonSpec)
    return drop_redundant_flows(candidate)


async def refine_functionally_until_improved(
    llm: ILLM,
    skeleton: WireframeSkeletonSpec,
    validation_issues: list[WireframeValidationIssue],
    judgement: WireframeJudgement,
    requirements: Sequence[FormalRequirement],
    user_stories: Sequence[FormalUserStory],
    *,
    max_attempts: int = MAX_FUNCTIONAL_REFINEMENT_ATTEMPTS,
) -> tuple[WireframeSkeletonSpec, list[WireframeValidationIssue], WireframeJudgement]:
    """Retain the best functional refinement candidate across bounded attempts."""
    current_skeleton = skeleton
    current_issues = validation_issues
    current_judgement = judgement
    current_score = judgement_score(current_judgement)

    # Each attempt starts afresh, so a failed or worse one does not end the budget.
    for attempt in range(1, max_attempts + 1):
        if any(issue.severity == "error" for issue in current_issues):
            break

        findings = select_required_findings(current_judgement)
        if not findings:
            break

        # Fix only the findings that remain necessary on the best skeleton so far.
        prompt = build_functional_refinement_prompt(
            current_skeleton,
            findings,
            requirements,
            user_stories,
        )
        try:
            candidate = await refine_from_judgement(llm, prompt)
            candidate, candidate_issues = await validate_and_repair_skeleton(
                llm,
                candidate,
                requirements,
                user_stories,
            )
            if any(issue.severity == "error" for issue in candidate_issues):
                raise ValueError(
                    "Functional refinement left integrity validation errors."
                )
            candidate_judgement = await judge_skeleton(
                llm,
                candidate,
                requirements,
                user_stories,
            )
        except Exception as exc:
            logger.warning("Functional refinement attempt {} failed: {}", attempt, exc)
            continue

        candidate_score = judgement_score(candidate_judgement)
        logger.info(
            "Functional refinement attempt {}: score {} -> {}",
            attempt,
            current_score,
            candidate_score,
        )
        if candidate_score < current_score:
            current_skeleton = candidate
            current_issues = candidate_issues
            current_judgement = candidate_judgement
            current_score = candidate_score

    return current_skeleton, current_issues, current_judgement
