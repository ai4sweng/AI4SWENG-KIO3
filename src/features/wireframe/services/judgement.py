"""Read-only LLM assessment of wireframe skeleton quality and coverage."""

from collections import Counter
from collections.abc import Mapping, Sequence

from loguru import logger
from src.services.interfaces import ILLM
from src.features.wireframe.domain_models.judgement import (
    AssessmentStatus,
    CapabilityEvidence,
    FeedbackEvidence,
    WireframeJudgement,
)
from src.features.wireframe.domain_models.requirements import FormalRequirement
from src.features.wireframe.domain_models.user_stories import FormalUserStory
from src.features.wireframe.domain_models.wireframe import (
    NavigationFlowBase,
    UIScreenBase,
    WireframeTraceLink,
)
from src.features.wireframe.services.prompting import (
    build_judgement_correction_prompt,
    build_judgement_prompt,
)
from src.features.wireframe.structured_output import WireframeSkeletonSpec


MAX_JUDGEMENT_CORRECTION_ATTEMPTS = 2


async def judge_skeleton(
    llm: ILLM,
    skeleton: WireframeSkeletonSpec,
    requirements: Sequence[FormalRequirement],
    user_stories: Sequence[FormalUserStory],
) -> WireframeJudgement:
    """Generate and validate a non-mutating skeleton assessment."""
    prompt = build_judgement_prompt(skeleton, requirements, user_stories)
    judgement = await llm.generate_structured(prompt, WireframeJudgement)

    # Report every defect in one correction. Sending them one at a time lets the
    # model fix the screen it was told about while an identical mistake on the
    # next screen surfaces only in the following round.
    for attempt in range(1, MAX_JUDGEMENT_CORRECTION_ATTEMPTS + 1):
        errors = collect_judgement_errors(
            judgement, skeleton, requirements, user_stories
        )
        if not errors:
            break

        logger.warning(
            "Judgement validation failed with {} error(s); "
            "requesting correction attempt {}: {}",
            len(errors),
            attempt,
            " | ".join(errors),
        )
        correction_prompt = build_judgement_correction_prompt(
            judgement,
            errors,
            skeleton,
            requirements,
            user_stories,
        )
        judgement = await llm.generate_structured(
            correction_prompt,
            WireframeJudgement,
        )
    else:
        validate_judgement_integrity(judgement, skeleton, requirements, user_stories)

    return judgement


def validate_judgement_integrity(
    judgement: WireframeJudgement,
    skeleton: WireframeSkeletonSpec,
    requirements: Sequence[FormalRequirement],
    user_stories: Sequence[FormalUserStory],
) -> None:
    """Reject a judgement with incomplete assessments or invalid evidence."""
    errors = collect_judgement_errors(judgement, skeleton, requirements, user_stories)
    if errors:
        raise ValueError("\n".join(errors))


def collect_judgement_errors(
    judgement: WireframeJudgement,
    skeleton: WireframeSkeletonSpec,
    requirements: Sequence[FormalRequirement],
    user_stories: Sequence[FormalUserStory],
) -> list[str]:
    """Return every contract violation in a judgement, empty when it is valid.

    Reporting all of them at once is what lets one correction round fix a mistake
    the model repeated across several screens; stopping at the first would teach
    it about a single occurrence per attempt.
    """
    errors: list[str] = []

    # Require one assessment for every input requirement and user story.
    _require_exact_assessment_ids(
        errors,
        "user story",
        [assessment.user_story_id for assessment in judgement.user_story_assessments],
        {user_story.id for user_story in user_stories},
    )
    _require_exact_assessment_ids(
        errors,
        "requirement",
        [assessment.requirement_id for assessment in judgement.requirement_assessments],
        {requirement.ref for requirement in requirements},
    )

    # Index the skeleton and authoritative inputs for the following evidence checks.
    screens_by_id = {screen.id: screen for screen in skeleton.screens}
    screen_ids = set(screens_by_id)
    flows_by_id = {flow.id: flow for flow in skeleton.flows}
    flow_ids = set(flows_by_id)
    trace_links_by_id = {
        trace_link.id: trace_link for trace_link in skeleton.trace_links
    }
    trace_link_ids = set(trace_links_by_id)
    journey_ids = {journey.id for journey in skeleton.information_architecture.journeys}
    requirement_ids = {requirement.ref for requirement in requirements}
    user_story_ids = {user_story.id for user_story in user_stories}

    # Validate realizability evidence supplied for each user story.
    for assessment in judgement.user_story_assessments:
        _require_known_ids(
            errors, "screen", assessment.supporting_screen_ids, screen_ids
        )
        _require_known_ids(errors, "flow", assessment.supporting_flow_ids, flow_ids)
        _require_capability_evidence(
            errors, assessment.supporting_capabilities, screens_by_id
        )
        _require_feedback_evidence(
            errors, assessment.supporting_feedback, screens_by_id
        )
        _validate_assessment(
            errors,
            "user story",
            assessment.user_story_id,
            assessment.status,
            assessment.supporting_screen_ids,
            assessment.supporting_flow_ids,
            assessment.supporting_capabilities,
            assessment.supporting_feedback,
            assessment.gaps,
            flows_by_id,
        )

    # Validate coverage evidence supplied for each requirement.
    for assessment in judgement.requirement_assessments:
        _require_known_ids(
            errors, "screen", assessment.supporting_screen_ids, screen_ids
        )
        _require_known_ids(errors, "flow", assessment.supporting_flow_ids, flow_ids)
        _require_capability_evidence(
            errors, assessment.supporting_capabilities, screens_by_id
        )
        _require_feedback_evidence(
            errors, assessment.supporting_feedback, screens_by_id
        )
        _validate_assessment(
            errors,
            "requirement",
            assessment.requirement_id,
            assessment.status,
            assessment.supporting_screen_ids,
            assessment.supporting_flow_ids,
            assessment.supporting_capabilities,
            assessment.supporting_feedback,
            assessment.gaps,
            flows_by_id,
        )

    # Validate cross-cutting findings and their grounding in inputs and traces.
    _require_unique_ids(
        errors, "finding", [finding.code for finding in judgement.findings]
    )
    for finding in judgement.findings:
        _require_known_ids(errors, "screen", finding.screen_ids, screen_ids)
        _require_known_ids(errors, "flow", finding.flow_ids, flow_ids)
        _require_known_ids(errors, "journey", finding.journey_ids, journey_ids)
        _require_known_ids(errors, "trace link", finding.trace_link_ids, trace_link_ids)
        _require_known_ids(
            errors, "requirement", finding.from_requirement_ids, requirement_ids
        )
        _require_known_ids(
            errors, "user story", finding.from_user_story_ids, user_story_ids
        )
        if not finding.from_requirement_ids and not finding.from_user_story_ids:
            errors.append("Judgement findings must cite a requirement or user story.")
        if bool(finding.recommendation) != (
            finding.recommendation_strength is not None
        ):
            errors.append(
                f"Finding '{finding.code}' must provide a recommendation and its "
                "strength together, or neither."
            )
        _require_relevant_trace_links(
            errors,
            finding.trace_link_ids,
            finding.from_requirement_ids,
            finding.from_user_story_ids,
            trace_links_by_id,
        )

    return errors


def _require_exact_assessment_ids(
    errors: list[str],
    entity_type: str,
    assessment_ids: Sequence[str],
    expected_ids: set[str],
) -> None:
    """Ensure an assessment collection covers each authoritative input once."""
    duplicates = [
        item_id for item_id, count in Counter(assessment_ids).items() if count > 1
    ]
    actual_ids = set(assessment_ids)
    missing = expected_ids - actual_ids
    unknown = actual_ids - expected_ids
    if duplicates or missing or unknown:
        errors.append(
            f"Invalid {entity_type} assessments: missing={sorted(missing)}, "
            f"unknown={sorted(unknown)}, duplicates={sorted(duplicates)}."
        )


def _require_unique_ids(
    errors: list[str], entity_type: str, ids: Sequence[str]
) -> None:
    """Reject repeated identifiers within one judgement collection."""
    duplicates = [item_id for item_id, count in Counter(ids).items() if count > 1]
    if duplicates:
        errors.append(f"Duplicate {entity_type} IDs: {sorted(duplicates)}.")


def _require_known_ids(
    errors: list[str], entity_type: str, ids: Sequence[str], known_ids: set[str]
) -> None:
    """Reject references to identifiers absent from the corresponding source."""
    unknown = set(ids) - known_ids
    if unknown:
        errors.append(
            f"Judgement references unknown {entity_type} IDs: {sorted(unknown)}."
        )


def _require_capability_evidence(
    errors: list[str],
    evidence_items: Sequence[CapabilityEvidence],
    screens_by_id: Mapping[str, UIScreenBase],
) -> None:
    """Ensure each cited capability matches a declaration on its screen."""
    for evidence in evidence_items:
        screen = screens_by_id.get(evidence.screen_id)
        if screen is None or not any(
            capability.type == evidence.type for capability in screen.capabilities
        ):
            errors.append(
                f"Judgement references undeclared capability '{evidence.type.value}' "
                f"on screen '{evidence.screen_id}'."
            )


def _require_feedback_evidence(
    errors: list[str],
    evidence_items: Sequence[FeedbackEvidence],
    screens_by_id: Mapping[str, UIScreenBase],
) -> None:
    """Ensure each cited feedback state matches a declaration on its screen."""
    for evidence in evidence_items:
        screen = screens_by_id.get(evidence.screen_id)
        if screen is None or not any(
            feedback.type == evidence.type
            and feedback.presentation == evidence.presentation
            for feedback in screen.feedback
        ):
            errors.append(
                f"Judgement references undeclared feedback '{evidence.type.value}' "
                f"on screen '{evidence.screen_id}'."
            )


def _validate_assessment(
    errors: list[str],
    entity_type: str,
    entity_id: str,
    status: AssessmentStatus,
    screen_ids: Sequence[str],
    flow_ids: Sequence[str],
    capability_evidence: Sequence[CapabilityEvidence],
    feedback_evidence: Sequence[FeedbackEvidence],
    gaps: Sequence[str],
    flows_by_id: Mapping[str, NavigationFlowBase],
) -> None:
    """Validate status, gaps, and flow connections for one assessment."""
    # Check status-level invariants before comparing the supplied architecture evidence.
    if (
        status in {AssessmentStatus.covered, AssessmentStatus.partially_covered}
        and not screen_ids
    ):
        errors.append(
            f"{entity_type.capitalize()} '{entity_id}' is {status.value} without screen evidence."
        )
    if status == AssessmentStatus.covered and gaps:
        errors.append(
            f"{entity_type.capitalize()} '{entity_id}' is covered but has gaps."
        )
    if status == AssessmentStatus.partially_covered and not gaps:
        errors.append(
            f"{entity_type.capitalize()} '{entity_id}' is partially covered without gaps."
        )
    if status == AssessmentStatus.not_applicable and (
        screen_ids or flow_ids or capability_evidence or feedback_evidence or gaps
    ):
        errors.append(
            f"{entity_type.capitalize()} '{entity_id}' is not applicable but has architecture evidence or gaps."
        )

    # Keep capability, feedback, and flow evidence attached to the listed screens.
    evidence_screen_ids = set(screen_ids)
    evidence_screen_ids.update(item.screen_id for item in capability_evidence)
    evidence_screen_ids.update(item.screen_id for item in feedback_evidence)
    if any(item.screen_id not in screen_ids for item in capability_evidence):
        errors.append(
            f"{entity_type.capitalize()} '{entity_id}' cites capability evidence outside its supporting screens."
        )
    if any(item.screen_id not in screen_ids for item in feedback_evidence):
        errors.append(
            f"{entity_type.capitalize()} '{entity_id}' cites feedback evidence outside its supporting screens."
        )
    for flow_id in flow_ids:
        # An unresolvable flow is already reported by the known-ID check; collecting
        # errors instead of raising means that check no longer halts this one.
        flow = flows_by_id.get(flow_id)
        if flow is None:
            continue
        if {flow.from_screen, flow.to_screen}.isdisjoint(evidence_screen_ids):
            errors.append(
                f"{entity_type.capitalize()} '{entity_id}' cites unrelated flow '{flow_id}'."
            )


def _require_relevant_trace_links(
    errors: list[str],
    trace_link_ids: Sequence[str],
    requirement_ids: Sequence[str],
    user_story_ids: Sequence[str],
    trace_links_by_id: Mapping[str, WireframeTraceLink],
) -> None:
    """Ensure each cited trace link supports a finding source."""
    source_ids = set(requirement_ids) | set(user_story_ids)
    for trace_link_id in trace_link_ids:
        # Unknown trace links are reported by the known-ID check, not indexed here.
        trace_link = trace_links_by_id.get(trace_link_id)
        if trace_link is None:
            continue
        trace_input_ids = {trace_input.id for trace_input in trace_link.from_input}
        if source_ids.isdisjoint(trace_input_ids):
            errors.append(
                f"Trace link '{trace_link_id}' does not support the finding sources."
            )
