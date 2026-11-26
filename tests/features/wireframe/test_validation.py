import asyncio

from src.features.wireframe.handlers import generate_wireframes
from src.features.wireframe.handlers.generate_wireframes import (
    GenerateWireframesHandler,
)
from src.features.wireframe.schemas import RequirementIn, UserStoryIn
from src.features.wireframe.domain_models.judgement import (
    RequirementAssessment,
    UserStoryAssessment,
    WireframeJudgement,
)
from src.features.wireframe.domain_models.requirements import FormalRequirement
from src.features.wireframe.domain_models.user_stories import FormalUserStory
from src.features.wireframe.domain_models.wireframe import (
    Actor,
    InformationArchitecture,
    NavigationFlowBase,
    Section,
    TraceInputRef,
    UIScreenBase,
    WireframeTraceLink,
)
from src.features.wireframe.services import integrity_refinement
from src.features.wireframe.services.prompting import (
    build_skeleton_prompt,
    build_structural_refinement_prompt,
)
from src.features.wireframe.services.integrity_validation import (
    validate_skeleton_integrity,
)
from src.features.wireframe.structured_output import WireframeSkeletonSpec
from tests.features.wireframe.factories import InMemoryWireframeRepository


def make_screen(identifier: str, route: str) -> UIScreenBase:
    return UIScreenBase(
        id=identifier,
        name=identifier,
        description="A test screen.",
        route=route,
        purpose="home",
        section_id="SEC-1",
        is_public=True,
    )


def make_flow(
    identifier: str,
    from_screen: str,
    to_screen: str,
    trigger: str = "navigation",
    trigger_label: str = "Continue",
    condition: str = "",
) -> NavigationFlowBase:
    return NavigationFlowBase(
        id=identifier,
        from_screen=from_screen,
        to_screen=to_screen,
        trigger=trigger,
        trigger_label=trigger_label,
        condition=condition,
    )


def make_trace(
    identifier: str,
    screen_id: str,
    input_id: str = "REQ-001",
    input_type: str = "requirement",
) -> WireframeTraceLink:
    return WireframeTraceLink(
        id=identifier,
        to_screen=screen_id,
        from_input=[
            TraceInputRef(
                id=input_id,
                input_type=input_type,
                relation="satisfies",
            )
        ],
    )


def make_architecture() -> InformationArchitecture:
    """One actor without an account entering through SCR-001, in one section."""
    return InformationArchitecture(
        entry_screen_id="SCR-001",
        actors=[
            Actor(
                id="ACT-1",
                name="Visitor",
                description="Uses the application without an account.",
            )
        ],
        sections=[Section(id="SEC-1", name="Main", description="Every screen.")],
    )


def make_inputs() -> tuple[list[FormalRequirement], list[FormalUserStory]]:
    return (
        [
            FormalRequirement(
                ref="REQ-001",
                title="Requirement",
                description="A test requirement.",
            )
        ],
        [FormalUserStory(id="US-001", text="A test user story.")],
    )


def validate(
    screens: list[UIScreenBase],
    flows: list[NavigationFlowBase] | None = None,
    trace_links: list[WireframeTraceLink] | None = None,
    feedback_request_ids: tuple[str, ...] = (),
    architecture: InformationArchitecture | None = None,
):
    requirements, user_stories = make_inputs()
    skeleton = WireframeSkeletonSpec(
        app_name="Test application",
        information_architecture=architecture or make_architecture(),
        screens=screens,
        flows=flows or [],
        trace_links=trace_links or [],
    )
    return validate_skeleton_integrity(
        skeleton,
        requirements,
        user_stories,
        feedback_request_ids=feedback_request_ids,
    )


def issue_codes(issues):
    # The handler returns the saved run, whose issues are plain dictionaries.
    return {
        issue["code"] if isinstance(issue, dict) else issue.code for issue in issues
    }


def stub_initial_generation(monkeypatch, skeleton: WireframeSkeletonSpec):
    async def generate_test_skeleton(*_args):
        return skeleton

    monkeypatch.setattr(
        generate_wireframes, "generate_skeleton", generate_test_skeleton
    )
    monkeypatch.setattr(generate_wireframes, "load_knowledge_base", lambda *_: [])
    monkeypatch.setattr(generate_wireframes, "retrieve", lambda *_: [])


def handler_inputs():
    return {
        "requirements": [
            RequirementIn(
                ref="REQ-001",
                title="Requirement",
                description="A test requirement.",
            )
        ],
        "user_stories": [UserStoryIn(id=1, text="A test user story.")],
    }


def result_parts(result):
    return (
        WireframeSkeletonSpec.model_validate(result.skeleton),
        result.validation_issues,
    )


def make_judgement() -> WireframeJudgement:
    return WireframeJudgement(
        user_story_assessments=[
            UserStoryAssessment(
                user_story_id="US-001",
                status="covered",
                supporting_screen_ids=["SCR-001"],
                rationale="The screen supports the user story.",
            )
        ],
        requirement_assessments=[
            RequirementAssessment(
                requirement_id="REQ-001",
                status="covered",
                supporting_screen_ids=["SCR-001"],
                rationale="The screen supports the requirement.",
            )
        ],
    )


def test_valid_skeleton_has_no_issues():
    home = make_screen("SCR-001", "/")
    detail = make_screen("SCR-002", "/details")

    issues = validate(
        [home, detail],
        [make_flow("FLOW-001", home.id, detail.id)],
        [
            make_trace("WTRACE-001", home.id),
            make_trace("WTRACE-002", detail.id),
        ],
    )

    assert issues == []


def test_screen_capabilities_and_feedback_are_preserved_in_the_skeleton():
    task_screen = UIScreenBase(
        id="SCR-001",
        name="Tasks",
        description="Project task management.",
        route="/tasks",
        purpose="workspace",
        section_id="SEC-1",
        is_public=True,
        capabilities=[
            {
                "type": "search",
                "description": "Find tasks by text.",
            },
            {
                "type": "filter",
                "description": "Filter by assignee and due date, and clear filters.",
            },
            {
                "type": "refresh",
                "description": "Refresh the displayed task data.",
            },
        ],
        feedback=[
            {
                "type": "error",
                "presentation": "inline",
                "description": "Show an inline error when task data cannot be loaded.",
            }
        ],
    )
    skeleton = WireframeSkeletonSpec(app_name="Test application", screens=[task_screen])

    screen = skeleton.model_dump(mode="json")["screens"][0]

    assert [capability["type"] for capability in screen["capabilities"]] == [
        "search",
        "filter",
        "refresh",
    ]
    assert screen["feedback"][0]["presentation"] == "inline"


def test_duplicate_screen_capabilities_and_feedback_are_reported():
    home = make_screen("SCR-001", "/")
    home = UIScreenBase.model_validate(
        {
            **home.model_dump(mode="json"),
            "capabilities": [
                {"type": "search", "description": "Search tasks."},
                {"type": "search", "description": "Search archived tasks."},
            ],
            "feedback": [
                {
                    "type": "error",
                    "presentation": "inline",
                    "description": "Show errors.",
                },
                {
                    "type": "error",
                    "presentation": "modal",
                    "description": "Show critical errors.",
                },
            ],
        }
    )

    issues = validate([home])

    assert issue_codes(issues) >= {"duplicate_screen_behavior"}


def test_detects_duplicate_ids_routes_and_flows():
    home = make_screen("SCR-001", "/")
    duplicate_home = make_screen("SCR-001", "/")
    detail = make_screen("SCR-002", "/details")

    issues = validate(
        [home, duplicate_home, detail],
        [
            make_flow("FLOW-001", home.id, detail.id),
            make_flow("FLOW-002", home.id, detail.id),
        ],
        [
            make_trace("WTRACE-001", home.id),
            make_trace("WTRACE-001", detail.id),
        ],
    )

    assert {"duplicate_id", "duplicate_route", "duplicate_flow"} <= issue_codes(issues)


def test_detects_dangling_and_unknown_references():
    home = make_screen("SCR-001", "/")

    issues = validate(
        [home],
        [make_flow("FLOW-001", home.id, "SCR-404")],
        [
            make_trace("WTRACE-001", "SCR-404"),
            make_trace("WTRACE-002", home.id, "REQ-404"),
        ],
    )

    assert issue_codes(issues) >= {"dangling_reference", "unknown_trace_input"}


def test_detects_mismatched_and_duplicate_trace_inputs():
    home = make_screen("SCR-001", "/")
    trace = make_trace("WTRACE-001", home.id, "US-001", "requirement")
    duplicate = TraceInputRef(
        id="US-001",
        input_type="requirement",
        relation="satisfies",
    )
    trace = trace.model_copy(update={"from_input": [trace.from_input[0], duplicate]})

    issues = validate([home], trace_links=[trace])

    assert issue_codes(issues) >= {
        "trace_input_type_mismatch",
        "duplicate_trace_input",
    }


def test_a_screen_traced_only_to_a_feedback_request_is_traced():
    home = make_screen("SCR-001", "/")
    review = make_screen("SCR-002", "/review")

    issues = validate(
        [home, review],
        [make_flow("FLOW-001", home.id, review.id)],
        [
            make_trace("WTRACE-001", home.id),
            make_trace("WTRACE-002", review.id, "FB-1", "feedback"),
        ],
        feedback_request_ids=("FB-1",),
    )

    assert issues == []


def test_a_feedback_request_the_run_does_not_have_is_unknown():
    home = make_screen("SCR-001", "/")

    issues = validate(
        [home],
        trace_links=[make_trace("WTRACE-001", home.id, "FB-2", "feedback")],
        feedback_request_ids=("FB-1",),
    )

    [unknown] = [issue for issue in issues if issue.code == "unknown_trace_input"]
    assert "feedback request 'FB-2'" in unknown.message


def test_a_generated_run_has_no_feedback_requests_to_cite():
    home = make_screen("SCR-001", "/")

    issues = validate(
        [home],
        trace_links=[make_trace("WTRACE-001", home.id, "FB-1", "feedback")],
    )

    assert "unknown_trace_input" in issue_codes(issues)


def test_a_feedback_request_cited_as_a_requirement_is_mislabeled():
    home = make_screen("SCR-001", "/")

    issues = validate(
        [home],
        trace_links=[make_trace("WTRACE-001", home.id, "FB-1", "requirement")],
        feedback_request_ids=("FB-1",),
    )

    assert "trace_input_type_mismatch" in issue_codes(issues)
    assert "unknown_trace_input" not in issue_codes(issues)


def test_self_loop_alone_does_not_make_a_screen_reachable():
    # A self-loop refines the current screen, so it never provides navigation.
    home = make_screen("SCR-001", "/")
    detail = make_screen("SCR-002", "/detail")

    issues = validate(
        [home, detail],
        [
            make_flow(
                "FLOW-001",
                detail.id,
                detail.id,
                trigger="action",
                trigger_label="Refresh",
            )
        ],
        [make_trace("WTRACE-001", home.id), make_trace("WTRACE-002", detail.id)],
    )

    assert issue_codes(issues) == {"unreachable_screen"}


def test_self_loop_is_valid_alongside_a_flow_to_another_screen():
    home = make_screen("SCR-001", "/")
    detail = make_screen("SCR-002", "/detail")

    issues = validate(
        [home, detail],
        [
            make_flow(
                "FLOW-001", home.id, home.id, trigger="action", trigger_label="Refresh"
            ),
            make_flow(
                "FLOW-002",
                home.id,
                detail.id,
                trigger="selection",
                trigger_label="Open",
            ),
        ],
        [make_trace("WTRACE-001", home.id), make_trace("WTRACE-002", detail.id)],
    )

    assert issues == []


def test_coverage_gaps_are_errors():
    home = make_screen("SCR-001", "/")
    detail = make_screen("SCR-002", "/detail")

    issues = validate([home, detail])

    assert issue_codes(issues) == {"unreachable_screen", "untraced_screen"}
    assert all(issue.severity == "error" for issue in issues)


def test_interactive_flows_require_labels_but_system_flows_do_not():
    home = make_screen("SCR-001", "/")
    detail = make_screen("SCR-002", "/details")

    issues = validate(
        [home, detail],
        [
            make_flow("FLOW-001", home.id, detail.id, trigger_label=""),
            make_flow(
                "FLOW-002", detail.id, home.id, trigger="system", trigger_label=""
            ),
        ],
        [
            make_trace("WTRACE-001", home.id),
            make_trace("WTRACE-002", detail.id),
        ],
    )

    assert issue_codes(issues) == {"missing_trigger_label"}


def test_handler_returns_skeleton_and_validation_issues(monkeypatch):
    home = make_screen("SCR-001", "/")
    detail = make_screen("SCR-002", "/details")
    skeleton = WireframeSkeletonSpec(
        app_name="Test application",
        information_architecture=make_architecture(),
        screens=[home, detail],
        flows=[make_flow("FLOW-001", home.id, detail.id)],
        trace_links=[
            make_trace("WTRACE-001", home.id),
            make_trace("WTRACE-002", detail.id),
        ],
    )

    stub_initial_generation(monkeypatch, skeleton)
    monkeypatch.setattr(
        integrity_refinement,
        "refine_skeleton",
        lambda *_: (_ for _ in ()).throw(AssertionError("Refinement was called")),
    )

    result = asyncio.run(
        GenerateWireframesHandler(
            llm=object(), wireframe_repo=InMemoryWireframeRepository()
        ).handle(**handler_inputs())
    )
    accepted, issues = result_parts(result)

    assert accepted == skeleton
    assert issues == []


def test_handler_judges_a_skeleton_without_structural_errors(monkeypatch):
    home = make_screen("SCR-001", "/")
    detail = make_screen("SCR-002", "/details")
    skeleton = WireframeSkeletonSpec(
        app_name="Test application",
        information_architecture=make_architecture(),
        screens=[home, detail],
        flows=[make_flow("FLOW-001", home.id, detail.id)],
        trace_links=[
            make_trace("WTRACE-001", home.id),
            make_trace("WTRACE-002", detail.id),
        ],
    )
    expected_judgement = make_judgement()

    async def judge_test_skeleton(*_args):
        return expected_judgement

    stub_initial_generation(monkeypatch, skeleton)
    monkeypatch.setattr(generate_wireframes, "judge_skeleton", judge_test_skeleton)

    result = asyncio.run(
        GenerateWireframesHandler(
            llm=object(), wireframe_repo=InMemoryWireframeRepository()
        ).handle(**handler_inputs())
    )

    assert result.judgement == expected_judgement.model_dump(mode="json")


def test_handler_skips_judgement_when_structural_errors_remain(monkeypatch):
    home = make_screen("SCR-001", "/")
    skeleton = WireframeSkeletonSpec(
        app_name="Test application",
        information_architecture=make_architecture(),
        screens=[home],
        flows=[make_flow("FLOW-001", home.id, "SCR-404")],
        trace_links=[make_trace("WTRACE-001", home.id)],
    )

    async def refine_test_skeleton(*_args):
        return skeleton

    async def judge_test_skeleton(*_args):
        raise AssertionError("Judgement should not be called")

    stub_initial_generation(monkeypatch, skeleton)
    monkeypatch.setattr(integrity_refinement, "refine_skeleton", refine_test_skeleton)
    monkeypatch.setattr(generate_wireframes, "judge_skeleton", judge_test_skeleton)

    result = asyncio.run(
        GenerateWireframesHandler(
            llm=object(), wireframe_repo=InMemoryWireframeRepository()
        ).handle(**handler_inputs())
    )

    assert result.judgement is None
    assert "dangling_reference" in issue_codes(result.validation_issues)


def test_handler_accepts_two_improving_refinement_rounds(monkeypatch):
    home = make_screen("SCR-001", "/")
    detail = make_screen("SCR-002", "/details")
    initial = WireframeSkeletonSpec(
        app_name="Test application",
        information_architecture=make_architecture(),
        screens=[home, detail],
        flows=[make_flow("FLOW-001", home.id, detail.id, trigger_label="")],
        trace_links=[make_trace("WTRACE-001", home.id)],
    )
    first_round = initial.model_copy(
        update={"flows": [make_flow("FLOW-001", home.id, detail.id)]}
    )
    second_round = first_round.model_copy(
        update={
            "trace_links": [
                make_trace("WTRACE-001", home.id),
                make_trace("WTRACE-002", detail.id),
            ]
        }
    )
    candidates = [first_round, second_round]

    async def refine_test_skeleton(*_args):
        return candidates.pop(0)

    stub_initial_generation(monkeypatch, initial)
    monkeypatch.setattr(integrity_refinement, "refine_skeleton", refine_test_skeleton)

    result = asyncio.run(
        GenerateWireframesHandler(
            llm=object(), wireframe_repo=InMemoryWireframeRepository()
        ).handle(**handler_inputs())
    )
    accepted, issues = result_parts(result)

    assert candidates == []
    assert accepted == second_round
    assert issues == []


def test_handler_retains_candidate_when_refinement_does_not_improve(monkeypatch):
    home = make_screen("SCR-001", "/")
    detail = make_screen("SCR-002", "/details")
    # The detail screen has no trace link, which is an error and starts a repair.
    initial = WireframeSkeletonSpec(
        app_name="Test application",
        information_architecture=make_architecture(),
        screens=[home, detail],
        flows=[make_flow("FLOW-001", home.id, detail.id)],
        trace_links=[make_trace("WTRACE-001", home.id)],
    )

    async def refine_test_skeleton(*_args):
        return initial

    stub_initial_generation(monkeypatch, initial)
    monkeypatch.setattr(integrity_refinement, "refine_skeleton", refine_test_skeleton)

    result = asyncio.run(
        GenerateWireframesHandler(
            llm=object(), wireframe_repo=InMemoryWireframeRepository()
        ).handle(**handler_inputs())
    )
    accepted, issues = result_parts(result)

    assert accepted == initial
    assert issue_codes(issues) == {"untraced_screen", "refinement_max_attempts"}


def test_handler_retains_candidate_when_refinement_fails(monkeypatch):
    home = make_screen("SCR-001", "/")
    detail = make_screen("SCR-002", "/details")
    # The detail screen has no trace link, which is an error and starts a repair.
    initial = WireframeSkeletonSpec(
        app_name="Test application",
        information_architecture=make_architecture(),
        screens=[home, detail],
        flows=[make_flow("FLOW-001", home.id, detail.id)],
        trace_links=[make_trace("WTRACE-001", home.id)],
    )

    async def refine_test_skeleton(*_args):
        raise RuntimeError("provider unavailable")

    stub_initial_generation(monkeypatch, initial)
    monkeypatch.setattr(integrity_refinement, "refine_skeleton", refine_test_skeleton)

    result = asyncio.run(
        GenerateWireframesHandler(
            llm=object(), wireframe_repo=InMemoryWireframeRepository()
        ).handle(**handler_inputs())
    )
    accepted, issues = result_parts(result)

    assert accepted == initial
    assert issue_codes(issues) == {"untraced_screen", "refinement_failed"}


def test_handler_retries_after_a_non_improving_refinement(monkeypatch):
    home = make_screen("SCR-001", "/")
    detail = make_screen("SCR-002", "/details")
    # The detail screen has no trace link, which is an error and starts a repair.
    initial = WireframeSkeletonSpec(
        app_name="Test application",
        information_architecture=make_architecture(),
        screens=[home, detail],
        flows=[make_flow("FLOW-001", home.id, detail.id)],
        trace_links=[make_trace("WTRACE-001", home.id)],
    )
    improved = initial.model_copy(
        update={
            "trace_links": [
                make_trace("WTRACE-001", home.id),
                make_trace("WTRACE-002", detail.id),
            ]
        }
    )
    candidates = [initial, improved]

    async def refine_test_skeleton(*_args):
        return candidates.pop(0)

    stub_initial_generation(monkeypatch, initial)
    monkeypatch.setattr(integrity_refinement, "refine_skeleton", refine_test_skeleton)

    result = asyncio.run(
        GenerateWireframesHandler(
            llm=object(), wireframe_repo=InMemoryWireframeRepository()
        ).handle(**handler_inputs())
    )
    accepted, issues = result_parts(result)

    assert candidates == []
    assert accepted == improved
    assert issues == []


def test_handler_does_not_repair_warnings_alone(monkeypatch):
    home = make_screen("SCR-001", "/")
    detail = make_screen("SCR-002", "/details")
    # An unlabelled interactive flow is only a warning.
    initial = WireframeSkeletonSpec(
        app_name="Test application",
        information_architecture=make_architecture(),
        screens=[home, detail],
        flows=[make_flow("FLOW-001", home.id, detail.id, trigger_label="")],
        trace_links=[
            make_trace("WTRACE-001", home.id),
            make_trace("WTRACE-002", detail.id),
        ],
    )

    stub_initial_generation(monkeypatch, initial)
    monkeypatch.setattr(
        integrity_refinement,
        "refine_skeleton",
        lambda *_: (_ for _ in ()).throw(AssertionError("Refinement was called")),
    )

    result = asyncio.run(
        GenerateWireframesHandler(
            llm=object(), wireframe_repo=InMemoryWireframeRepository()
        ).handle(**handler_inputs())
    )
    accepted, issues = result_parts(result)

    assert accepted == initial
    assert issue_codes(issues) == {"missing_trigger_label"}


def test_refinement_prompt_contains_context_and_generation_prompt_uses_trace_inputs():
    home = make_screen("SCR-001", "/")
    skeleton = WireframeSkeletonSpec(app_name="Test application", screens=[home])
    requirements, user_stories = make_inputs()
    issues = validate_skeleton_integrity(skeleton, requirements, user_stories)

    refinement_prompt = build_structural_refinement_prompt(
        skeleton,
        issues,
        requirements,
        user_stories,
    )
    generation_prompt = build_skeleton_prompt(requirements, user_stories, [])

    assert '"app_name": "Test application"' in refinement_prompt
    assert "unreachable_screen" in refinement_prompt
    assert "REQ-001" in refinement_prompt
    assert "US-001" in refinement_prompt
    assert "WireframeSkeletonSpec" in refinement_prompt
    assert "from_input" in generation_prompt
    assert "from_requirement" not in generation_prompt
    assert "from_user_story" not in generation_prompt
