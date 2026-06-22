"""
wireframe_types.py
──────────────────
All ID patterns, Annotated ID types, and Enum definitions for the
WirePlanner metamodel.  This is the single source of truth for type
identifiers — import from here, never redefine elsewhere.
"""

from enum import Enum

# ─── Enums ────────────────────────────────────────────────────────────────────

class UIComponentType(str, Enum): # Se usa en metamodel también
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

class ScreenPurpose(str, Enum): # Se usa en metamodel también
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