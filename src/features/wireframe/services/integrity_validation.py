"""Rule-based semantic validation for generated wireframe skeletons."""

from collections import Counter
from collections.abc import Collection, Sequence
from itertools import combinations

from src.features.wireframe.domain_models.requirements import FormalRequirement
from src.features.wireframe.domain_models.ui_types import ScreenPurpose
from src.features.wireframe.domain_models.user_stories import FormalUserStory
from src.features.wireframe.domain_models.validation import WireframeValidationIssue
from src.features.wireframe.domain_models.wireframe import (
    Actor,
    FlowTrigger,
    TraceInputRef,
    UserJourney,
)
from src.features.wireframe.services.navigation import NavigationModel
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
    architecture = skeleton.information_architecture
    _validate_duplicate_ids(
        issues, "actor", [actor.id for actor in architecture.actors]
    )
    _validate_duplicate_ids(
        issues, "section", [section.id for section in architecture.sections]
    )
    _validate_duplicate_ids(
        issues, "journey", [journey.id for journey in architecture.journeys]
    )
    _validate_screen_behavior_types(issues, skeleton)

    # Validate the information architecture: sections, actors and the access
    # and persistent navigation each screen declares.
    navigation = NavigationModel(skeleton)
    _validate_sections(issues, skeleton)
    _validate_entry(issues, skeleton, navigation)
    _validate_actors(issues, skeleton, navigation)
    _validate_screen_access(issues, skeleton, navigation)
    _validate_persistent_navigation(issues, skeleton, navigation)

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

    # Check that every journey cites known inputs and can be followed. Not every
    # user story needs one: those about qualities, such as performance,
    # describe no path.
    _validate_journeys(issues, skeleton, navigation, user_stories)

    # Report screens no actor reaches or no input justifies.
    _validate_screen_connectivity(issues, skeleton, navigation, traced_screen_ids)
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


def _validate_sections(
    issues: list[WireframeValidationIssue], skeleton: WireframeSkeletonSpec
) -> None:
    """Report screens in undefined sections and sections without screens."""
    sections = skeleton.information_architecture.sections
    section_ids = {section.id for section in sections}
    for screen in skeleton.screens:
        if screen.section_id not in section_ids:
            issues.append(
                WireframeValidationIssue(
                    code="unknown_section",
                    message=(
                        f"Screen '{screen.id}' belongs to undefined section "
                        f"'{screen.section_id}'."
                    ),
                    entity_type="screen",
                    entity_id=screen.id,
                )
            )

    used_section_ids = {screen.section_id for screen in skeleton.screens}
    for section in sections:
        if section.id not in used_section_ids:
            issues.append(
                WireframeValidationIssue(
                    code="empty_section",
                    message=f"Section '{section.id}' has no screens.",
                    severity="warning",
                    entity_type="section",
                    entity_id=section.id,
                )
            )


def _validate_entry(
    issues: list[WireframeValidationIssue],
    skeleton: WireframeSkeletonSpec,
    navigation: NavigationModel,
) -> None:
    """Report an application entry screen that is missing or not public."""
    entry_screen_id = skeleton.information_architecture.entry_screen_id
    entry = navigation.screens.get(entry_screen_id) if entry_screen_id else None
    if entry is None:
        issues.append(
            WireframeValidationIssue(
                code="unknown_entry_screen",
                message=(
                    "The application has no entry screen."
                    if entry_screen_id is None
                    else "The application enters through undefined screen "
                    f"'{entry_screen_id}'."
                ),
                entity_type="information_architecture",
            )
        )
    elif not entry.is_public:
        # Whoever arrives has not signed in yet, so the entry opens for anyone.
        issues.append(
            WireframeValidationIssue(
                code="entry_not_public",
                message=(
                    f"The application enters through '{entry.id}', which requires "
                    "signing in; the entry screen must be public."
                ),
                entity_type="screen",
                entity_id=entry.id,
            )
        )


def _validate_actors(
    issues: list[WireframeValidationIssue],
    skeleton: WireframeSkeletonSpec,
    navigation: NavigationModel,
) -> None:
    """Report sign-in screens, and screens after signing in, that do not work."""
    entry = navigation.screens.get(navigation.entry_screen_id or "")
    enters_through_sign_in = entry is not None and entry.purpose == ScreenPurpose.auth

    for actor in skeleton.information_architecture.actors:
        if actor.sign_in_screen_id is not None:
            sign_in = navigation.screens.get(actor.sign_in_screen_id)
            if sign_in is None:
                problem = "an undefined screen"
            elif sign_in.purpose != ScreenPurpose.auth:
                problem = (
                    f"a screen whose purpose is '{sign_in.purpose.value}', not 'auth'"
                )
            else:
                problem = ""
            if problem:
                issues.append(
                    WireframeValidationIssue(
                        code="invalid_sign_in_screen",
                        message=(
                            f"Actor '{actor.id}' signs in on "
                            f"'{actor.sign_in_screen_id}', {problem}."
                        ),
                        entity_type="actor",
                        entity_id=actor.id,
                    )
                )

        after_sign_in = actor.after_sign_in_screen_id
        if after_sign_in is not None:
            target = navigation.screens.get(after_sign_in)
            if actor.sign_in_screen_id is None:
                problem = "but it has no account to sign in with"
            elif target is None:
                problem = "an undefined screen"
            elif target.purpose == ScreenPurpose.auth:
                problem = "an access screen"
            elif not navigation.can_open(actor.id, after_sign_in):
                problem = "a screen it cannot open"
            else:
                problem = ""
            if problem:
                issues.append(
                    WireframeValidationIssue(
                        code="invalid_after_sign_in_screen",
                        message=(
                            f"Actor '{actor.id}' goes to '{after_sign_in}' after "
                            f"signing in, {problem}."
                        ),
                        entity_type="actor",
                        entity_id=actor.id,
                    )
                )
        elif actor.sign_in_screen_id is not None and enters_through_sign_in:
            # Arriving at the application leads straight to its sign-in screen,
            # so signing in from there has no screen to return to.
            issues.append(
                WireframeValidationIssue(
                    code="missing_after_sign_in_screen",
                    message=(
                        f"Actor '{actor.id}' has no screen to go to after signing "
                        "in, and the application enters through its sign-in "
                        "screen, so there is none to return to."
                    ),
                    entity_type="actor",
                    entity_id=actor.id,
                )
            )


def _validate_screen_access(
    issues: list[WireframeValidationIssue],
    skeleton: WireframeSkeletonSpec,
    navigation: NavigationModel,
) -> None:
    """Report screens whose public flag and allowed actors do not agree."""
    for screen in skeleton.screens:
        allowed_actor_ids = list(dict.fromkeys(screen.allowed_actor_ids))
        for actor_id in allowed_actor_ids:
            if actor_id not in navigation.actors:
                issues.append(
                    WireframeValidationIssue(
                        code="unknown_actor",
                        message=(
                            f"Screen '{screen.id}' admits undefined actor '{actor_id}'."
                        ),
                        entity_type="screen",
                        entity_id=screen.id,
                    )
                )

        if screen.is_public:
            # Anyone opens a public screen, so a list there says nothing and
            # only invites reading it as a restriction.
            if allowed_actor_ids:
                issues.append(
                    WireframeValidationIssue(
                        code="public_screen_lists_actors",
                        message=(
                            f"Screen '{screen.id}' is public but lists allowed "
                            "actors; anyone can open it."
                        ),
                        severity="warning",
                        entity_type="screen",
                        entity_id=screen.id,
                    )
                )
            continue

        if not allowed_actor_ids:
            issues.append(
                WireframeValidationIssue(
                    code="missing_allowed_actors",
                    message=(
                        f"Screen '{screen.id}' requires signing in but allows no actor."
                    ),
                    entity_type="screen",
                    entity_id=screen.id,
                )
            )
        if screen.purpose == ScreenPurpose.auth:
            # Access screens are where signing in happens, so they cannot
            # require it.
            issues.append(
                WireframeValidationIssue(
                    code="access_screen_not_public",
                    message=(
                        f"Access screen '{screen.id}' requires signing in; access "
                        "screens must be public."
                    ),
                    entity_type="screen",
                    entity_id=screen.id,
                )
            )
        for actor_id in allowed_actor_ids:
            actor = navigation.actors.get(actor_id)
            if actor is not None and actor.sign_in_screen_id is None:
                issues.append(
                    WireframeValidationIssue(
                        code="actor_without_account_on_private_screen",
                        message=(
                            f"Screen '{screen.id}' requires signing in but allows "
                            f"actor '{actor_id}', who has no account."
                        ),
                        entity_type="screen",
                        entity_id=screen.id,
                    )
                )


def _validate_persistent_navigation(
    issues: list[WireframeValidationIssue],
    skeleton: WireframeSkeletonSpec,
    navigation: NavigationModel,
) -> None:
    """Report persistent links to undefined screens or to other sections."""
    for screen in skeleton.screens:
        for field_name, target_ids in (
            ("global_navigation", screen.global_navigation),
            ("section_navigation", screen.section_navigation),
        ):
            for target_id in dict.fromkeys(target_ids):
                target = navigation.screens.get(target_id)
                if target is None:
                    issues.append(
                        WireframeValidationIssue(
                            code="unknown_navigation_target",
                            message=(
                                f"Screen '{screen.id}' field '{field_name}' "
                                f"references undefined screen '{target_id}'."
                            ),
                            entity_type="screen",
                            entity_id=screen.id,
                        )
                    )
                elif (
                    field_name == "section_navigation"
                    and target.section_id != screen.section_id
                ):
                    issues.append(
                        WireframeValidationIssue(
                            code="section_navigation_outside_section",
                            message=(
                                f"Screen '{screen.id}' lists '{target_id}' in its "
                                f"section navigation, but '{target_id}' belongs "
                                f"to section '{target.section_id}', not "
                                f"'{screen.section_id}'."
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


def _validate_journeys(
    issues: list[WireframeValidationIssue],
    skeleton: WireframeSkeletonSpec,
    navigation: NavigationModel,
    user_stories: Sequence[FormalUserStory],
) -> None:
    """Report journeys that cite undefined inputs or cannot be followed."""
    journeys = skeleton.information_architecture.journeys
    user_story_ids = {user_story.id for user_story in user_stories}
    # Submitting a form, such as a registration, may sign the actor in on the way.
    submissions = {
        (flow.from_screen, flow.to_screen)
        for flow in skeleton.flows
        if flow.trigger == FlowTrigger.submission
    }
    for journey in journeys:
        screens = [step.screen_id for step in journey.steps]
        known_actor = journey.actor_id in navigation.actors
        if not known_actor:
            issues.append(
                WireframeValidationIssue(
                    code="unknown_actor",
                    message=(
                        f"Journey '{journey.id}' is followed by undefined actor "
                        f"'{journey.actor_id}'."
                    ),
                    entity_type="journey",
                    entity_id=journey.id,
                )
            )

        # Undefined stories and screens share one code, like dangling references.
        unknown_references = [
            f"user story '{story_id}', which is not present in the input"
            for story_id in dict.fromkeys(journey.user_story_ids)
            if story_id not in user_story_ids
        ] + [
            f"undefined screen '{step}'"
            for step in dict.fromkeys(screens)
            if step not in navigation.screens
        ]
        for reference in unknown_references:
            issues.append(
                WireframeValidationIssue(
                    code="unknown_journey_reference",
                    message=f"Journey '{journey.id}' references {reference}.",
                    entity_type="journey",
                    entity_id=journey.id,
                )
            )

        if known_actor:
            for step in dict.fromkeys(screens):
                if step in navigation.screens and not navigation.can_open(
                    journey.actor_id, step
                ):
                    issues.append(
                        WireframeValidationIssue(
                            code="journey_step_not_allowed",
                            message=(
                                f"Journey '{journey.id}' goes through screen "
                                f"'{step}', which actor '{journey.actor_id}' "
                                "cannot open."
                            ),
                            entity_type="journey",
                            entity_id=journey.id,
                        )
                    )

        if journey.steps[0].optional or journey.steps[-1].optional:
            issues.append(
                WireframeValidationIssue(
                    code="optional_journey_end",
                    message=(
                        f"Journey '{journey.id}' marks its first or last step as "
                        "optional, but a journey always goes through both."
                    ),
                    entity_type="journey",
                    entity_id=journey.id,
                )
            )
        if known_actor:
            _validate_journey_start(issues, journey, navigation)

        # The journey must hold however the actor follows it: through every
        # optional step and skipping each combination of them.
        broken: set[tuple[str, str]] = set()
        skips_sign_in = False
        for skipped, sequence in _journey_variants(journey):
            when = (
                " when it skips " + ", ".join(f"'{screen}'" for screen in skipped)
                if skipped
                else ""
            )
            for index in range(1, len(sequence)):
                previous, step = sequence[index - 1], sequence[index]
                if (
                    previous in navigation.screens
                    and step in navigation.screens
                    and (previous, step) not in broken
                    and not _steps_are_joined(navigation, sequence, index)
                ):
                    broken.add((previous, step))
                    issues.append(
                        WireframeValidationIssue(
                            code="broken_journey",
                            message=(
                                f"Journey '{journey.id}' has no link from step "
                                f"'{previous}' to step '{step}'{when}."
                            ),
                            entity_type="journey",
                            entity_id=journey.id,
                        )
                    )
            if not known_actor or skips_sign_in:
                continue
            unsigned = _screen_before_signing_in(
                navigation, navigation.actors[journey.actor_id], sequence, submissions
            )
            if unsigned is not None:
                skips_sign_in = True
                issues.append(
                    WireframeValidationIssue(
                        code="journey_skips_sign_in",
                        message=(
                            f"Journey '{journey.id}' reaches screen '{unsigned}' "
                            f"before its actor signs in{when}."
                        ),
                        entity_type="journey",
                        entity_id=journey.id,
                    )
                )


def _validate_journey_start(
    issues: list[WireframeValidationIssue],
    journey: UserJourney,
    navigation: NavigationModel,
) -> None:
    """Report a journey that does not start where its actor enters the application.

    That is the entry screen, or the actor's own sign-in screen when the entry
    does not lead to it, as with a back office signed in to on its own.
    """
    first = journey.steps[0].screen_id
    entry = navigation.entry_screen_id
    # A missing entry or an undefined first step is reported on its own.
    if entry is None or first not in navigation.screens:
        return
    sign_in = navigation.actors[journey.actor_id].sign_in_screen_id
    starts = [entry]
    if sign_in is not None and sign_in not in navigation.reachable_without_session():
        starts.append(sign_in)
    if first in starts:
        return
    issues.append(
        WireframeValidationIssue(
            code="journey_not_from_entry",
            message=(
                f"Journey '{journey.id}' starts on screen '{first}', not where its "
                "actor enters the application: "
                + " or ".join(f"'{screen}'" for screen in starts)
                + "."
            ),
            entity_type="journey",
            entity_id=journey.id,
        )
    )


def _journey_variants(journey: UserJourney) -> list[tuple[list[str], list[str]]]:
    """Return each way of following a journey, with the optional steps it skips.

    The first way goes through every step. The first and last steps are always
    taken, even when marked optional, which is reported on its own.
    """
    optional = [
        index
        for index in range(1, len(journey.steps) - 1)
        if journey.steps[index].optional
    ]
    variants = []
    for count in range(len(optional) + 1):
        for skipped in combinations(optional, count):
            variants.append(
                (
                    [journey.steps[index].screen_id for index in skipped],
                    [
                        step.screen_id
                        for index, step in enumerate(journey.steps)
                        if index not in skipped
                    ],
                )
            )
    return variants


def _screen_before_signing_in(
    navigation: NavigationModel,
    actor: Actor,
    sequence: Sequence[str],
    submissions: set[tuple[str, str]],
) -> str | None:
    """Return the first screen a journey reaches that needs its actor signed in, if
    the actor has not signed in by then.

    A journey starts without a session. The actor signs in by going through its
    sign-in screen, or by submitting a form that leads straight to the screen,
    as a registration may. An actor without an account never signs in, and
    whether it can open a screen is reported on its own.
    """
    if actor.sign_in_screen_id is None:
        return None
    signed_in = False
    for index, screen_id in enumerate(sequence):
        screen = navigation.screens.get(screen_id)
        if screen_id == actor.sign_in_screen_id:
            signed_in = True
        if screen is None or screen.is_public or signed_in:
            continue
        if index > 0 and (sequence[index - 1], screen_id) in submissions:
            signed_in = True
            continue
        return screen_id
    return None


def _steps_are_joined(
    navigation: NavigationModel, steps: Sequence[str], index: int
) -> bool:
    """Return whether a journey can go from the step before ``index`` to it."""
    previous, step = steps[index - 1], steps[index]
    if step == previous or step in navigation.links(previous):
        return True

    # A detour: the previous step links to a screen that requires signing in
    # on this step.
    if any(
        step in navigation.sign_in_screens_for(target)
        for target in navigation.links(previous)
    ):
        return True

    # After signing in, the journey continues to the screen requested before
    # the detour, or to where signing in takes the actor: a fixed screen, or
    # back to the screen it came from, or to the application's entry screen
    # when it came from none.
    if previous in navigation.sign_in_screen_ids:
        before = steps[index - 2] if index >= 2 else None
        if before is not None and step in navigation.links(before):
            return True
        # A journey that starts on the sign-in screen may have requested the
        # next step directly, for instance by its URL.
        if before is None and previous in navigation.sign_in_screens_for(step):
            return True
        for actor in navigation.actors.values():
            if actor.sign_in_screen_id != previous:
                continue
            if actor.after_sign_in_screen_id is not None:
                if step == actor.after_sign_in_screen_id:
                    return True
            elif step == (before if before is not None else navigation.entry_screen_id):
                return True
    return False


def _validate_screen_connectivity(
    issues: list[WireframeValidationIssue],
    skeleton: WireframeSkeletonSpec,
    navigation: NavigationModel,
    traced_screen_ids: set[str],
) -> None:
    """Report screens without navigation or traceability coverage.

    Both are errors: a screen nobody reaches is broken navigation, and a
    screen no input justifies breaks the traceability the skeleton promises.
    """
    # A screen is reachable when an actor that can open it gets there from its
    # entry or sign-in screen, through flows, persistent navigation and sign-in
    # detours. A self-loop goes nowhere, so it cannot make a screen reachable.
    reachable_screen_ids = navigation.reachable()

    for screen in skeleton.screens:
        # Evaluate navigation coverage and requirement/user-story traceability separately.
        # Every screen must be reachable by some actor, and every screen must be
        # traced to at least one requirement, user story or feedback request.
        if screen.id not in reachable_screen_ids:
            issues.append(
                WireframeValidationIssue(
                    code="unreachable_screen",
                    message=(
                        f"Screen '{screen.id}' cannot be reached from the entry "
                        "screen of any actor that can open it."
                    ),
                    entity_type="screen",
                    entity_id=screen.id,
                )
            )
        if screen.id not in traced_screen_ids:
            issues.append(
                WireframeValidationIssue(
                    code="untraced_screen",
                    message=f"Screen '{screen.id}' has no trace link.",
                    entity_type="screen",
                    entity_id=screen.id,
                )
            )
