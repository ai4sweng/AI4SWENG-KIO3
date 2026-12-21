"""Entries of the UI knowledge base: patterns, guidelines and anti-patterns."""

from datetime import datetime, timezone
from enum import Enum
from typing import Annotated

from pydantic import Field

from src.features.wireframe.domain_models.common import (
    VERSION_PATTERN,
    EvidenceLink,
    StrictModel,
)
from src.features.wireframe.domain_models.ui_types import (
    ScreenPurpose,
    UIComponentType,
)

# -------------------------
# Patterns
# -------------------------

UIKB_ID_PATTERN = r"^UIKB-([A-Z0-9-]{1,20}-)?[0-9]{1,}$"

# -------------------------
# ID / Ref Types
# -------------------------

UIKBId = Annotated[
    str,
    Field(
        pattern=UIKB_ID_PATTERN,
        description="Unique UI knowledge-base entry identifier.",
    ),
]

# -------------------------
# Enums
# -------------------------


class UIKBItemType(str, Enum):
    """
    Category of UI/UX knowledge recorded in an UIKB entry.
    """

    ui_pattern = "ui_pattern"
    navigation_pattern = "navigation_pattern"
    ux_guideline = "ux_guideline"
    accessibility = "accessibility"
    layout_pattern = "layout_pattern"
    anti_pattern = "anti_pattern"
    interaction_pattern = "interaction_pattern"


# -------------------------
# Sub-models
# -------------------------


class UIApplicability(StrictModel):
    """
    Conditions that determine whether a UI pattern is appropriate.
    """

    preconditions: list[str] = Field(
        default_factory=list,
        description="Conditions required for the pattern to apply.",
    )
    when_not_to_use: list[str] = Field(
        default_factory=list,
        description="Scenarios in which the pattern is inappropriate.",
    )
    requires: list[str] = Field(
        default_factory=list,
        description="Related patterns or capabilities required by this pattern.",
    )
    conflicts_with: list[str] = Field(
        default_factory=list,
        description="Patterns that should not be combined with this pattern.",
    )


class SuggestedScreen(StrictModel):
    """
    Screen shape suggested by an UIKB pattern.
    """

    name_hint: str = Field(default="", description="Suggested screen name.")
    purpose: ScreenPurpose = Field(description="Functional purpose of the screen.")
    suggested_components: list[UIComponentType] = Field(
        default_factory=list,
        description="Components commonly used by this screen.",
    )
    notes: str = Field(default="", description="Optional design guidance.")


class UIProfile(StrictModel):
    """
    Optional legacy grouping for structural characteristics of a pattern.
    """

    suggested_screens: list[SuggestedScreen] = Field(default_factory=list)
    suggested_component_types: list[UIComponentType] = Field(default_factory=list)
    typical_flows: list[str] = Field(default_factory=list)


class UIEffects(StrictModel):
    """
    Structural, navigation, and UX effects of applying a pattern.

    The static UIKB currently stores screen and flow suggestions in this object.
    The additional legacy fields remain supported so existing knowledge entries
    can be read without transformation.
    """

    suggested_screens: list[SuggestedScreen] = Field(
        default_factory=list,
        description="Screens commonly introduced by this pattern.",
    )
    suggested_component_types: list[UIComponentType] = Field(
        default_factory=list,
        description="Components commonly introduced by this pattern.",
    )
    typical_flows: list[str] = Field(
        default_factory=list,
        description="Typical navigation flows expressed in natural language.",
    )
    ux_impacts: list[str] = Field(
        default_factory=list,
        description="UX qualities affected by the pattern.",
    )
    structural_effects: list[str] = Field(
        default_factory=list,
        description="Additional structural effects of the pattern.",
    )
    ux_effects: list[str] = Field(
        default_factory=list,
        description="Legacy field for UX effects.",
    )
    flow_effects: list[str] = Field(
        default_factory=list,
        description="Legacy field for flow effects.",
    )


# -------------------------
# Main Model
# -------------------------


class UIKBEntry(StrictModel):
    """
    One UI pattern or guideline loaded from the feature-local UI knowledge base.
    """

    id: UIKBId
    name: Annotated[str, Field(min_length=1, description="Pattern or guideline name.")]
    type: UIKBItemType
    version: Annotated[
        str,
        Field(pattern=VERSION_PATTERN, default="1.0", description="Entry version."),
    ]
    description: Annotated[
        str, Field(min_length=1, description="Detailed explanation of the pattern.")
    ]
    applicability: UIApplicability = Field(default_factory=UIApplicability)
    profile: UIProfile = Field(default_factory=UIProfile)
    benefits: list[str] = Field(
        default_factory=list,
        description="Benefits of applying the pattern.",
    )
    drawbacks: list[str] = Field(
        default_factory=list,
        description="Trade-offs associated with the pattern.",
    )
    effects: UIEffects = Field(default_factory=UIEffects)
    evidence: list[EvidenceLink] = Field(
        default_factory=list,
        description="Sources supporting the pattern.",
    )
    tags: list[str] = Field(
        default_factory=list,
        description="Keywords used to retrieve this pattern.",
    )
    related_uikb_ids: list[UIKBId] = Field(
        default_factory=list,
        description="Identifiers of related UI knowledge-base entries.",
    )
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
