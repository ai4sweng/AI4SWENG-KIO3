"""Test factories for wireframe generation."""

from typing import Any

from pydantic import BaseModel

from src.features.wireframe.domain_models.feedback import (
    FeedbackRequest,
    FeedbackRequestStatus,
)
from src.features.wireframe.domain_models.judgement import (
    AssessmentStatus,
    RequirementAssessment,
    UserStoryAssessment,
    WireframeJudgement,
)
from src.features.wireframe.domain_models.wireframe import (
    NavigationFlowBase,
    TraceInputRef,
    UIScreenBase,
    WireframeTraceLink,
)
from src.features.wireframe.models import Wireframe
from src.features.wireframe.structured_output import (
    WireframeFeedbackRefinement,
    WireframeSkeletonSpec,
)

REQUIREMENT_REF = "SW-FUNC-001"
USER_STORY_ID = 1

# What a successful generate_wireframes call returns, as the agent tests expect it.
ARTIFACTS: dict[str, Any] = {
    "run_id": "6f1c2a9e-0d4b-4c51-9a37-2b8e5d7f1c03",
    "errors_total": 0,
}


def make_requirement_payload(**overrides: Any) -> dict[str, Any]:
    """A requirement as the requirement feature returns it."""
    fields: dict[str, Any] = {
        "id": 146,
        "ref": REQUIREMENT_REF,
        "title": "Browse product catalog",
        "description": "The system shall allow customers to browse the catalog.",
        "goal": "Find products quickly.",
        "stakeholders": "Customers.",
        "preconditions": "",
        "postconditions": "",
        "expected_behavior": "The system displays catalog items.",
        "trigger": "",
        "inputs": "",
        "outputs": "",
        "extra": {},
    }
    return {**fields, **overrides}


def make_user_story_payload(**overrides: Any) -> dict[str, Any]:
    """A user story as the user story feature returns it."""
    fields: dict[str, Any] = {
        "id": USER_STORY_ID,
        "text": "As a customer, I want to browse the catalog in order to find products.",
        "acceptance_criteria": ["The customer can open a product from the catalog."],
    }
    return {**fields, **overrides}


def make_skeleton() -> WireframeSkeletonSpec:
    """A skeleton that passes every structural check for the payloads above."""
    catalog = UIScreenBase(
        id="SCR-001",
        name="Catalog",
        description="Lists the products.",
        route="/catalog",
        purpose="search",
    )
    detail = UIScreenBase(
        id="SCR-002",
        name="Product detail",
        description="Shows one product.",
        route="/products/:id",
        purpose="detail",
    )
    sources = [
        TraceInputRef(
            id=REQUIREMENT_REF, input_type="requirement", relation="satisfies"
        ),
        TraceInputRef(
            id=str(USER_STORY_ID), input_type="user_story", relation="satisfies"
        ),
    ]
    return WireframeSkeletonSpec(
        app_name="Shop",
        screens=[catalog, detail],
        flows=[
            NavigationFlowBase(
                id="FLOW-001",
                from_screen=catalog.id,
                to_screen=detail.id,
                trigger="selection",
                trigger_label="Select product",
            ),
            NavigationFlowBase(
                id="FLOW-002",
                from_screen=detail.id,
                to_screen=catalog.id,
                trigger="navigation",
                trigger_label="Back to catalog",
            ),
        ],
        trace_links=[
            WireframeTraceLink(
                id="WTRACE-001", from_input=sources, to_screen=catalog.id
            ),
            WireframeTraceLink(
                id="WTRACE-002", from_input=sources, to_screen=detail.id
            ),
        ],
    )


def make_judgement() -> WireframeJudgement:
    """A valid judgement of ``make_skeleton`` with nothing left to repair."""
    return WireframeJudgement(
        user_story_assessments=[
            UserStoryAssessment(
                user_story_id=str(USER_STORY_ID),
                status=AssessmentStatus.covered,
                supporting_screen_ids=["SCR-001", "SCR-002"],
                supporting_flow_ids=["FLOW-001"],
                rationale="The catalog leads to the product detail.",
            )
        ],
        requirement_assessments=[
            RequirementAssessment(
                requirement_id=REQUIREMENT_REF,
                status=AssessmentStatus.covered,
                supporting_screen_ids=["SCR-001"],
                rationale="The catalog screen lists the products.",
            )
        ],
    )


class FakeWireframeLLM:
    """Serves the skeleton and judgement stages, recording what was asked for."""

    def __init__(
        self,
        skeleton: WireframeSkeletonSpec | None = None,
        judgement: WireframeJudgement | None = None,
        refinement: WireframeFeedbackRefinement | None = None,
    ) -> None:
        self.skeleton = skeleton or make_skeleton()
        self.judgement = judgement or make_judgement()
        self.refinement = refinement
        self.prompts: list[str] = []
        self.requested: list[str] = []

    async def generate(self, prompt: str) -> str:
        raise AssertionError("Wireframe generation only uses structured output.")

    async def generate_structured[T: BaseModel](
        self, prompt: str, response_format: type[T]
    ) -> T:
        self.requested.append(response_format.__name__)
        self.prompts.append(prompt)
        if response_format is WireframeSkeletonSpec:
            return self.skeleton  # type: ignore[return-value]
        if response_format is WireframeJudgement:
            return self.judgement  # type: ignore[return-value]
        if response_format is WireframeFeedbackRefinement and self.refinement:
            return self.refinement  # type: ignore[return-value]
        raise AssertionError(f"Unexpected response format {response_format.__name__}")


class RecordingLLMFactory:
    """Hands out one LLM and remembers which provider and model were requested."""

    def __init__(self, llm: FakeWireframeLLM) -> None:
        self.llm = llm
        self.requested: list[tuple[str, str]] = []

    def get(self, provider: str, model: str) -> FakeWireframeLLM:
        self.requested.append((provider, model))
        return self.llm


class InMemoryWireframeRepository:
    """Keeps the saved runs in a list, in place of the database."""

    def __init__(self) -> None:
        self.saved: list[Wireframe] = []

    async def save(self, wireframe: Wireframe) -> Wireframe:
        wireframe.id = len(self.saved) + 1
        self.saved.append(wireframe)
        return wireframe

    async def get_by_run_id(self, run_id: str) -> Wireframe | None:
        return next((w for w in self.saved if w.run_id == run_id), None)


def make_feedback_request(
    request_id: str,
    text: str,
    status: FeedbackRequestStatus = FeedbackRequestStatus.applied,
) -> FeedbackRequest:
    return FeedbackRequest(
        id=request_id,
        text=text,
        status=status,
        explanation="SCR-001 was changed for it.",
    )
