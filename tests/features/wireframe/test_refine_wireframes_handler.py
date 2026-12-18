from pathlib import Path

import pytest

from src.core.exceptions.base import (
    KioException,
    NotFoundException,
    ValidationException,
)
from src.features.wireframe.domain_models.feedback import FeedbackRequestStatus
from src.features.wireframe.domain_models.wireframe import (
    NavigationFlowBase,
    TraceInputRef,
    UIScreenBase,
    WireframeTraceLink,
)
from src.features.wireframe.handlers.generate_wireframes import (
    GenerateWireframesHandler,
)
from src.features.wireframe.handlers.refine_wireframes import RefineWireframesHandler
from src.features.wireframe.models import Wireframe
from src.features.wireframe.schemas import RequirementIn, UserStoryIn
from src.features.wireframe.structured_output import WireframeFeedbackRefinement
from tests.features.wireframe.factories import (
    FakeWireframeLLM,
    InMemoryWireframeRepository,
    make_feedback_request,
    make_requirement_payload,
    make_skeleton,
    make_user_story_payload,
)

FEEDBACK = "Rename the application to Storefront."


async def generated_run(repo: InMemoryWireframeRepository) -> Wireframe:
    return await GenerateWireframesHandler(FakeWireframeLLM(), repo).handle(
        [RequirementIn.model_validate(make_requirement_payload())],
        [UserStoryIn.model_validate(make_user_story_payload())],
    )


def refining_llm(
    *request_texts: str,
    app_name: str = "Storefront",
    status: FeedbackRequestStatus = FeedbackRequestStatus.applied,
    first_number: int = 1,
) -> FakeWireframeLLM:
    """An LLM that answers with the given requests and a skeleton named app_name.

    The generated skeleton is called "Shop", so any other name is a change.
    """
    return FakeWireframeLLM(
        refinement=WireframeFeedbackRefinement(
            requests=[
                make_feedback_request(f"FB-{number}", text, status)
                for number, text in enumerate(request_texts, start=first_number)
            ],
            skeleton=make_skeleton().model_copy(update={"app_name": app_name}),
        )
    )


def stored(request_id: str, text: str, status: str = "applied") -> dict:
    return {
        "id": request_id,
        "text": text,
        "status": status,
        "explanation": "SCR-001 was changed for it.",
    }


# -------------------------
# A refinement creates a new run
# -------------------------


@pytest.mark.asyncio
async def test_a_refinement_is_saved_as_a_new_run_that_points_to_its_parent() -> None:
    repo = InMemoryWireframeRepository()
    parent = await generated_run(repo)
    parent_skeleton = dict(parent.skeleton)

    refined = await RefineWireframesHandler(
        refining_llm("Rename the application to Storefront."), repo
    ).handle(parent.run_id, FEEDBACK)

    assert refined.run_id != parent.run_id
    assert refined.parent_run_id == parent.run_id
    assert refined.feedback == FEEDBACK
    assert refined.skeleton["app_name"] == "Storefront"
    assert refined.input_requirements == parent.input_requirements
    assert refined.input_user_stories == parent.input_user_stories
    # A refinement is validated but not judged.
    assert refined.validation_issues == []
    assert refined.judgement is None
    # The parent is kept as it was.
    assert repo.saved == [parent, refined]
    assert parent.skeleton == parent_skeleton
    assert parent.parent_run_id is None


@pytest.mark.asyncio
async def test_the_requests_keep_the_numbers_the_model_gave_them() -> None:
    repo = InMemoryWireframeRepository()
    parent = await generated_run(repo)

    refined = await RefineWireframesHandler(
        refining_llm("Rename the application.", "Merge login and registration."),
        repo,
    ).handle(parent.run_id, FEEDBACK)

    assert refined.feedback_requests == [
        stored("FB-1", "Rename the application."),
        stored("FB-2", "Merge login and registration."),
    ]


@pytest.mark.asyncio
async def test_a_second_refinement_inherits_and_continues_the_requests() -> None:
    repo = InMemoryWireframeRepository()
    parent = await generated_run(repo)
    first = await RefineWireframesHandler(
        refining_llm("Rename the application."), repo
    ).handle(parent.run_id, FEEDBACK)
    llm = refining_llm(
        "Give the retailer its own entry.", app_name="Shopfront", first_number=2
    )

    second = await RefineWireframesHandler(llm, repo).handle(
        first.run_id, "The retailer needs its own entry."
    )

    assert second.parent_run_id == first.run_id
    assert second.feedback_requests == [
        stored("FB-1", "Rename the application."),
        stored("FB-2", "Give the retailer its own entry."),
    ]
    # The model refines the refined skeleton and is told what it already reflects.
    assert '"app_name": "Storefront"' in llm.prompts[0]
    assert "Rename the application." in llm.prompts[0]


@pytest.mark.asyncio
async def test_a_request_that_reuses_an_earlier_number_creates_no_run() -> None:
    repo = InMemoryWireframeRepository()
    parent = await generated_run(repo)
    first = await RefineWireframesHandler(
        refining_llm("Rename the application."), repo
    ).handle(parent.run_id, FEEDBACK)
    # FB-1 is already taken by the first refinement.
    llm = refining_llm("Give the retailer its own entry.", app_name="Shopfront")

    with pytest.raises(KioException) as exc_info:
        await RefineWireframesHandler(llm, repo).handle(
            first.run_id, "The retailer needs its own entry."
        )

    assert exc_info.value.details["new_request_ids"] == ["FB-1"]
    assert repo.saved == [parent, first]


@pytest.mark.asyncio
async def test_a_screen_added_for_a_request_is_traced_to_it() -> None:
    repo = InMemoryWireframeRepository()
    parent = await generated_run(repo)
    skeleton = make_skeleton()
    review = UIScreenBase(
        id="SCR-003",
        name="Order review",
        description="Reviews the order before paying.",
        route="/review",
        purpose="process",
        section_id="SEC-1",
        is_public=True,
    )
    refined_skeleton = skeleton.model_copy(
        update={
            "screens": [*skeleton.screens, review],
            "flows": [
                *skeleton.flows,
                NavigationFlowBase(
                    id="FLOW-003",
                    from_screen="SCR-002",
                    to_screen=review.id,
                    trigger="navigation",
                    trigger_label="Review order",
                ),
            ],
            "trace_links": [
                *skeleton.trace_links,
                WireframeTraceLink(
                    id="WTRACE-003",
                    from_input=[
                        TraceInputRef(
                            id="FB-1", input_type="feedback", relation="satisfies"
                        )
                    ],
                    to_screen=review.id,
                ),
            ],
        }
    )
    llm = FakeWireframeLLM(
        refinement=WireframeFeedbackRefinement(
            requests=[make_feedback_request("FB-1", "Review the order first.")],
            skeleton=refined_skeleton,
        )
    )

    refined = await RefineWireframesHandler(llm, repo).handle(
        parent.run_id, "Add a review step before paying."
    )

    # Neither untraced nor an unknown input: the request justifies the screen.
    assert refined.validation_issues == []


@pytest.mark.asyncio
async def test_each_refinement_writes_its_development_output(
    development_output_dir: Path,
) -> None:
    repo = InMemoryWireframeRepository()
    parent = await generated_run(repo)

    refined = await RefineWireframesHandler(
        refining_llm("Rename the application."), repo
    ).handle(parent.run_id, FEEDBACK)

    run_dir = development_output_dir / refined.run_id
    assert (run_dir / "diagrams" / "site-map.png").exists()
    assert FEEDBACK in (run_dir / "result.json").read_text(encoding="utf-8")


# -------------------------
# What is rejected
# -------------------------


@pytest.mark.asyncio
async def test_feedback_that_asks_for_no_change_creates_no_run() -> None:
    repo = InMemoryWireframeRepository()
    parent = await generated_run(repo)

    with pytest.raises(ValidationException):
        await RefineWireframesHandler(refining_llm(), repo).handle(
            parent.run_id, "Looks good to me."
        )

    assert repo.saved == [parent]


@pytest.mark.asyncio
async def test_feedback_the_skeleton_already_satisfies_creates_no_run() -> None:
    repo = InMemoryWireframeRepository()
    parent = await generated_run(repo)
    llm = refining_llm(
        "Make sign in reachable from the storefront.",
        app_name="Shop",
        status=FeedbackRequestStatus.already_satisfied,
    )

    with pytest.raises(ValidationException) as exc_info:
        await RefineWireframesHandler(llm, repo).handle(
            parent.run_id, "Sign in should be reachable from the storefront."
        )

    assert exc_info.value.message == (
        "The wireframe already does what the feedback asks for."
    )
    assert exc_info.value.details["feedback_requests"] == [
        stored(
            "FB-1",
            "Make sign in reachable from the storefront.",
            status="already_satisfied",
        )
    ]
    assert repo.saved == [parent]


@pytest.mark.asyncio
async def test_a_refinement_keeps_requests_that_were_already_satisfied() -> None:
    repo = InMemoryWireframeRepository()
    parent = await generated_run(repo)
    llm = FakeWireframeLLM(
        refinement=WireframeFeedbackRefinement(
            requests=[
                make_feedback_request(
                    "FB-1",
                    "Make sign in reachable from the storefront.",
                    FeedbackRequestStatus.already_satisfied,
                ),
                make_feedback_request("FB-2", "Rename the application."),
            ],
            skeleton=make_skeleton().model_copy(update={"app_name": "Storefront"}),
        )
    )

    refined = await RefineWireframesHandler(llm, repo).handle(parent.run_id, FEEDBACK)

    # Both are kept: a later refinement must not undo either of them.
    assert [r["status"] for r in refined.feedback_requests] == [
        "already_satisfied",
        "applied",
    ]


@pytest.mark.asyncio
async def test_refining_an_unknown_run_is_not_found() -> None:
    with pytest.raises(NotFoundException):
        await RefineWireframesHandler(
            refining_llm("Rename the application."), InMemoryWireframeRepository()
        ).handle("does-not-exist", FEEDBACK)
