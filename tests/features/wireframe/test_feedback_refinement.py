import asyncio

import pytest
from pydantic import ValidationError

from src.features.wireframe.domain_models.feedback import FeedbackRequest
from src.features.wireframe.domain_models.requirements import FormalRequirement
from src.features.wireframe.domain_models.user_stories import FormalUserStory
from src.features.wireframe.services.feedback_refinement import refine_from_feedback
from src.features.wireframe.services.prompting import build_feedback_refinement_prompt
from src.features.wireframe.structured_output import WireframeFeedbackRefinement
from tests.features.wireframe.factories import (
    make_feedback_request,
    make_redundant_flow,
    make_requirement_payload,
    make_shop_skeleton,
    make_skeleton,
    make_user_story_payload,
)

# -------------------------
# Contract with the LLM
# -------------------------


def test_a_refinement_answer_carries_requests_and_a_complete_skeleton() -> None:
    answer = WireframeFeedbackRefinement.model_validate(
        {
            "requests": [
                {
                    "id": "FB-1",
                    "text": "Merge login and registration.",
                    "status": "applied",
                    "explanation": "SCR-006 and SCR-007 were merged.",
                }
            ],
            "skeleton": make_skeleton().model_dump(mode="json"),
        }
    )

    assert [request.id for request in answer.requests] == ["FB-1"]
    assert answer.skeleton == make_skeleton()


def test_a_request_identifier_must_follow_the_feedback_pattern() -> None:
    with pytest.raises(ValidationError):
        make_feedback_request("REQ-1", "Merge login and registration.")


class FakeRefinementLLM:
    def __init__(self, answer: WireframeFeedbackRefinement) -> None:
        self.answer = answer

    async def generate_structured(self, prompt, response_format):
        assert response_format is WireframeFeedbackRefinement
        return self.answer


def test_the_refined_skeleton_has_no_flows_that_repeat_its_navigation() -> None:
    expected = make_shop_skeleton()
    answer = WireframeFeedbackRefinement(
        requests=[make_feedback_request("FB-1", "Add a way back to the catalog.")],
        skeleton=expected.model_copy(
            update={"flows": [*expected.flows, make_redundant_flow()]}
        ),
    )

    refinement = asyncio.run(
        refine_from_feedback(
            FakeRefinementLLM(answer), expected, "Add a way back.", [], [], []
        )
    )

    assert refinement.requests == answer.requests
    assert refinement.skeleton.flows == expected.flows


# -------------------------
# Prompt
# -------------------------


def build_prompt(previous_requests: list[FeedbackRequest]) -> str:
    return build_feedback_refinement_prompt(
        make_skeleton(),
        "Merge the login and registration screens.",
        previous_requests,
        [FormalRequirement.model_validate(make_requirement_payload())],
        [
            FormalUserStory.model_validate(
                {
                    **make_user_story_payload(),
                    "id": str(make_user_story_payload()["id"]),
                }
            )
        ],
    )


def test_the_prompt_carries_the_feedback_and_the_current_skeleton() -> None:
    prompt = build_prompt([])

    assert "Merge the login and registration screens." in prompt
    assert make_skeleton().screens[0].id in prompt
    assert "starting at FB-1," in " ".join(prompt.split())
    assert "Requests Already Applied" not in prompt


def test_new_requests_continue_the_numbering_of_earlier_ones() -> None:
    earlier = [
        make_feedback_request("FB-1", "Give the retailer its own entry."),
        make_feedback_request("FB-2", "Rename the catalog screen."),
    ]

    prompt = build_prompt(earlier)

    assert "Requests Already Applied" in prompt
    assert "Give the retailer its own entry." in prompt
    assert "starting at FB-3," in " ".join(prompt.split())
