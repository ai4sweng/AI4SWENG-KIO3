
from datetime import datetime, timezone
from enum import Enum
from typing import Annotated

from pydantic import Field

from .common_types import StrictModel, EvidenceLink, VERSION_PATTERN
from .wireframe_types import UIComponentType, ScreenPurpose

# -------------------------
# ID Patterns
# -------------------------

UIAKB_ID_PATTERN  = r"^UIAKB-([A-Z0-9-]{1,20}-)?[0-9]{1,}$"


# -------------------------
# ID / Ref Types
# -------------------------

UIAKBId = Annotated[
    str,
    Field(
        pattern=UIAKB_ID_PATTERN,
        description="Unique UI knowledge base entry identifier.",
        json_schema_extra={"examples": ["UIAKB-001", "UIAKB-NAV-01"]},
    ),
]


# -------------------------
# Enums
# -------------------------

class UIAKBItemType(str, Enum):
    """Categories of UI/UX knowledge base entries."""
    ui_pattern          = "ui_pattern"
    navigation_pattern  = "navigation_pattern"
    ux_guideline        = "ux_guideline"
    accessibility       = "accessibility"
    layout_pattern      = "layout_pattern"
    anti_pattern        = "anti_pattern"
    interaction_pattern = "interaction_pattern"


# -------------------------
# Sub-models
# -------------------------

class UIApplicability(StrictModel):
    """
    Conditions that determine when this pattern should (or should not) be used.
    """
    preconditions: list[str] = Field(
        default_factory=list,
        description="Context required for this pattern to apply.",
        json_schema_extra={"examples": [["Application requires user authentication", "Multiple user roles exist"]]},
    )
    when_not_to_use: list[str] = Field(
        default_factory=list,
        description="Scenarios where this pattern is inappropriate.",
        json_schema_extra={"examples": [["Single-page apps with no routing", "Anonymous-only access"]]},
    )
    requires: list[str] = Field(
        default_factory=list,
        description="Other patterns or capabilities required alongside this one.",
    )
    conflicts_with: list[str] = Field(
        default_factory=list,
        description="Patterns that should not be combined with this one.",
    )

class SuggestedScreen(StrictModel):
    """
    A screen template suggested by a UI pattern.
    The LLM can use this as a starting point when generating screens.
    """
    name_hint: str = Field(
        default="",
        description="Suggested screen name (e.g., 'Login', 'Register', 'Dashboard').",
    )
    purpose: ScreenPurpose = Field(
        description="Functional role of the suggested screen.",
    )
    suggested_components: list[UIComponentType] = Field(
        default_factory=list,
        description=(
            "List of UIComponentType values recommended for this screen. "
            "These are hints, not constraints."
        ),
        json_schema_extra={"examples": [["form", "input_field", "button", "link"]]},
    )
    notes: str = Field(default="", description="Design notes for this screen template.")
    

class UIProfile(StrictModel):
    """
    The structural and UX impact of applying this pattern.
    """
    suggested_screens: list[SuggestedScreen] = Field(
        default_factory=list,
        description="Screens the pattern typically introduces.",
    )
    suggested_component_types: list[UIComponentType] = Field(
        default_factory=list,
        description="Component types commonly found when this pattern is applied.",
    )
    typical_flows: list[str] = Field(
        default_factory=list,
        description="Typical navigation paths in natural language.",
        json_schema_extra={"examples": [["Landing → Login → Dashboard", "Cart → Checkout → Confirmation"]]},
    )

class UIEffects(StrictModel):
    """
    The consequences of applying this pattern, both structural and UX-related.
    """
    structural_effects: list[str] = Field(
        default_factory=list,
        description="Structural changes or impacts resulting from this pattern.",
    )
    ux_effects: list[str] = Field(
        default_factory=list,
        description="UX quality attributes affected (e.g., learnability, efficiency).",
    )
    flow_effects: list[str] = Field(
        default_factory=list,
        description="Changes to user flows or navigation complexity.",
    )   


# -------------------------
# Main Model
# -------------------------

class UIAKBEntry(StrictModel):
    """
    A single entry in the UI Architecture Knowledge Base.

    Loaded from data/akb/*.json at pipeline startup and retrieved by the
    akb/retrieval module using tag + text similarity scoring against the
    input requirements.

    Retrieved entries are injected into the LLM prompt to ground
    wireframe generation in established UI/UX patterns.
    """
    id: UIAKBId
    name: Annotated[str, Field(
        min_length=1,
        description="Pattern or guideline name.",
        json_schema_extra={"examples": ["Login Screen Pattern", "Wizard Multi-step Form", "Dashboard Overview"]},
    )]
    type: UIAKBItemType
    version: Annotated[str, Field(
        pattern=VERSION_PATTERN,
        default="1.0",
    )]
    description: Annotated[str, Field(
        min_length=1,
        description="Detailed description of the UI pattern and its intent.",
    )]
    applicability: UIApplicability = Field(
        default_factory=UIApplicability,
        description="When and where to apply this pattern.",
    )
    profile: UIProfile = Field(
        default_factory=UIProfile,
        description="Typical structural and UX characteristics when this pattern is applied.",
    )
    benefits: list[str] = Field(
        default_factory=list,
        description="UX and design advantages.",
        json_schema_extra={"examples": [["Familiar pattern reduces learning curve", "Clear visual hierarchy"]]},
    )
    drawbacks: list[str] = Field(
        default_factory=list,
        description="Trade-offs or risks.",
        json_schema_extra={"examples": [["Adds an extra screen to the flow", "Can feel repetitive for power users"]]},
    )
    effects: UIEffects = Field(
        default_factory=UIEffects,
        description="Structural and UX consequences of applying this pattern.",
    )
    evidence: list[EvidenceLink] = Field(
        default_factory=list,
        description="References to design guidelines, standards, or case studies.",
    )
    tags: list[str] = Field(
        default_factory=list,
        description="Keywords for AKB retrieval (matched against requirement tags and text).",
        json_schema_extra={"examples": [["auth", "login", "security"], ["checkout", "payment", "e-commerce"]]},
    )
    related_akb_ids: list[UIAKBId] = Field(
        default_factory=list,
        description="IDs of related UIAKB entries.",
    )
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
