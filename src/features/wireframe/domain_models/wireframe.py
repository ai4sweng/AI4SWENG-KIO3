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
    route: Annotated[str, Field(min_length=1, description="URL route of the screen.")]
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
    is_primary: bool = Field(
        default=True,
        description="Whether the renderer shows this as a primary flow.",
    )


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
