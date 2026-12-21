"""Closed lists of screen purposes and UI component types."""

from enum import Enum

# -------------------------
# Enums
# -------------------------


class UIComponentType(str, Enum):
    """
    Catalogue of components that may appear in a generated wireframe.
    """

    navbar = "navbar"
    sidebar = "sidebar"
    footer = "footer"
    header = "header"
    container = "container"
    hero = "hero"
    card = "card"
    card_grid = "card_grid"
    list_view = "list_view"
    table = "table"
    text_block = "text_block"
    image = "image"
    gallery = "gallery"
    form = "form"
    input_field = "input_field"
    select = "select"
    checkbox = "checkbox"
    radio = "radio"
    button = "button"
    link = "link"
    icon_button = "icon_button"
    breadcrumb = "breadcrumb"
    tabs = "tabs"
    pagination = "pagination"
    menu = "menu"
    modal = "modal"
    toast = "toast"
    alert = "alert"
    chart = "chart"
    badge = "badge"
    avatar = "avatar"
    search_bar = "search_bar"
    logo = "logo"
    product_card = "product_card"
    cart_summary = "cart_summary"
    checkout_form = "checkout_form"
    order_summary = "order_summary"
    other = "other"


class ScreenPurpose(str, Enum):
    """
    High-level functional role assigned to an application screen.
    """

    home = "home"
    hub = "hub"
    auth = "auth"
    settings = "settings"
    profile = "profile"
    workspace = "workspace"
    process = "process"
    dashboard = "dashboard"
    search = "search"
    detail = "detail"
    form = "form"
    messaging = "messaging"
    other = "other"
