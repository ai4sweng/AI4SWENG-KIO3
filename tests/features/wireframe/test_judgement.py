import asyncio

import pytest

from src.features.wireframe.domain_models.judgement import (
    CapabilityEvidence,
    FeedbackEvidence,
    JudgementFinding,
    RequirementAssessment,
    UserStoryAssessment,
    WireframeJudgement,
)
from src.features.wireframe.domain_models.requirements import FormalRequirement
from src.features.wireframe.domain_models.user_stories import FormalUserStory
from src.features.wireframe.domain_models.wireframe import (
    NavigationFlowBase,
    TraceInputRef,
    UIScreenBase,
    WireframeTraceLink,
)
from src.features.wireframe.services.judgement import (
    MAX_JUDGEMENT_CORRECTION_ATTEMPTS,
    collect_judgement_errors,
    judge_skeleton,
    validate_judgement_integrity,
)
from src.features.wireframe.services.prompting import (
    build_judgement_correction_prompt,
    build_judgement_prompt,
)
from src.features.wireframe.structured_output import WireframeSkeletonSpec
from tests.features.wireframe.factories import Shop, make_shop_skeleton


def make_context():
    home = UIScreenBase(
        id="SCR-001",
        name="Home",
        description="Login screen.",
        route="/",
        purpose="home",
        section_id="SEC-1",
        is_public=True,
        capabilities=[
            {
                "type": "submit",
                "description": "Submit login credentials.",
            }
        ],
        feedback=[
            {
                "type": "error",
                "presentation": "inline",
                "description": "Show invalid credentials feedback.",
            }
        ],
    )
    dashboard = UIScreenBase(
        id="SCR-002",
        name="Dashboard",
        description="Account overview.",
        route="/dashboard",
        purpose="dashboard",
        section_id="SEC-1",
        is_public=True,
    )
    flow = NavigationFlowBase(
        id="FLOW-001",
        from_screen=home.id,
        to_screen=dashboard.id,
        trigger="submission",
        trigger_label="Submit login",
    )
    trace = WireframeTraceLink(
        id="WTRACE-001",
        to_screen=home.id,
        from_input=[
            TraceInputRef(id="REQ-001", input_type="requirement", relation="satisfies")
        ],
    )
    skeleton = WireframeSkeletonSpec(
        app_name="Test application",
        screens=[home, dashboard],
        flows=[flow],
        trace_links=[trace],
    )
    requirements = [
        FormalRequirement(
            ref="REQ-001",
            title="Log in",
            description="Users can log in.",
        )
    ]
    user_stories = [FormalUserStory(id="US-001", text="Users access their account.")]
    judgement = WireframeJudgement(
        user_story_assessments=[
            UserStoryAssessment(
                user_story_id="US-001",
                status="covered",
                supporting_screen_ids=[home.id, dashboard.id],
                supporting_flow_ids=[flow.id],
                supporting_capabilities=[
                    CapabilityEvidence(
                        screen_id=home.id,
                        type="submit",
                    )
                ],
                rationale="The login flow reaches the dashboard.",
            )
        ],
        requirement_assessments=[
            RequirementAssessment(
                requirement_id="REQ-001",
                status="covered",
                supporting_screen_ids=[home.id],
                supporting_flow_ids=[flow.id],
                supporting_capabilities=[
                    CapabilityEvidence(
                        screen_id=home.id,
                        type="submit",
                    )
                ],
                rationale="The login form and flow support access.",
            )
        ],
    )
    return skeleton, requirements, user_stories, judgement


class FakeLLM:
    def __init__(self, judgement: WireframeJudgement) -> None:
        self.judgement = judgement
        self.calls = 0

    async def generate_structured(self, prompt, response_format):
        self.calls += 1
        assert response_format is WireframeJudgement
        assert "Test application" in prompt
        return self.judgement


class QueuedFakeLLM:
    def __init__(self, judgements: list[WireframeJudgement]) -> None:
        self.judgements = judgements
        self.prompts: list[str] = []

    async def generate_structured(self, prompt, response_format):
        assert response_format is WireframeJudgement
        self.prompts.append(prompt)
        return self.judgements.pop(0)


def test_judge_returns_one_structured_assessment_with_prompt_context():
    skeleton, requirements, user_stories, expected = make_context()
    llm = FakeLLM(expected)

    judgement = asyncio.run(judge_skeleton(llm, skeleton, requirements, user_stories))
    prompt = build_judgement_prompt(skeleton, requirements, user_stories)

    assert judgement == expected
    assert llm.calls == 1
    assert "REQ-001" in prompt
    assert "US-001" in prompt
    assert "WireframeJudgement" in prompt
    assert "do not modify" in prompt.lower()
    assert 'Screen IDs: `["SCR-001", "SCR-002"]`' in prompt
    assert 'Flow IDs: `["FLOW-001"]`' in prompt
    assert 'Trace-link IDs: `["WTRACE-001"]`' in prompt
    assert "copy them from the valid-ID lists above" in prompt
    assert "When a finding concerns missing" in prompt
    assert "primary user-facing goal" in prompt
    assert "minor sub-actions, controls, or backend behavior" in prompt
    assert "supporting_capabilities" in prompt
    assert "supporting_feedback" in prompt


def test_judge_corrects_an_invalid_reference_once():
    skeleton, requirements, user_stories, valid_judgement = make_context()
    invalid_judgement = valid_judgement.model_copy(
        update={
            "findings": [
                JudgementFinding(
                    code="JFIND-001",
                    severity="warning",
                    message="The login flow needs review.",
                    trace_link_ids=["WTRACE-999"],
                    from_requirement_ids=["REQ-001"],
                )
            ]
        }
    )
    llm = QueuedFakeLLM([invalid_judgement, valid_judgement])

    judgement = asyncio.run(judge_skeleton(llm, skeleton, requirements, user_stories))

    assert judgement == valid_judgement
    assert len(llm.prompts) == 2
    assert "Previous Judgement" in llm.prompts[1]
    assert "WTRACE-999" in llm.prompts[1]
    assert "unknown trace link IDs" in llm.prompts[1]


def test_judge_rejects_a_judgement_that_remains_invalid_after_correction():
    skeleton, requirements, user_stories, valid_judgement = make_context()
    invalid_judgement = valid_judgement.model_copy(
        update={
            "findings": [
                JudgementFinding(
                    code="JFIND-001",
                    severity="warning",
                    message="The login flow needs review.",
                    trace_link_ids=["WTRACE-999"],
                    from_requirement_ids=["REQ-001"],
                )
            ]
        }
    )
    # One initial judgement plus one per correction attempt, all still invalid.
    attempts = MAX_JUDGEMENT_CORRECTION_ATTEMPTS + 1
    llm = QueuedFakeLLM([invalid_judgement] * attempts)

    with pytest.raises(ValueError, match="unknown trace link IDs"):
        asyncio.run(judge_skeleton(llm, skeleton, requirements, user_stories))

    assert len(llm.prompts) == attempts


def test_judgement_rejects_unknown_references_and_missing_assessments():
    skeleton, requirements, user_stories, judgement = make_context()
    invalid = judgement.model_copy(
        update={
            "user_story_assessments": [
                UserStoryAssessment(
                    user_story_id="US-001",
                    status="covered",
                    supporting_screen_ids=["SCR-999"],
                    rationale="Uses an invalid screen reference.",
                )
            ]
        }
    )

    with pytest.raises(ValueError, match="unknown screen IDs"):
        validate_judgement_integrity(invalid, skeleton, requirements, user_stories)


def not_applicable_story(**evidence) -> UserStoryAssessment:
    return UserStoryAssessment(
        user_story_id="US-001",
        status="not_applicable",
        rationale="Search latency is a quality attribute with no interface behaviour.",
        **evidence,
    )


def test_a_user_story_about_a_quality_attribute_may_be_not_applicable():
    # KIO3 derives user stories from performance targets as well, such as search
    # completing in under two seconds, which no screen can represent.
    skeleton, requirements, user_stories, judgement = make_context()
    judgement = judgement.model_copy(
        update={"user_story_assessments": [not_applicable_story()]}
    )

    assert (
        collect_judgement_errors(judgement, skeleton, requirements, user_stories) == []
    )


def test_a_not_applicable_user_story_carries_no_evidence():
    skeleton, requirements, user_stories, judgement = make_context()
    judgement = judgement.model_copy(
        update={
            "user_story_assessments": [
                not_applicable_story(supporting_screen_ids=["SCR-001"])
            ]
        }
    )

    errors = collect_judgement_errors(judgement, skeleton, requirements, user_stories)

    assert any("not applicable but has architecture evidence" in e for e in errors)


def test_an_unpaired_recommendation_is_corrected_rather_than_rejected_on_parse():
    # As a parse-time rule, one bad finding discarded the whole judgement before the
    # correction round could run; as a validation error it is simply reported.
    finding = JudgementFinding(
        code="JFIND-001",
        severity="warning",
        message="The login flow needs review.",
        from_requirement_ids=["REQ-001"],
        recommendation="Add a password reset link.",
    )
    skeleton, requirements, user_stories, judgement = make_context()
    judgement = judgement.model_copy(update={"findings": [finding]})

    errors = collect_judgement_errors(judgement, skeleton, requirements, user_stories)

    assert any("recommendation and its strength together" in e for e in errors)


def test_judgement_allows_missing_non_must_requirement_with_wireframe_impact():
    skeleton, _requirements, user_stories, judgement = make_context()
    should_requirement = FormalRequirement(
        ref="REQ-002",
        title="Project settings",
        description="Managers configure project settings.",
    )
    missing_assessment = RequirementAssessment(
        requirement_id="REQ-002",
        status="missing",
        gaps=["No screen supports project settings."],
        rationale="The settings capability is not represented.",
    )
    judgement = judgement.model_copy(
        update={
            "requirement_assessments": [
                judgement.requirement_assessments[0],
                missing_assessment,
            ]
        }
    )

    validate_judgement_integrity(
        judgement,
        skeleton,
        [
            FormalRequirement(
                ref="REQ-001",
                title="Log in",
                description="Users can log in.",
            ),
            should_requirement,
        ],
        user_stories,
    )


def test_judgement_rejects_finding_without_authoritative_input_reference():
    skeleton, requirements, user_stories, judgement = make_context()
    ungrounded_finding = JudgementFinding(
        code="JFIND-001",
        severity="warning",
        message="Add an unsupported feature.",
    )
    judgement = judgement.model_copy(update={"findings": [ungrounded_finding]})

    with pytest.raises(ValueError, match="must cite a requirement or user story"):
        validate_judgement_integrity(judgement, skeleton, requirements, user_stories)


def test_judgement_accepts_declared_capability_and_feedback_evidence():
    skeleton, requirements, user_stories, judgement = make_context()
    assessment = judgement.requirement_assessments[0].model_copy(
        update={
            "supporting_feedback": [
                FeedbackEvidence(
                    screen_id="SCR-001",
                    type="error",
                    presentation="inline",
                )
            ]
        }
    )
    judgement = judgement.model_copy(update={"requirement_assessments": [assessment]})

    validate_judgement_integrity(judgement, skeleton, requirements, user_stories)


def test_judgement_rejects_undeclared_capability_evidence():
    skeleton, requirements, user_stories, judgement = make_context()
    assessment = judgement.requirement_assessments[0].model_copy(
        update={
            "supporting_capabilities": [
                CapabilityEvidence(
                    screen_id="SCR-001",
                    type="manage",
                )
            ]
        }
    )
    judgement = judgement.model_copy(update={"requirement_assessments": [assessment]})

    with pytest.raises(ValueError, match="undeclared capability"):
        validate_judgement_integrity(judgement, skeleton, requirements, user_stories)


def test_judgement_assessments_require_a_non_empty_rationale():
    with pytest.raises(ValueError, match="at least 1 character"):
        RequirementAssessment(
            requirement_id="REQ-001",
            status="covered",
            rationale="",
        )


def test_judgement_rejects_invalid_or_duplicate_finding_codes():
    skeleton, requirements, user_stories, judgement = make_context()

    with pytest.raises(ValueError, match="String should match pattern"):
        JudgementFinding(
            code="F1",
            severity="warning",
            message="Invalid finding code.",
            from_requirement_ids=["REQ-001"],
        )

    finding = JudgementFinding(
        code="JFIND-001",
        severity="warning",
        message="First finding.",
        from_requirement_ids=["REQ-001"],
    )
    duplicate = finding.model_copy(update={"message": "Duplicate finding."})
    judgement = judgement.model_copy(update={"findings": [finding, duplicate]})

    with pytest.raises(ValueError, match="Duplicate finding IDs"):
        validate_judgement_integrity(judgement, skeleton, requirements, user_stories)


def test_judgement_rejects_inconsistent_assessment_status_and_gaps():
    skeleton, requirements, user_stories, judgement = make_context()
    covered_with_gap = judgement.requirement_assessments[0].model_copy(
        update={"gaps": ["Unexpected gap."]}
    )
    judgement = judgement.model_copy(
        update={"requirement_assessments": [covered_with_gap]}
    )

    with pytest.raises(ValueError, match="covered but has gaps"):
        validate_judgement_integrity(judgement, skeleton, requirements, user_stories)


def test_judgement_rejects_unrelated_flow_evidence():
    skeleton, requirements, user_stories, judgement = make_context()
    unrelated_flow = NavigationFlowBase(
        id="FLOW-002",
        from_screen="SCR-002",
        to_screen="SCR-002",
        trigger="action",
        trigger_label="Refresh dashboard",
    )
    skeleton = skeleton.model_copy(
        update={"flows": [skeleton.flows[0], unrelated_flow]}
    )
    assessment = judgement.requirement_assessments[0].model_copy(
        update={"supporting_flow_ids": ["FLOW-002"]}
    )
    judgement = judgement.model_copy(update={"requirement_assessments": [assessment]})

    with pytest.raises(ValueError, match="cites unrelated flow"):
        validate_judgement_integrity(judgement, skeleton, requirements, user_stories)


def test_judgement_rejects_trace_link_unrelated_to_finding_sources():
    skeleton, requirements, user_stories, judgement = make_context()
    unrelated_finding = JudgementFinding(
        code="JFIND-001",
        severity="warning",
        message="Requirement needs review.",
        trace_link_ids=["WTRACE-001"],
        from_user_story_ids=["US-001"],
    )
    judgement = judgement.model_copy(update={"findings": [unrelated_finding]})

    with pytest.raises(ValueError, match="does not support the finding sources"):
        validate_judgement_integrity(judgement, skeleton, requirements, user_stories)


def test_a_critical_finding_no_longer_depends_on_requirement_priority():
    # Requirements carry no priority any more, so the rule that reserved critical
    # severity for MUST requirements has nothing to act on and was removed.
    skeleton, _requirements, user_stories, judgement = make_context()
    settings_requirement = FormalRequirement(
        ref="REQ-002",
        title="Project settings",
        description="Managers configure project settings.",
    )
    finding = JudgementFinding(
        code="JFIND-001",
        severity="critical",
        message="Project settings are missing.",
        from_requirement_ids=["REQ-002"],
    )
    missing_assessment = RequirementAssessment(
        requirement_id="REQ-002",
        status="missing",
        gaps=["No project settings capability."],
        rationale="Project settings are absent.",
    )
    judgement = judgement.model_copy(
        update={
            "requirement_assessments": [
                judgement.requirement_assessments[0],
                missing_assessment,
            ],
            "findings": [finding],
        }
    )

    validate_judgement_integrity(
        judgement,
        skeleton,
        [
            FormalRequirement(
                ref="REQ-001",
                title="Log in",
                description="Users can log in.",
            ),
            settings_requirement,
        ],
        user_stories,
    )


def judgement_citing_undeclared_capability_on_two_screens(valid_judgement):
    """A judgement repeating one mistake on two screens, as seen in real runs."""
    user_story = valid_judgement.user_story_assessments[0].model_copy(
        update={
            "supporting_capabilities": [
                CapabilityEvidence(screen_id="SCR-002", type="manage")
            ]
        }
    )
    requirement = valid_judgement.requirement_assessments[0].model_copy(
        update={
            "supporting_capabilities": [
                CapabilityEvidence(screen_id="SCR-001", type="manage")
            ]
        }
    )
    return valid_judgement.model_copy(
        update={
            "user_story_assessments": [user_story],
            "requirement_assessments": [requirement],
        }
    )


def test_validation_reports_an_undeclared_capability_on_every_screen():
    # Stopping at the first error made a correction round fix one screen while the
    # identical mistake on the next surfaced only in the following round.
    skeleton, requirements, user_stories, valid_judgement = make_context()
    invalid = judgement_citing_undeclared_capability_on_two_screens(valid_judgement)

    errors = collect_judgement_errors(invalid, skeleton, requirements, user_stories)

    assert len(errors) == 2
    assert any("SCR-001" in error and "manage" in error for error in errors)
    assert any("SCR-002" in error and "manage" in error for error in errors)


def test_validate_raises_once_with_every_error_joined():
    skeleton, requirements, user_stories, valid_judgement = make_context()
    invalid = judgement_citing_undeclared_capability_on_two_screens(valid_judgement)

    with pytest.raises(ValueError) as raised:
        validate_judgement_integrity(invalid, skeleton, requirements, user_stories)

    assert "SCR-001" in str(raised.value)
    assert "SCR-002" in str(raised.value)


def test_an_unknown_flow_is_reported_without_indexing_it():
    # Collecting errors means the known-ID check no longer halts the checks that
    # used to rely on it having raised.
    skeleton, requirements, user_stories, valid_judgement = make_context()
    assessment = valid_judgement.requirement_assessments[0].model_copy(
        update={"supporting_flow_ids": ["FLOW-999"]}
    )
    invalid = valid_judgement.model_copy(
        update={"requirement_assessments": [assessment]}
    )

    errors = collect_judgement_errors(invalid, skeleton, requirements, user_stories)

    assert any("unknown flow IDs" in error for error in errors)


def test_a_finding_citing_an_unknown_requirement_does_not_index_it():
    skeleton, requirements, user_stories, valid_judgement = make_context()
    invalid = valid_judgement.model_copy(
        update={
            "findings": [
                JudgementFinding(
                    code="JFIND-001",
                    severity="critical",
                    message="Coverage gap.",
                    from_requirement_ids=["REQ-999"],
                )
            ]
        }
    )

    errors = collect_judgement_errors(invalid, skeleton, requirements, user_stories)

    assert any("unknown requirement IDs" in error for error in errors)


def test_judge_sends_every_error_in_one_correction():
    skeleton, requirements, user_stories, valid_judgement = make_context()
    invalid = judgement_citing_undeclared_capability_on_two_screens(valid_judgement)
    llm = QueuedFakeLLM([invalid, valid_judgement])

    judgement = asyncio.run(judge_skeleton(llm, skeleton, requirements, user_stories))

    assert judgement == valid_judgement
    # Both defects reach the single correction, so one round is enough.
    assert len(llm.prompts) == 2
    assert "SCR-001" in llm.prompts[1]
    assert "SCR-002" in llm.prompts[1]


def test_judgement_prompts_list_the_evidence_each_screen_declares():
    skeleton, requirements, user_stories, judgement = make_context()

    prompt = build_judgement_prompt(skeleton, requirements, user_stories)
    correction = build_judgement_correction_prompt(
        judgement, ["An error."], skeleton, requirements, user_stories
    )

    for rendered in (prompt, correction):
        assert "SCR-001: capabilities [submit]; feedback [error/inline]" in rendered
        assert "SCR-002: capabilities [none]; feedback [none]" in rendered


# -------------------------
# Information architecture
# -------------------------


def test_the_judge_receives_the_derived_navigation_and_the_journeys():
    prompt = build_judgement_prompt(make_shop_skeleton(), [], [])

    assert "# Derived Navigation" in prompt
    assert (
        f"Header or main menu [{Shop.CATALOG}, {Shop.CART}, {Shop.ACCOUNT}]" in prompt
    )
    assert f"goes through {Shop.SIGN_IN} and then on to the requested screen" in prompt
    assert 'Journey IDs: `["JRN-1", "JRN-2"]`' in prompt


def test_a_finding_may_cite_the_journeys_of_the_skeleton():
    skeleton = make_shop_skeleton()
    user_stories = [FormalUserStory(id=Shop.BUY_STORY, text="I want to buy.")]

    def judgement_citing(journey_ids: list[str]) -> WireframeJudgement:
        return WireframeJudgement(
            user_story_assessments=[
                UserStoryAssessment(
                    user_story_id=Shop.BUY_STORY,
                    status="not_applicable",
                    rationale="Only the finding matters here.",
                )
            ],
            findings=[
                JudgementFinding(
                    code="JFIND-001",
                    severity="warning",
                    message="The journey repeats another one.",
                    journey_ids=journey_ids,
                    from_user_story_ids=[Shop.BUY_STORY],
                )
            ],
        )

    known = collect_judgement_errors(
        judgement_citing(["JRN-1"]), skeleton, [], user_stories
    )
    unknown = collect_judgement_errors(
        judgement_citing(["JRN-9"]), skeleton, [], user_stories
    )

    assert known == []
    assert unknown == ["Judgement references unknown journey IDs: ['JRN-9']."]
