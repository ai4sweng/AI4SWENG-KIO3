"""Bounded LLM repair helpers for validated wireframe skeletons."""

from collections.abc import Sequence

from loguru import logger

from src.services.interfaces import ILLM
from src.features.wireframe.domain_models.requirements import FormalRequirement
from src.features.wireframe.domain_models.user_stories import FormalUserStory
from src.features.wireframe.domain_models.validation import WireframeValidationIssue
from src.features.wireframe.services.navigation import drop_redundant_flows
from src.features.wireframe.services.prompting import build_structural_refinement_prompt
from src.features.wireframe.services.integrity_validation import (
    validate_skeleton_integrity,
)
from src.features.wireframe.structured_output import WireframeSkeletonSpec


MAX_REFINEMENT_ATTEMPTS = 2


def _issue_score(issues: Sequence[WireframeValidationIssue]) -> tuple[int, int]:
    """Return a score where lower values represent fewer validation findings."""
    return (
        sum(issue.severity == "error" for issue in issues),
        sum(issue.severity == "warning" for issue in issues),
    )


def _has_errors(issues: Sequence[WireframeValidationIssue]) -> bool:
    """Return whether any finding is an error, which is what starts a repair."""
    return any(issue.severity == "error" for issue in issues)


async def refine_skeleton(
    llm: ILLM,
    skeleton: WireframeSkeletonSpec,
    issues: list[WireframeValidationIssue],
    requirements: Sequence[FormalRequirement],
    user_stories: Sequence[FormalUserStory],
) -> WireframeSkeletonSpec:
    """Request a complete corrected skeleton from the LLM."""
    prompt = build_structural_refinement_prompt(
        skeleton,
        issues,
        requirements,
        user_stories,
    )
    candidate = await llm.generate_structured(prompt, WireframeSkeletonSpec)
    return drop_redundant_flows(candidate)


async def validate_and_refine_skeleton_integrity(
    llm: ILLM,
    skeleton: WireframeSkeletonSpec,
    requirements: Sequence[FormalRequirement],
    user_stories: Sequence[FormalUserStory],
    *,
    max_attempts: int = MAX_REFINEMENT_ATTEMPTS,
) -> tuple[WireframeSkeletonSpec, list[WireframeValidationIssue]]:
    """Validate a skeleton and retain the best bounded LLM repair.

    Only errors start a repair; warnings are reported and reach the repair
    alongside any error, but never start one on their own. The returned issues combine findings from the retained skeleton with process
    outcomes recorded while attempting refinement. Process outcomes explain why
    a repair was not applied; they do not describe a defect in the skeleton.
    """
    # Establish the initial candidate and collect process outcomes separately.
    issues = validate_skeleton_integrity(skeleton, requirements, user_stories)

    # This remains empty when no repair is needed or every attempted repair improves.
    # It contains refinement_failed or refinement_not_improved otherwise.
    outcome_issues: list[WireframeValidationIssue] = []

    # Try at most the configured number of repairs, retaining only score improvements.
    for attempt in range(1, max_attempts + 1):
        if not _has_errors(issues):
            break
        current_score = _issue_score(issues)

        # Record the failed attempt while preserving the current best skeleton issues.
        try:
            candidate = await refine_skeleton(
                llm, skeleton, issues, requirements, user_stories
            )
        except Exception as exc:
            logger.warning("Refinement attempt {} failed: {}", attempt, exc)
            outcome_issues.append(
                WireframeValidationIssue(
                    code="refinement_failed",
                    message=(
                        f"Refinement attempt {attempt} failed; retained the best "
                        "candidate."
                    ),
                    severity="warning",
                    entity_type="refinement",
                )
            )
            break

        # Compare the repaired candidate with the current best using the same validator.
        candidate_issues = validate_skeleton_integrity(
            candidate,
            requirements,
            user_stories,
        )
        candidate_score = _issue_score(candidate_issues)
        logger.info(
            "Refinement attempt {}: score {} -> {}",
            attempt,
            current_score,
            candidate_score,
        )
        if candidate_score < current_score:
            skeleton = candidate
            issues = candidate_issues

    else:
        if _has_errors(issues):
            outcome_issues.append(
                WireframeValidationIssue(
                    code="refinement_max_attempts",
                    message=(
                        f"Refinement reached the maximum of {max_attempts} attempts "
                        "without resolving every error; retained the best candidate."
                    ),
                    severity="warning",
                    entity_type="refinement",
                )
            )

    # Return the retained skeleton's findings together with refinement process outcomes.
    return skeleton, [*issues, *outcome_issues]
