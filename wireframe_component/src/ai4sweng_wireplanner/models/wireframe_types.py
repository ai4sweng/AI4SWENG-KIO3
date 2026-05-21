"""
wireframe_types.py
──────────────────
All ID patterns, Annotated ID types, and Enum definitions for the
WirePlanner metamodel.  This is the single source of truth for type
identifiers — import from here, never redefine elsewhere.
"""
import re
from enum import Enum
from typing import Annotated

from pydantic import Field

# ─── ID Patterns ──────────────────────────────────────────────────────────────
# Convention: PREFIX-[OPTIONAL_SEGMENT-]NUMBER
# OPTIONAL_SEGMENT: 1-20 uppercase alphanumeric chars / hyphens
# NUMBER: 1 or more digits
#
# Examples:
#   SCR-001          SCR-AUTH-01
#   CMP-001          CMP-NAV-001
#   FLOW-001         FLOW-AUTH-01
#   WTRACE-001
#   REQ-001          REQ-AUTH-01
#   UIAKB-001        UIAKB-NAV-01

SCR_ID_PATTERN    = r"^SCR-([A-Z0-9-]{1,20}-)?[0-9]{1,}$"
CMP_ID_PATTERN    = r"^CMP-([A-Z0-9-]{1,20}-)?[0-9]{1,}$"
FLOW_ID_PATTERN   = r"^FLOW-([A-Z0-9-]{1,20}-)?[0-9]{1,}$"
WTRACE_ID_PATTERN = r"^WTRACE-([A-Z0-9-]{1,20}-)?[0-9]{1,}$"
REQ_ID_PATTERN    = r"^REQ-([A-Z0-9-]{1,20}-)?[0-9]{1,}$"
UIAKB_ID_PATTERN  = r"^UIAKB-([A-Z0-9-]{1,20}-)?[0-9]{1,}$"

# Compiled versions used by validation module
ELEMENT_ID_PATTERNS: dict[str, re.Pattern] = {
    "screen":     re.compile(SCR_ID_PATTERN),
    "component":  re.compile(CMP_ID_PATTERN),
    "flow":       re.compile(FLOW_ID_PATTERN),
    "trace":      re.compile(WTRACE_ID_PATTERN),
    "requirement":re.compile(REQ_ID_PATTERN),
    "uiakb":      re.compile(UIAKB_ID_PATTERN),
}

# ─── Annotated ID Types ───────────────────────────────────────────────────────

ScreenId = Annotated[
    str,
    Field(
        pattern=SCR_ID_PATTERN,
        description="Unique screen identifier, e.g. 'SCR-001' or 'SCR-AUTH-01'.",
        json_schema_extra={"examples": ["SCR-001", "SCR-AUTH-01"]},
    ),
]

ComponentId = Annotated[
    str,
    Field(
        pattern=CMP_ID_PATTERN,
        description="Unique UI component identifier, e.g. 'CMP-001'.",
        json_schema_extra={"examples": ["CMP-001", "CMP-NAV-001"]},
    ),
]

FlowId = Annotated[
    str,
    Field(
        pattern=FLOW_ID_PATTERN,
        description="Unique navigation flow identifier, e.g. 'FLOW-001'.",
        json_schema_extra={"examples": ["FLOW-001", "FLOW-AUTH-01"]},
    ),
]

WireframeTraceId = Annotated[
    str,
    Field(
        pattern=WTRACE_ID_PATTERN,
        description="Unique trace link identifier, e.g. 'WTRACE-001'.",
        json_schema_extra={"examples": ["WTRACE-001"]},
    ),
]

RequirementId = Annotated[
    str,
    Field(
        pattern=REQ_ID_PATTERN,
        description="Unique requirement identifier, e.g. 'REQ-001'.",
        json_schema_extra={"examples": ["REQ-001", "REQ-AUTH-01"]},
    ),
]

UIAKBId = Annotated[
    str,
    Field(
        pattern=UIAKB_ID_PATTERN,
        description="Unique UI knowledge base entry identifier.",
        json_schema_extra={"examples": ["UIAKB-001", "UIAKB-NAV-01"]},
    ),
]


# ─── Enums ────────────────────────────────────────────────────────────────────

class UIComponentType(str, Enum):
    """
    Catalogue of recognised UI component types.
    Drives both the LLM prompt constraints and the SVG renderer's
    visual style map.

    Values mirror common design-system primitives so the LLM can
    produce consistent, renderer-friendly output without having to
    invent its own names.
    """
    # ── Structure / Layout ───────────────────────────────────────────────────
    navbar       = "navbar"        # top navigation bar
    sidebar      = "sidebar"       # lateral navigation panel
    footer       = "footer"        # bottom site-wide bar
    header       = "header"        # page-level heading area
    container    = "container"     # generic layout wrapper / section

    # ── Content Blocks ────────────────────────────────────────────────────────
    hero         = "hero"          # large banner / splash area
    card         = "card"          # info card
    card_grid    = "card_grid"     # grid of repeatable cards
    list_view    = "list_view"     # vertical list of items
    table        = "table"         # tabular data display
    text_block   = "text_block"    # paragraph / rich text area
    image        = "image"         # single image or illustration
    gallery      = "gallery"       # image carousel / grid gallery

    # ── Forms & Inputs ────────────────────────────────────────────────────────
    form         = "form"          # form container
    input_field  = "input_field"   # text / number / date input
    select       = "select"        # dropdown selector
    checkbox     = "checkbox"      # boolean checkbox
    radio        = "radio"         # radio button group

    # ── Actions ───────────────────────────────────────────────────────────────
    button       = "button"        # primary / secondary CTA button
    link         = "link"          # text hyperlink
    icon_button  = "icon_button"   # icon-only clickable element

    # ── Navigation Helpers ────────────────────────────────────────────────────
    breadcrumb   = "breadcrumb"    # hierarchical path indicator
    tabs         = "tabs"          # tabbed panel switcher
    pagination   = "pagination"    # page navigation controls
    menu         = "menu"          # dropdown / hamburger menu

    # ── Feedback / Overlay ────────────────────────────────────────────────────
    modal        = "modal"         # dialog / lightbox overlay
    toast        = "toast"         # transient notification
    alert        = "alert"         # inline status message

    # ── Data Display ──────────────────────────────────────────────────────────
    chart        = "chart"         # bar / line / pie chart
    badge        = "badge"         # small status or count indicator
    avatar       = "avatar"        # user profile picture / initials

    # ── Search ────────────────────────────────────────────────────────────────
    search_bar   = "search_bar"    # search input with trigger

    # ── Branding ─────────────────────────────────────────────────────────────
    logo         = "logo"          # brand logotype or icon

    # ── E-commerce / Domain-specific ─────────────────────────────────────────
    product_card    = "product_card"     # product tile with image, name, price
    cart_summary    = "cart_summary"     # mini cart or order summary widget
    checkout_form   = "checkout_form"    # multi-step checkout form
    order_summary   = "order_summary"    # final order review panel

    # ── Fallback ─────────────────────────────────────────────────────────────
    other        = "other"         # any component not covered above


class ScreenPurpose(str, Enum):
    """
    High-level functional role of a screen.
    Used for validation (e.g., ensuring auth flows have an entry point)
    and for AKB retrieval hints.
    """
    landing      = "landing"       # public entry / marketing page
    auth         = "auth"          # login, register, forgot-password
    dashboard    = "dashboard"     # overview / home after login
    listing      = "listing"       # list of items (search results, catalog)
    detail       = "detail"        # single item detail view
    form         = "form"          # data entry / wizard step
    confirmation = "confirmation"  # success / error feedback screen
    settings     = "settings"      # user or system configuration
    profile      = "profile"       # user profile display / edit
    checkout     = "checkout"      # purchase / payment flow
    error        = "error"         # 404, 500 or access denied page
    other        = "other"


class FlowTrigger(str, Enum):
    """
    The user interaction type that triggers a NavigationFlow.

    Used by the renderer to style arrows (dashed for auto_redirect /
    back_navigation) and by the validation module to detect nonsensical
    trigger assignments.
    """
    button_click    = "button_click"     # user clicks a button or CTA
    form_submit     = "form_submit"      # user submits a form
    link_click      = "link_click"       # user clicks a text hyperlink
    card_click      = "card_click"       # user clicks a card or list item
    icon_click      = "icon_click"       # user clicks an icon button
    auto_redirect   = "auto_redirect"    # system redirects automatically
    page_load       = "page_load"        # navigation on initial page load
    back_navigation = "back_navigation"  # user navigates back


class WireframeTraceRelation(str, Enum):
    """The type of relationship between a requirement and a wireframe screen."""
    satisfies    = "satisfies"
    motivates    = "motivates"
    constrains   = "constrains"
    derived_from = "derived_from"


class UIAKBItemType(str, Enum):
    """Categories of UI/UX knowledge base entries."""
    ui_pattern          = "ui_pattern"
    navigation_pattern  = "navigation_pattern"
    ux_guideline        = "ux_guideline"
    accessibility       = "accessibility"
    layout_pattern      = "layout_pattern"
    anti_pattern        = "anti_pattern"
    interaction_pattern = "interaction_pattern"


class RequirementType(str, Enum):
    """Categorization of requirements (reused from ArchPlanner)."""
    functional     = "functional"
    non_functional = "non_functional"
    constraint     = "constraint"
    assumption     = "assumption"


class RequirementPriority(str, Enum):
    """MoSCoW prioritization."""
    must   = "must"
    should = "should"
    could  = "could"
    want   = "want"