"""Rule-based semantic validation for generated wireframe skeletons."""

from collections import Counter
from collections.abc import Collection, Sequence

from src.features.wireframe.domain_models.requirements import FormalRequirement
from src.features.wireframe.domain_models.user_stories import FormalUserStory
from src.features.wireframe.domain_models.validation import (
    Mode,
    WireframeValidationIssue,
)
from src.features.wireframe.domain_models.wireframe import TraceInputRef
from src.features.wireframe.structured_output import WireframeSkeletonSpec


_INTERACTIVE_TRIGGERS = {"navigation", "selection", "action", "submission"}

# How each trace input type is named in issue messages.
_INPUT_TYPE_NAMES = {
    "requirement": "requirement",
    "user_story": "user story",
    "feedback": "feedback request",
}


def validate_skeleton_integrity(
    skeleton: WireframeSkeletonSpec,
    requirements: Sequence[FormalRequirement],
    user_stories: Sequence[FormalUserStory],
    mode: Mode = "draft",
    *,
    feedback_request_ids: Collection[str] = (),
) -> list[WireframeValidationIssue]:
    """Return deterministic structural and quality findings for a skeleton.

    `feedback_request_ids` are the requests a refined run reflects (FB-1,
    FB-2...). Trace links may cite them like requirements and user stories. A
    generated run has none.
    """
    # Build authoritative ID sets before validating cross-references.
    issues: list[WireframeValidationIssue] = []
    screen_ids = {screen.id for screen in skeleton.screens}
    # The identifiers a trace input may cite, by input type.
    known_input_ids = {
        "requirement": {requirement.ref for requirement in requirements},
        "user_story": {user_story.id for user_story in user_stories},
        "feedback": set(feedback_request_ids),
    }

    # Check for duplicate identifiers and repeated screen behavior types.
    _validate_duplicate_ids(
        issues, "screen", [screen.id for screen in skeleton.screens]
    )
    _validate_duplicate_ids(issues, "flow", [flow.id for flow in skeleton.flows])
    _validate_duplicate_ids(
        issues, "trace_link", [trace_link.id for trace_link in skeleton.trace_links]
    )
    _validate_screen_behavior_types(issues, skeleton)

    # Validate navigation targets and interaction labels.
    for flow in skeleton.flows:
        _validate_flow_references(
            issues, flow.id, flow.from_screen, flow.to_screen, screen_ids
        )
        if flow.trigger.value in _INTERACTIVE_TRIGGERS and not flow.trigger_label:
            issues.append(
                WireframeValidationIssue(
                    code="missing_trigger_label",
                    message=(
                        f"Flow '{flow.id}' uses interactive trigger "
                        f"'{flow.trigger.value}' without a trigger label."
                    ),
                    severity="warning",
                    entity_type="flow",
                    entity_id=flow.id,
                )
            )

    # Detect duplicate routes and semantically identical transitions.
    _validate_duplicate_routes(issues, skeleton)
    _validate_duplicate_flows(issues, skeleton)

    # Validate trace targets and their references to authoritative inputs.
    # Every screen must be traced to at least one requirement, user story or
    # feedback request, and every trace input must resolve to a known ID.
    traced_screen_ids: set[str] = set()
    for trace_link in skeleton.trace_links:
        if trace_link.to_screen not in screen_ids:
            issues.append(
                WireframeValidationIssue(
                    code="dangling_reference",
                    message=(
                        f"Trace link '{trace_link.id}' references undefined screen "
                        f"'{trace_link.to_screen}'."
                    ),
                    entity_type="trace_link",
                    entity_id=trace_link.id,
                )
            )
        else:
            traced_screen_ids.add(trace_link.to_screen)

        _validate_trace_inputs(
            issues,
            trace_link.id,
            trace_link.from_input,
            known_input_ids,
        )

    # Report disconnected or untraced screens as quality findings.
    _validate_screen_connectivity(issues, skeleton, traced_screen_ids, mode)
    return issues


def _validate_duplicate_ids(
    issues: list[WireframeValidationIssue], entity_type: str, ids: Sequence[str]
) -> None:
    """Report duplicated identifiers within one skeleton collection."""
    # Count all identifiers first so each duplicated value produces one issue.
    for entity_id, count in Counter(ids).items():
        if count > 1:
            issues.append(
                WireframeValidationIssue(
                    code="duplicate_id",
                    message=(
                        f"{entity_type.replace('_', ' ').capitalize()} ID "
                        f"'{entity_id}' appears {count} times."
                    ),
                    entity_type=entity_type,
                    entity_id=entity_id,
                )
            )


def _validate_screen_behavior_types(
    issues: list[WireframeValidationIssue], skeleton: WireframeSkeletonSpec
) -> None:
    """Report repeated capability or feedback types on the same screen."""
    for screen in skeleton.screens:
        # Apply the same duplicate-type rule independently to capabilities and feedback.
        for behavior_type, values in (
            (
                "capability",
                [capability.type.value for capability in screen.capabilities],
            ),
            ("feedback", [feedback.type.value for feedback in screen.feedback]),
        ):
            # A type may have several descriptions, but it must appear only once per screen.
            duplicates = [
                value for value, count in Counter(values).items() if count > 1
            ]
            for duplicate in duplicates:
                issues.append(
                    WireframeValidationIssue(
                        code="duplicate_screen_behavior",
                        message=(
                            f"Screen '{screen.id}' declares '{duplicate}' {behavior_type} "
                            "more than once."
                        ),
                        entity_type="screen",
                        entity_id=screen.id,
                    )
                )


def _validate_flow_references(
    issues: list[WireframeValidationIssue],
    flow_id: str,
    from_screen: str,
    to_screen: str,
    screen_ids: set[str],
) -> None:
    """Report navigation endpoints that do not resolve to a screen."""
    # Check both ends of the flow with the same rule while preserving the faulty field name.
    for field_name, screen_id in (
        ("from_screen", from_screen),
        ("to_screen", to_screen),
    ):
        if screen_id not in screen_ids:
            issues.append(
                WireframeValidationIssue(
                    code="dangling_reference",
                    message=(
                        f"Flow '{flow_id}' field '{field_name}' references undefined "
                        f"screen '{screen_id}'."
                    ),
                    entity_type="flow",
                    entity_id=flow_id,
                )
            )


def _validate_duplicate_routes(
    issues: list[WireframeValidationIssue], skeleton: WireframeSkeletonSpec
) -> None:
    """Report routes assigned to more than one screen."""
    # Build counts from every screen route, then report only collisions.
    route_counts = Counter(screen.route for screen in skeleton.screens)
    for route, count in route_counts.items():
        if count > 1:
            issues.append(
                WireframeValidationIssue(
                    code="duplicate_route",
                    message=f"Route '{route}' is assigned to {count} screens.",
                    entity_type="screen",
                    entity_id=route,
                )
            )


def _validate_duplicate_flows(
    issues: list[WireframeValidationIssue], skeleton: WireframeSkeletonSpec
) -> None:
    """Report transitions with an identical origin, destination, trigger, and condition."""
    # This tuple contains every property that distinguishes one transition from another.
    flow_keys = Counter(
        (flow.from_screen, flow.to_screen, flow.trigger.value, flow.condition)
        for flow in skeleton.flows
    )
    for flow_key, count in flow_keys.items():
        if count > 1:
            # Unpack the key only for the diagnostic shown to the caller.
            from_screen, to_screen, trigger, condition = flow_key
            condition_suffix = f" with condition '{condition}'" if condition else ""
            issues.append(
                WireframeValidationIssue(
                    code="duplicate_flow",
                    message=(
                        f"Flow from '{from_screen}' to '{to_screen}' using '{trigger}' "
                        f"appears {count} times{condition_suffix}."
                    ),
                    entity_type="flow",
                )
            )


def _validate_trace_inputs(
    issues: list[WireframeValidationIssue],
    trace_link_id: str,
    trace_inputs: Sequence[TraceInputRef],
    known_input_ids: dict[str, set[str]],
) -> None:
    """Report repeated or invalid trace inputs."""
    # Tracks the combination of input type and ID to detect duplicates within a single trace link.
    seen_inputs: set[tuple[str, str]] = set()
    for trace_input in trace_inputs:
        input_key = (trace_input.input_type, trace_input.id)
        if input_key in seen_inputs:
            issues.append(
                WireframeValidationIssue(
                    code="duplicate_trace_input",
                    message=(
                        f"Trace link '{trace_link_id}' references "
                        f"{trace_input.input_type} '{trace_input.id}' more than once."
                    ),
                    entity_type="trace_link",
                    entity_id=trace_link_id,
                )
            )
        seen_inputs.add(input_key)

        if trace_input.id in known_input_ids[trace_input.input_type]:
            # The input resolves within its declared namespace, so it needs no issue.
            continue

        # A known ID in another namespace is mislabeled; otherwise it is unknown.
        known_elsewhere = any(
            trace_input.id in ids
            for input_type, ids in known_input_ids.items()
            if input_type != trace_input.input_type
        )
        code = "trace_input_type_mismatch" if known_elsewhere else "unknown_trace_input"
        expected_type = _INPUT_TYPE_NAMES[trace_input.input_type]
        issues.append(
            WireframeValidationIssue(
                code=code,
                message=(
                    f"Trace link '{trace_link_id}' references {expected_type} "
                    f"'{trace_input.id}', which is not present in the input."
                ),
                entity_type="trace_link",
                entity_id=trace_link_id,
            )
        )


def _validate_screen_connectivity(
    issues: list[WireframeValidationIssue],
    skeleton: WireframeSkeletonSpec,
    traced_screen_ids: set[str],
    mode: Mode,
) -> None:
    """Report screens without navigation or traceability coverage."""
    # A screen is connected when it occurs at either end of at least one flow that
    # reaches another screen. A self-loop refines the screen the user is already on,
    # so it carries no navigation and cannot connect a screen on its own.
    connected_screen_ids = {
        screen_id
        for flow in skeleton.flows
        if flow.from_screen != flow.to_screen
        for screen_id in (flow.from_screen, flow.to_screen)
    }
    # Structural quality gaps are advisory in drafts and blocking in strict validation.
    quality_severity = "error" if mode == "strict" else "warning"

    for screen in skeleton.screens:
        # Evaluate navigation coverage and requirement/user-story traceability separately.
        # Every screen must be origin or destination of at least one flow,
        # and every screen must be traced to at least one requirement or user story.
        if screen.id not in connected_screen_ids:
            issues.append(
                WireframeValidationIssue(
                    code="orphan_screen",
                    message=f"Screen '{screen.id}' has no flow to or from another screen.",
                    severity=quality_severity,
                    entity_type="screen",
                    entity_id=screen.id,
                )
            )
        if screen.id not in traced_screen_ids:
            issues.append(
                WireframeValidationIssue(
                    code="untraced_screen",
                    message=f"Screen '{screen.id}' has no trace link.",
                    severity=quality_severity,
                    entity_type="screen",
                    entity_id=screen.id,
                )
            )
