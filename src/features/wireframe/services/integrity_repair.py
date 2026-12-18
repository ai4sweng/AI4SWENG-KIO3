"""The repair of a skeleton's integrity errors by the LLM, a bounded number of times.

Validation finds what is wrong with a skeleton by rule. When it finds errors, the
LLM gets the skeleton and the issues and returns a corrected skeleton, which is
validated again and kept only when it scores better: fewer errors, or as many errors
and fewer warnings. Warnings travel along with the errors but never start a repair
on their own. When a repair fails or the errors outlast every attempt, a process
note says so among the issues.
"""

from collections.abc import Sequence

from loguru import logger

from src.services.interfaces import ILLM
from src.features.wireframe.domain_models.requirements import FormalRequirement
from src.features.wireframe.domain_models.user_stories import FormalUserStory
from src.features.wireframe.domain_models.validation import WireframeValidationIssue
from src.features.wireframe.services.navigation import drop_redundant_flows
from src.features.wireframe.services.prompting import build_repair_prompt
from src.features.wireframe.services.integrity_validation import (
    validate_skeleton_integrity,
)
from src.features.wireframe.structured_output import WireframeSkeletonSpec

# Most repairs one validation may ask the LLM for.
MAX_REPAIR_ATTEMPTS = 2


def _issue_score(issues: Sequence[WireframeValidationIssue]) -> tuple[int, int]:
    """Return a score where lower values represent fewer validation findings."""
    return (
        sum(issue.severity == "error" for issue in issues),
        sum(issue.severity == "warning" for issue in issues),
    )


def _has_errors(issues: Sequence[WireframeValidationIssue]) -> bool:
    """Return whether any finding is an error, which is what starts a repair."""
    return any(issue.severity == "error" for issue in issues)


async def repair_skeleton(
    llm: ILLM,
    skeleton: WireframeSkeletonSpec,
    issues: list[WireframeValidationIssue],
    requirements: Sequence[FormalRequirement],
    user_stories: Sequence[FormalUserStory],
) -> WireframeSkeletonSpec:
    """Ask the LLM for a complete skeleton with the issues corrected."""
    prompt = build_repair_prompt(skeleton, issues, requirements, user_stories)
    candidate = await llm.generate_structured(prompt, WireframeSkeletonSpec)
    return drop_redundant_flows(candidate)


async def validate_and_repair_skeleton(
    llm: ILLM,
    skeleton: WireframeSkeletonSpec,
    requirements: Sequence[FormalRequirement],
    user_stories: Sequence[FormalUserStory],
    *,
    max_attempts: int = MAX_REPAIR_ATTEMPTS,
) -> tuple[WireframeSkeletonSpec, list[WireframeValidationIssue]]:
    """Validate a skeleton and keep the best of a bounded number of repairs.

    Only errors start a repair; warnings reach the repair alongside any error, but
    never start one on their own. The returned issues are those of the skeleton
    kept, followed by the process notes of the repair: they explain why a repair
    was not applied, and do not describe a defect of the skeleton.
    """
    # Establish the initial candidate and collect process outcomes separately.
    issues = validate_skeleton_integrity(skeleton, requirements, user_stories)

    # Empty when no repair is needed or the repairs remove every error; otherwise it
    # holds repair_failed or repair_max_attempts.
    outcome_issues: list[WireframeValidationIssue] = []

    # Try at most the configured number of repairs, retaining only score improvements.
    for attempt in range(1, max_attempts + 1):
        if not _has_errors(issues):
            break
        current_score = _issue_score(issues)

        # Record the failed attempt while preserving the current best skeleton issues.
        try:
            candidate = await repair_skeleton(
                llm, skeleton, issues, requirements, user_stories
            )
        except Exception as exc:
            logger.warning("Repair attempt {} failed: {}", attempt, exc)
            outcome_issues.append(
                WireframeValidationIssue(
                    code="repair_failed",
                    message=(
                        f"Repair attempt {attempt} failed; kept the best skeleton so "
                        "far."
                    ),
                    severity="warning",
                    entity_type="repair",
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
            "Repair attempt {}: score {} -> {}",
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
                    code="repair_max_attempts",
                    message=(
                        f"The repair reached its maximum of {max_attempts} attempts "
                        "without removing every error; kept the best skeleton so far."
                    ),
                    severity="warning",
                    entity_type="repair",
                )
            )

    # The issues of the skeleton kept, then the process notes of the repair.
    return skeleton, [*issues, *outcome_issues]
