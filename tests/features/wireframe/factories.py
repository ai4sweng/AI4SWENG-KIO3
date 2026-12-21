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
    Actor,
    InformationArchitecture,
    JourneyStep,
    NavigationFlowBase,
    Section,
    TraceInputRef,
    UIScreenBase,
    UserJourney,
    WireframeTraceLink,
)
from src.features.wireframe.models import Wireframe
from src.features.wireframe.schemas import GenerateWireframesOut
from src.features.wireframe.structured_output import (
    WireframeFeedbackRefinement,
    WireframeSkeletonSpec,
)

REQUIREMENT_REF = "SW-FUNC-001"
USER_STORY_ID = 1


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


def journey_steps(
    *screen_ids: str, optional: tuple[str, ...] = ()
) -> list[JourneyStep]:
    """Steps through these screens, the ones listed in ``optional`` optional."""
    return [
        JourneyStep(screen_id=screen_id, optional=screen_id in optional)
        for screen_id in screen_ids
    ]


def make_skeleton() -> WireframeSkeletonSpec:
    """A skeleton that passes every structural check for the payloads above."""
    catalog = UIScreenBase(
        id="SCR-001",
        name="Catalog",
        description="Lists the products.",
        route="/catalog",
        purpose="search",
        section_id="SEC-1",
        is_public=True,
    )
    detail = UIScreenBase(
        id="SCR-002",
        name="Product detail",
        description="Shows one product.",
        route="/products/:id",
        purpose="detail",
        section_id="SEC-1",
        is_public=True,
    )
    architecture = InformationArchitecture(
        entry_screen_id=catalog.id,
        actors=[
            Actor(
                id="ACT-1",
                name="Customer",
                description="Browses the catalog without an account.",
            )
        ],
        sections=[Section(id="SEC-1", name="Catalog", description="Products on sale.")],
        journeys=[
            UserJourney(
                id="JRN-1",
                name="Find a product",
                actor_id="ACT-1",
                user_story_ids=[str(USER_STORY_ID)],
                steps=journey_steps(catalog.id, detail.id),
            )
        ],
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
        information_architecture=architecture,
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


class Shop:
    """Identifiers in ``make_shop_skeleton``."""

    VISITOR = "ACT-1"
    CUSTOMER = "ACT-2"
    CATALOG_SECTION = "SEC-1"
    PURCHASE_SECTION = "SEC-2"
    ACCOUNT_SECTION = "SEC-3"
    ACCESS_SECTION = "SEC-4"
    CATALOG = "SCR-001"
    PRODUCT = "SCR-002"
    CART = "SCR-003"
    CHECKOUT = "SCR-004"
    ACCOUNT = "SCR-005"
    ORDERS = "SCR-006"
    SIGN_IN = "SCR-007"
    REGISTER = "SCR-008"
    BUY_STORY = "1"
    ORDERS_STORY = "2"


def make_architecture_screen(
    screen_id: str,
    name: str,
    purpose: str,
    section_id: str,
    allowed_actor_ids: list[str] | None,
    global_navigation: list[str] | None = None,
    section_navigation: list[str] | None = None,
) -> UIScreenBase:
    """A screen whose route follows from its name, public when no actor is given."""
    return UIScreenBase(
        id=screen_id,
        name=name,
        description=f"The {name.lower()} screen.",
        route="/" + name.lower().replace(" ", "-"),
        purpose=purpose,
        section_id=section_id,
        is_public=allowed_actor_ids is None,
        allowed_actor_ids=allowed_actor_ids or [],
        global_navigation=global_navigation or [],
        section_navigation=section_navigation or [],
    )


def make_shop_skeleton() -> WireframeSkeletonSpec:
    """A shop that visitors browse and customers buy from once signed in.

    The header links to the catalog, the cart and the account. The checkout is
    closed: it only lets the customer go back to the catalog. Every screen is
    traced to ``REQUIREMENT_REF``.
    """
    s = Shop
    public = None
    header = [s.CATALOG, s.CART, s.ACCOUNT]
    screen = make_architecture_screen
    screens = [
        screen(s.CATALOG, "Catalog", "search", s.CATALOG_SECTION, public, header),
        # One page per product, so its route carries the product.
        screen(
            s.PRODUCT, "Product", "detail", s.CATALOG_SECTION, public, header
        ).model_copy(update={"route": "/products/{productId}"}),
        screen(s.CART, "Cart", "workspace", s.PURCHASE_SECTION, public, header),
        screen(
            s.CHECKOUT,
            "Checkout",
            "process",
            s.PURCHASE_SECTION,
            [s.CUSTOMER],
            [s.CATALOG],
        ),
        screen(
            s.ACCOUNT,
            "Account",
            "profile",
            s.ACCOUNT_SECTION,
            [s.CUSTOMER],
            header,
            [s.ORDERS],
        ),
        screen(
            s.ORDERS,
            "Orders",
            "dashboard",
            s.ACCOUNT_SECTION,
            [s.CUSTOMER],
            header,
            [s.ACCOUNT],
        ),
        screen(s.SIGN_IN, "Sign in", "auth", s.ACCESS_SECTION, public),
        screen(s.REGISTER, "Register", "auth", s.ACCESS_SECTION, public),
    ]

    def flow(flow_id: str, source: str, target: str, trigger: str, label: str):
        return NavigationFlowBase(
            id=flow_id,
            from_screen=source,
            to_screen=target,
            trigger=trigger,
            trigger_label=label,
        )

    architecture = InformationArchitecture(
        entry_screen_id=s.CATALOG,
        actors=[
            Actor(
                id=s.VISITOR,
                name="Visitor",
                description="Browses the catalog without an account.",
            ),
            # Signing in returns the customer to the screen it came from.
            Actor(
                id=s.CUSTOMER,
                name="Customer",
                description="Buys products and follows their orders.",
                sign_in_screen_id=s.SIGN_IN,
            ),
        ],
        sections=[
            Section(id=s.CATALOG_SECTION, name="Catalog", description="Products."),
            Section(id=s.PURCHASE_SECTION, name="Purchase", description="Buying."),
            Section(id=s.ACCOUNT_SECTION, name="Account", description="Orders."),
            Section(id=s.ACCESS_SECTION, name="Access", description="Sign in."),
        ],
        journeys=[
            # Journeys start without a session, so they go through the sign-in
            # detour before the screens that need it.
            UserJourney(
                id="JRN-1",
                name="Buy a product",
                actor_id=s.CUSTOMER,
                user_story_ids=[s.BUY_STORY],
                steps=journey_steps(
                    s.CATALOG, s.PRODUCT, s.CART, s.SIGN_IN, s.CHECKOUT
                ),
            ),
            UserJourney(
                id="JRN-2",
                name="Follow my orders",
                actor_id=s.CUSTOMER,
                user_story_ids=[s.ORDERS_STORY],
                steps=journey_steps(s.CATALOG, s.SIGN_IN, s.ACCOUNT, s.ORDERS),
            ),
        ],
    )
    trace_source = [
        TraceInputRef(
            id=REQUIREMENT_REF, input_type="requirement", relation="satisfies"
        )
    ]
    return WireframeSkeletonSpec(
        app_name="Shop",
        information_architecture=architecture,
        screens=screens,
        flows=[
            flow("FLOW-001", s.CATALOG, s.PRODUCT, "selection", "Open product"),
            flow("FLOW-002", s.PRODUCT, s.CART, "action", "Add to cart"),
            flow("FLOW-003", s.CART, s.CHECKOUT, "navigation", "Proceed to checkout"),
            flow("FLOW-004", s.SIGN_IN, s.REGISTER, "navigation", "Create an account"),
            flow("FLOW-005", s.REGISTER, s.SIGN_IN, "navigation", "Back to sign in"),
        ],
        trace_links=[
            WireframeTraceLink(
                id=f"WTRACE-{index:03d}", from_input=trace_source, to_screen=screen.id
            )
            for index, screen in enumerate(screens, start=1)
        ],
    )


def make_redundant_flow() -> NavigationFlowBase:
    """Plain navigation from the product to the catalog, which its header links to."""
    return NavigationFlowBase(
        id="FLOW-009",
        from_screen=Shop.PRODUCT,
        to_screen=Shop.CATALOG,
        trigger="navigation",
        trigger_label="Back to the catalog",
    )


class Clinic:
    """Identifiers in ``make_private_skeleton``."""

    DOCTOR = "ACT-1"
    WORK_SECTION = "SEC-1"
    ACCESS_SECTION = "SEC-2"
    SIGN_IN = "SCR-001"
    SCHEDULE = "SCR-002"
    PATIENT = "SCR-003"
    SCHEDULE_STORY = "1"


def make_private_skeleton() -> WireframeSkeletonSpec:
    """A private application: every screen but the sign-in requires an account."""
    c = Clinic
    screen = make_architecture_screen
    screens = [
        screen(c.SIGN_IN, "Sign in", "auth", c.ACCESS_SECTION, None),
        screen(c.SCHEDULE, "Schedule", "dashboard", c.WORK_SECTION, [c.DOCTOR]),
        screen(c.PATIENT, "Patient", "detail", c.WORK_SECTION, [c.DOCTOR]),
    ]
    trace_source = [
        TraceInputRef(
            id=REQUIREMENT_REF, input_type="requirement", relation="satisfies"
        )
    ]
    return WireframeSkeletonSpec(
        app_name="Clinic",
        # Nothing is public, so the application enters through its sign-in
        # screen and signing in leads the doctor to the schedule.
        information_architecture=InformationArchitecture(
            entry_screen_id=c.SIGN_IN,
            actors=[
                Actor(
                    id=c.DOCTOR,
                    name="Doctor",
                    description="Sees the patients of the day.",
                    sign_in_screen_id=c.SIGN_IN,
                    after_sign_in_screen_id=c.SCHEDULE,
                )
            ],
            sections=[
                Section(id=c.WORK_SECTION, name="Work", description="Daily work."),
                Section(id=c.ACCESS_SECTION, name="Access", description="Sign in."),
            ],
            journeys=[
                # Opening the sign-in screen leads to the doctor's entry screen.
                UserJourney(
                    id="JRN-1",
                    name="See a patient of the day",
                    actor_id=c.DOCTOR,
                    user_story_ids=[c.SCHEDULE_STORY],
                    steps=journey_steps(c.SIGN_IN, c.SCHEDULE, c.PATIENT),
                )
            ],
        ),
        screens=screens,
        flows=[
            NavigationFlowBase(
                id="FLOW-001",
                from_screen=c.SCHEDULE,
                to_screen=c.PATIENT,
                trigger="selection",
                trigger_label="Open patient",
            ),
            NavigationFlowBase(
                id="FLOW-002",
                from_screen=c.PATIENT,
                to_screen=c.SCHEDULE,
                trigger="navigation",
                trigger_label="Back to schedule",
            ),
        ],
        trace_links=[
            WireframeTraceLink(
                id=f"WTRACE-{index:03d}", from_input=trace_source, to_screen=screen.id
            )
            for index, screen in enumerate(screens, start=1)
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


def make_wireframe(
    run_id: str = "6f1c2a9e-0d4b-4c51-9a37-2b8e5d7f1c03", **overrides: Any
) -> Wireframe:
    """A stored run of ``make_skeleton``, judged and without errors."""
    fields: dict[str, Any] = {
        "run_id": run_id,
        "input_requirements": [make_requirement_payload()],
        "input_user_stories": [make_user_story_payload()],
        "skeleton": make_skeleton().model_dump(mode="json"),
        "validation_issues": [],
        "judgement": make_judgement().model_dump(mode="json"),
        "feedback_requests": [],
    }
    return Wireframe(**{**fields, **overrides})


# What a successful generate_wireframes call returns, as the agent tests expect it.
ARTIFACTS: dict[str, Any] = GenerateWireframesOut.from_wireframe(
    make_wireframe()
).model_dump(mode="json")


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
