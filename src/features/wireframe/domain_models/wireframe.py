"""Parts of the wireframe skeleton: architecture, screens, flows and traces."""

from enum import Enum
from typing import Annotated, Literal

from pydantic import Field

from src.features.wireframe.domain_models.common import StrictModel, EvidenceLink
from src.features.wireframe.domain_models.feedback import FeedbackRequestId
from src.features.wireframe.domain_models.ui_types import ScreenPurpose
from src.features.wireframe.domain_models.requirements import RequirementRef
from src.features.wireframe.domain_models.user_stories import UserStoryId

# -------------------------
# Patterns
# -------------------------

SCR_ID_PATTERN = r"^SCR-([A-Z0-9-]{1,20}-)?[0-9]{1,}$"
FLOW_ID_PATTERN = r"^FLOW-([A-Z0-9-]{1,20}-)?[0-9]{1,}$"
WTRACE_ID_PATTERN = r"^WTRACE-([A-Z0-9-]{1,20}-)?[0-9]{1,}$"
ACT_ID_PATTERN = r"^ACT-[0-9]{1,}$"
SEC_ID_PATTERN = r"^SEC-[0-9]{1,}$"
JRN_ID_PATTERN = r"^JRN-[0-9]{1,}$"

# -------------------------
# ID / Ref Types
# -------------------------

ScreenId = Annotated[
    str,
    Field(
        pattern=SCR_ID_PATTERN,
        description="Unique screen identifier, such as SCR-001 or SCR-AUTH-01.",
    ),
]

FlowId = Annotated[
    str,
    Field(
        pattern=FLOW_ID_PATTERN,
        description="Unique navigation-flow identifier, such as FLOW-001.",
    ),
]

WireframeTraceId = Annotated[
    str,
    Field(
        pattern=WTRACE_ID_PATTERN,
        description="Unique requirement-to-screen trace identifier.",
    ),
]

ActorId = Annotated[
    str,
    Field(
        pattern=ACT_ID_PATTERN,
        description="Unique actor identifier, such as ACT-1.",
    ),
]

SectionId = Annotated[
    str,
    Field(
        pattern=SEC_ID_PATTERN,
        description="Unique section identifier, such as SEC-1.",
    ),
]

JourneyId = Annotated[
    str,
    Field(
        pattern=JRN_ID_PATTERN,
        description="Unique user journey identifier, such as JRN-1.",
    ),
]

# -------------------------
# Enums
# -------------------------


class FlowTrigger(str, Enum):
    """
    Interaction that initiates a navigation flow.
    """

    navigation = "navigation"
    selection = "selection"
    action = "action"
    submission = "submission"
    system = "system"
    external = "external"


class ScreenCapabilityType(str, Enum):
    """Generic user capabilities provided by a screen."""

    browse = "browse"
    search = "search"
    filter = "filter"
    sort = "sort"
    select = "select"
    create = "create"
    edit = "edit"
    delete = "delete"
    submit = "submit"
    approve = "approve"
    upload = "upload"
    download = "download"
    communicate = "communicate"
    visualize = "visualize"
    manage = "manage"
    refresh = "refresh"
    other = "other"


class ScreenFeedbackType(str, Enum):
    """Feedback states a screen can present after an interaction or system event."""

    error = "error"
    confirmation = "confirmation"
    empty = "empty"
    loading = "loading"
    permission_denied = "permission_denied"


class FeedbackPresentation(str, Enum):
    """How a feedback state is presented without requiring a separate screen."""

    inline = "inline"
    modal = "modal"
    dedicated_screen = "dedicated_screen"


class WireframeTraceRelation(str, Enum):
    """
    Relationship between a requirement/user story and the screen that addresses it.
    """

    satisfies = "satisfies"
    motivates = "motivates"
    constrains = "constrains"
    derived_from = "derived_from"


# -------------------------
# Sub-models
# -------------------------


class ScreenCapability(StrictModel):
    """One generic capability with its screen-specific behavior."""

    type: ScreenCapabilityType
    description: Annotated[str, Field(min_length=1)]


class ScreenFeedback(StrictModel):
    """One feedback state and the way this screen presents it."""

    type: ScreenFeedbackType
    presentation: FeedbackPresentation
    description: Annotated[str, Field(min_length=1)]


class TraceInputRef(StrictModel):
    """
    A single requirement, user story or feedback request justifying a
    'WireframeTraceLink', with its own relation, rationale, and evidence.
    """

    id: RequirementRef | UserStoryId | FeedbackRequestId
    input_type: Literal["requirement", "user_story", "feedback"] = Field(
        description=(
            "Whether 'id' refers to a requirement, a user story, or a request "
            "extracted from user feedback (FB-1, FB-2...)."
        )
    )
    relation: WireframeTraceRelation
    explanation: str = Field(default="", description="Rationale for the trace link.")
    evidence: list[EvidenceLink] = Field(
        default_factory=list,
        description="Optional evidence supporting the trace relation.",
    )


class Actor(StrictModel):
    """
    Someone who uses the application, such as a visitor, a customer or an
    administrator, with the screen where they sign in when they have an
    account, and where signing in takes them.
    """

    id: ActorId
    name: Annotated[
        str,
        Field(min_length=1, max_length=60, description="Actor name, such as Customer."),
    ]
    description: Annotated[
        str,
        Field(
            min_length=1,
            description="Who the actor is and what they use the application for.",
        ),
    ]
    sign_in_screen_id: ScreenId | None = Field(
        default=None,
        description=(
            "Screen where the actor signs in; null for an actor without an "
            "account, such as a visitor."
        ),
    )
    after_sign_in_screen_id: ScreenId | None = Field(
        default=None,
        description=(
            "Screen the actor goes to after signing in; null to return to the "
            "screen it came from, or to the application's entry screen when it "
            "came from none."
        ),
    )


class Section(StrictModel):
    """
    Functional group of screens, such as Catalog, Account or Administration.
    Sections are flat, and each screen joins one through its 'section_id'.
    Sign-in, registration and other access screens form a section of their own.
    """

    id: SectionId
    name: Annotated[
        str,
        Field(min_length=1, max_length=60, description="Section name."),
    ]
    description: Annotated[
        str,
        Field(min_length=1, description="What the section groups."),
    ]


class JourneyStep(StrictModel):
    """One screen an actor goes through on a journey."""

    screen_id: ScreenId = Field(description="Screen of this step.")
    optional: bool = Field(
        description=(
            "Whether the actor can also carry out the task without this screen, "
            "going straight from the step before it to the one after it."
        )
    )


class UserJourney(StrictModel):
    """
    One goal of an actor, followed across several screens from where it enters
    the application to where it reaches that goal, such as finding a product
    and buying it. It usually completes several related user stories.
    """

    id: JourneyId
    name: Annotated[
        str,
        Field(
            min_length=1,
            max_length=60,
            description="Journey name, such as Buy a product.",
        ),
    ]
    actor_id: ActorId = Field(description="Actor who follows this journey.")
    user_story_ids: list[UserStoryId] = Field(
        default_factory=list,
        description="User stories this journey completes.",
    )
    steps: list[JourneyStep] = Field(
        min_length=2,
        description=(
            "Steps the actor takes, in order, from where it enters the "
            "application to where it reaches its goal."
        ),
    )


# -------------------------
# Main Models
# -------------------------
# The parts of 'WireframeSkeletonSpec', in the order the skeleton lists them.


class InformationArchitecture(StrictModel):
    """
    Who uses the application, how its screens are grouped and which journeys
    the actors follow through them. It is decided before the screens, which
    refer to it.
    """

    # Optional only so that a skeleton can be built step by step; validation
    # reports a skeleton without one.
    entry_screen_id: ScreenId | None = Field(
        default=None,
        description=(
            "Screen anyone sees on arriving at the application without asking "
            "for a particular screen: its public home, or its sign-in screen "
            "when nothing is public."
        ),
    )
    actors: list[Actor] = Field(
        default_factory=list,
        description="Actors who use the application.",
    )
    sections: list[Section] = Field(
        default_factory=list,
        description="Sections that group the screens.",
    )
    journeys: list[UserJourney] = Field(
        default_factory=list,
        description="User journeys through the screens.",
    )


class UIScreenBase(StrictModel):
    """
    Fields shared between the skeleton and final screen representations.
    """

    id: ScreenId
    name: Annotated[
        str,
        Field(min_length=1, max_length=60, description="Screen title."),
    ]
    description: Annotated[
        str,
        Field(min_length=1, description="Short explanation of the screen purpose."),
    ]
    route: Annotated[
        str,
        Field(
            min_length=1,
            description=(
                "URL route of the screen. A screen shown once per item, such as a "
                "product or an order, carries the item's identifier as a parameter, "
                "such as /products/{productId}."
            ),
        ),
    ]
    purpose: ScreenPurpose = Field(description="Functional role of the screen.")
    notes: str = Field(
        default="",
        description="Optional design note that is not rendered in the diagram.",
    )
    capabilities: list[ScreenCapability] = Field(
        default_factory=list,
        description="Generic user capabilities supported by this screen.",
    )
    feedback: list[ScreenFeedback] = Field(
        default_factory=list,
        description="Feedback states presented by this screen.",
    )
    section_id: SectionId = Field(description="Section this screen belongs to.")
    is_public: bool = Field(
        description=(
            "Whether anyone can open this screen without signing in, such as a "
            "catalog, a sign-in or a registration screen."
        )
    )
    allowed_actor_ids: list[ActorId] = Field(
        default_factory=list,
        description=(
            "Actors who can open this screen once signed in: required when the "
            "screen is not public, and empty when it is. A link that leads to a "
            "sign-in screen only because a screen is not public follows from this "
            "field, so it is not written as a flow."
        ),
    )
    global_navigation: list[ScreenId] = Field(
        default_factory=list,
        description=(
            "Screens reachable from this screen's persistent header or main menu, "
            "such as home, cart or account. A screen that hides part of that "
            "navigation, such as a checkout step, lists only what it keeps. These "
            "links are not written as flows."
        ),
    )
    section_navigation: list[ScreenId] = Field(
        default_factory=list,
        description=(
            "Screens of this screen's own section reachable through its tabs or "
            "local menu. These links are not written as flows."
        ),
    )


class NavigationFlowBase(StrictModel):
    """
    Fields shared between the skeleton and final navigation-flow representations.
    """

    id: FlowId
    from_screen: ScreenId = Field(description="Originating screen identifier.")
    to_screen: ScreenId = Field(description="Destination screen identifier.")
    trigger: FlowTrigger = Field(description="Interaction that initiates this flow.")
    trigger_label: str = Field(default="", description="Human-readable trigger label.")
    condition: str = Field(
        default="", description="Condition required for the transition."
    )


class WireframeTraceLink(StrictModel):
    """
    Traceability relation from one or more requirements, user stories or
    feedback requests to a screen. A screen commonly ends up justified by more
    than one source at once (e.g. a requirement and the user story that
    motivated it).
    """

    id: WireframeTraceId
    from_input: list["TraceInputRef"] = Field(
        min_length=1,
        description="Requirements, user stories or feedback requests this link traces from.",
    )
    to_screen: ScreenId
