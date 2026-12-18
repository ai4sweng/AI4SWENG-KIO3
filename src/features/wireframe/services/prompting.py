"""Prompt builders for wireframe generation pipeline stages."""

import json
from collections.abc import Sequence
from dataclasses import asdict

from src.features.wireframe.domain_models.feedback import FeedbackRequest
from src.features.wireframe.domain_models.judgement import (
    JudgementFinding,
    WireframeJudgement,
)
from src.features.wireframe.domain_models.requirements import FormalRequirement
from src.features.wireframe.domain_models.retrieval import UIRetrievalHit
from src.features.wireframe.domain_models.uikb import UIKBItemType
from src.features.wireframe.domain_models.user_stories import FormalUserStory
from src.features.wireframe.domain_models.validation import WireframeValidationIssue
from src.features.wireframe import prompts
from src.features.wireframe.services.navigation import NavigationModel
from src.features.wireframe.services.setup import serialize_user_stories
from src.features.wireframe.structured_output import (
    WireframeFeedbackRefinement,
    WireframeSkeletonSpec,
)


def build_skeleton_prompt(
    requirements: Sequence[FormalRequirement],
    user_stories: Sequence[FormalUserStory],
    hits: Sequence[UIRetrievalHit],
) -> str:
    """Build the initial wireframe-skeleton generation prompt."""
    return prompts.render(
        prompts.TEMPLATES["skeleton_generation"],
        requirements=json.dumps(_requirements_for_prompt(requirements), indent=2),
        user_stories=json.dumps(serialize_user_stories(user_stories), indent=2),
        uikb_context=_render_uikb_context(hits),
        schema=json.dumps(WireframeSkeletonSpec.model_json_schema(), indent=2),
    )


def build_repair_prompt(
    skeleton: WireframeSkeletonSpec,
    issues: Sequence[WireframeValidationIssue],
    requirements: Sequence[FormalRequirement],
    user_stories: Sequence[FormalUserStory],
) -> str:
    """Build the prompt that asks the LLM to repair a skeleton's integrity issues."""
    return prompts.render(
        prompts.TEMPLATES["skeleton_repair"],
        skeleton=json.dumps(skeleton.model_dump(mode="json"), indent=2),
        issues=json.dumps([asdict(issue) for issue in issues], indent=2),
        requirements=json.dumps(_requirements_for_prompt(requirements), indent=2),
        user_stories=json.dumps(serialize_user_stories(user_stories), indent=2),
        schema=json.dumps(WireframeSkeletonSpec.model_json_schema(), indent=2),
    )


def build_judgement_prompt(
    skeleton: WireframeSkeletonSpec,
    requirements: Sequence[FormalRequirement],
    user_stories: Sequence[FormalUserStory],
) -> str:
    """Build the prompt used to assess a structurally valid skeleton."""
    return prompts.render(
        prompts.TEMPLATES["skeleton_judgement"],
        skeleton=json.dumps(skeleton.model_dump(mode="json"), indent=2),
        requirements=json.dumps(_requirements_for_prompt(requirements), indent=2),
        user_stories=json.dumps(serialize_user_stories(user_stories), indent=2),
        screen_ids=json.dumps([screen.id for screen in skeleton.screens]),
        flow_ids=json.dumps([flow.id for flow in skeleton.flows]),
        trace_link_ids=json.dumps(
            [trace_link.id for trace_link in skeleton.trace_links]
        ),
        journey_ids=json.dumps(
            [journey.id for journey in skeleton.information_architecture.journeys]
        ),
        screen_evidence=_render_screen_evidence(skeleton),
        derived_navigation=render_derived_navigation(skeleton),
        schema=json.dumps(WireframeJudgement.model_json_schema(), indent=2),
    )


def build_judgement_correction_prompt(
    judgement: WireframeJudgement,
    validation_errors: Sequence[str],
    skeleton: WireframeSkeletonSpec,
    requirements: Sequence[FormalRequirement],
    user_stories: Sequence[FormalUserStory],
) -> str:
    """Build the prompt used to correct an invalid judgement response."""
    return prompts.render(
        prompts.TEMPLATES["skeleton_judgement_correction"],
        judgement=json.dumps(judgement.model_dump(mode="json"), indent=2),
        validation_errors=json.dumps(list(validation_errors), indent=2),
        skeleton=json.dumps(skeleton.model_dump(mode="json"), indent=2),
        requirements=json.dumps(_requirements_for_prompt(requirements), indent=2),
        user_stories=json.dumps(serialize_user_stories(user_stories), indent=2),
        screen_ids=json.dumps([screen.id for screen in skeleton.screens]),
        flow_ids=json.dumps([flow.id for flow in skeleton.flows]),
        trace_link_ids=json.dumps(
            [trace_link.id for trace_link in skeleton.trace_links]
        ),
        journey_ids=json.dumps(
            [journey.id for journey in skeleton.information_architecture.journeys]
        ),
        screen_evidence=_render_screen_evidence(skeleton),
        schema=json.dumps(WireframeJudgement.model_json_schema(), indent=2),
    )


def build_functional_refinement_prompt(
    skeleton: WireframeSkeletonSpec,
    findings: Sequence[JudgementFinding],
    requirements: Sequence[FormalRequirement],
    user_stories: Sequence[FormalUserStory],
) -> str:
    """Build the prompt that asks the LLM to fix the judge's necessary findings."""
    return prompts.render(
        prompts.TEMPLATES["skeleton_functional_refinement"],
        skeleton=json.dumps(skeleton.model_dump(mode="json"), indent=2),
        findings=json.dumps(
            [finding.model_dump(mode="json") for finding in findings],
            indent=2,
        ),
        requirements=json.dumps(_requirements_for_prompt(requirements), indent=2),
        user_stories=json.dumps(serialize_user_stories(user_stories), indent=2),
        # The judge counted this navigation, so its findings may rely on it.
        derived_navigation=render_derived_navigation(skeleton),
        schema=json.dumps(WireframeSkeletonSpec.model_json_schema(), indent=2),
    )


def build_feedback_refinement_prompt(
    skeleton: WireframeSkeletonSpec,
    feedback: str,
    previous_requests: Sequence[FeedbackRequest],
    requirements: Sequence[FormalRequirement],
    user_stories: Sequence[FormalUserStory],
) -> str:
    """Build the prompt used to revise a skeleton from user feedback."""
    return prompts.render(
        prompts.TEMPLATES["skeleton_feedback_refinement"],
        skeleton=json.dumps(skeleton.model_dump(mode="json"), indent=2),
        feedback=feedback,
        previous_requests=previous_requests,
        previous_requests_json=json.dumps(
            [request.model_dump(mode="json") for request in previous_requests],
            indent=2,
        ),
        # New requests continue the numbering of the ones already applied.
        next_request_number=len(previous_requests) + 1,
        requirements=json.dumps(_requirements_for_prompt(requirements), indent=2),
        user_stories=json.dumps(serialize_user_stories(user_stories), indent=2),
        schema=json.dumps(WireframeFeedbackRefinement.model_json_schema(), indent=2),
    )


def _requirements_for_prompt(
    requirements: Sequence[FormalRequirement],
) -> list[dict]:
    """Serialize requirements for the model, without their database identifier.

    Each requirement carries two identifiers. The model must cite only `ref`; showing
    it the numeric database `id` as well invites it to cite that instead, and the
    trace would then point at nothing it can be validated against.
    """
    return [
        requirement.model_dump(mode="json", exclude={"id"})
        for requirement in requirements
    ]


def _render_screen_evidence(skeleton: WireframeSkeletonSpec) -> str:
    """List the capability and feedback types each screen actually declares.

    Evidence is validated per screen, which is stricter than the identifier checks,
    so the judge needs the same kind of allowlist it already gets for IDs. Without
    it, a capability that merely suits the screen's description reads as valid.
    """
    if not skeleton.screens:
        return "No screens are declared."

    lines: list[str] = []
    for screen in skeleton.screens:
        capabilities = (
            ", ".join(capability.type.value for capability in screen.capabilities)
            or "none"
        )
        feedback = (
            ", ".join(
                f"{item.type.value}/{item.presentation.value}"
                for item in screen.feedback
            )
            or "none"
        )
        lines.append(
            f"- {screen.id}: capabilities [{capabilities}]; feedback [{feedback}]"
        )
    return "\n".join(lines)


def render_derived_navigation(skeleton: WireframeSkeletonSpec) -> str:
    """Describe the navigation the skeleton implies without writing it as flows.

    Screens that share a menu are listed together, so a header reads as one menu
    and the screens that show less of it stand out. Every line is deduced from
    the skeleton, without the LLM.
    """
    navigation = NavigationModel(skeleton)

    menus: dict[tuple[str, tuple[str, ...]], list[str]] = {}
    for kind, field_name in (
        ("Header or main menu", "global_navigation"),
        ("Section tabs", "section_navigation"),
    ):
        for screen in skeleton.screens:
            target_ids = getattr(screen, field_name)
            targets = tuple(
                target_id
                for target_id in dict.fromkeys(target_ids)
                if target_id in navigation.screens
            )
            if targets:
                menus.setdefault((kind, targets), []).append(screen.id)
    persistent = [
        f"- {kind} [{', '.join(targets)}] on: {', '.join(screen_ids)}"
        for (kind, targets), screen_ids in menus.items()
    ]

    # Group the screens that require signing in by who signs in, and where.
    requested: dict[tuple[str, str], list[str]] = {}
    for screen in skeleton.screens:
        sign_in_screen_ids = navigation.sign_in_screens_for(screen.id)
        for actor_id in dict.fromkeys(screen.allowed_actor_ids):
            actor = navigation.actors.get(actor_id)
            if actor is not None and actor.sign_in_screen_id in sign_in_screen_ids:
                key = (actor_id, actor.sign_in_screen_id)
                requested.setdefault(key, []).append(screen.id)
    detours = [
        f"- Without a session as {_actor_label(navigation, actor_id)}, requesting "
        f"{', '.join(screen_ids)} goes through {sign_in_screen_id} and then on to "
        "the requested screen."
        for (actor_id, sign_in_screen_id), screen_ids in requested.items()
    ]
    detours += [
        f"- Signing in on {actor.sign_in_screen_id} as "
        f"{_actor_label(navigation, actor.id)} "
        + (
            f"leads to {actor.after_sign_in_screen_id}."
            if actor.after_sign_in_screen_id is not None
            else "returns to the screen it was opened from, or to the entry screen "
            "when opened from none."
        )
        for actor in navigation.actors.values()
        if actor.sign_in_screen_id in navigation.screens
    ]

    entry = navigation.entry_screen_id or "none"
    return "\n".join(
        [
            "## Entry",
            f"- Arriving at the application without asking for a particular "
            f"screen opens {entry}.",
            "",
            "## Persistent navigation",
            *(persistent or ["- None."]),
            "",
            "## Sign-in detours",
            *(detours or ["- None."]),
        ]
    )


def _actor_label(navigation: NavigationModel, actor_id: str) -> str:
    """Name an actor by its ID and name, as the derived navigation cites it."""
    return f"{actor_id} ({navigation.actors[actor_id].name})"


def _render_uikb_context(hits: Sequence[UIRetrievalHit]) -> str:
    """Render retrieved UI patterns as prompt context."""
    if not hits:
        return "No relevant UI patterns were retrieved."

    return "\n\n".join(_render_uikb_entry(hit) for hit in hits)


def _render_uikb_entry(hit: UIRetrievalHit) -> str:
    """Render one retrieved pattern with the structure that guides generation."""
    entry = hit.entry
    is_anti_pattern = entry.type == UIKBItemType.anti_pattern
    sections = [
        f"## {entry.name} ({entry.type.value}, relevance {hit.score:.2f})",
        f"AVOID THIS. {entry.description}" if is_anti_pattern else entry.description,
    ]

    # An anti-pattern describes a shape to stay away from, so its screens and flows
    # are never something to reproduce. Only its applicability is worth showing.
    if not is_anti_pattern:
        screens = entry.effects.suggested_screens or entry.profile.suggested_screens
        if screens:
            sections.append(
                "Suggested screens:\n"
                + "\n".join(
                    f"- {screen.name_hint or 'Unnamed'} (purpose: {screen.purpose.value})"
                    + (f" — {screen.notes}" if screen.notes else "")
                    for screen in screens
                )
            )

        flows = entry.effects.typical_flows or entry.profile.typical_flows
        if flows:
            sections.append(
                "Typical flows:\n" + "\n".join(f"- {flow}" for flow in flows)
            )

    if entry.applicability.preconditions:
        sections.append(
            "Applies when:\n"
            + "\n".join(f"- {item}" for item in entry.applicability.preconditions)
        )
    if entry.applicability.when_not_to_use:
        label = "Recognise it by:" if is_anti_pattern else "Do not use when:"
        sections.append(
            f"{label}\n"
            + "\n".join(f"- {item}" for item in entry.applicability.when_not_to_use)
        )

    return "\n\n".join(sections)
