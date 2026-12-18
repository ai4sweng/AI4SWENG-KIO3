"""Tests for the site map of a skeleton: its pages as people find them."""

from src.features.wireframe.domain_models.flow_diagram import FlowDiagram, NodeStyle
from src.features.wireframe.domain_models.wireframe import Actor, Section
from src.features.wireframe.services.diagram_rendering import render_png
from src.features.wireframe.services.diagram_site_map import TEMPLATE, build_site_map
from src.features.wireframe.structured_output import WireframeSkeletonSpec
from tests.features.wireframe.factories import (
    Clinic,
    Shop,
    make_architecture_screen,
    make_private_skeleton,
    make_shop_skeleton,
)


def homes(diagram: FlowDiagram) -> list[str]:
    return [node.screen_id for node in diagram.nodes if node.style is NodeStyle.heading]


def under(diagram: FlowDiagram, page: str) -> list[str]:
    return [edge.to_node for edge in diagram.edges if edge.from_node == page]


def test_pages_hang_from_the_page_that_opens_them_and_menus_from_the_home():
    # The catalog opens the product; the header gives the cart and the account;
    # the cart leads to the checkout and the account's tabs to the orders.
    diagram = build_site_map(make_shop_skeleton())

    assert homes(diagram)[0] == Shop.CATALOG
    assert under(diagram, Shop.CATALOG) == [Shop.PRODUCT, Shop.CART, Shop.ACCOUNT]
    assert under(diagram, Shop.CART) == [Shop.CHECKOUT]
    assert under(diagram, Shop.ACCOUNT) == [Shop.ORDERS]


def test_nothing_hangs_from_signing_in_and_private_pages_have_a_lock():
    diagram = build_site_map(make_shop_skeleton())

    # A public shop lists its sign-in screen apart, with registration under it.
    assert homes(diagram) == [Shop.CATALOG, Shop.SIGN_IN]
    assert under(diagram, Shop.SIGN_IN) == [Shop.REGISTER]
    locked = {node.screen_id for node in diagram.nodes if node.locked}
    assert locked == {Shop.CHECKOUT, Shop.ACCOUNT, Shop.ORDERS}


def test_a_private_application_starts_where_each_actor_lands():
    diagram = build_site_map(make_private_skeleton())

    assert homes(diagram) == [Clinic.SCHEDULE]
    assert under(diagram, Clinic.SCHEDULE) == [Clinic.PATIENT]
    assert Clinic.SIGN_IN not in {node.screen_id for node in diagram.nodes}


def with_administrator(skeleton: WireframeSkeletonSpec) -> WireframeSkeletonSpec:
    """The shop with an administrator whose home links to the catalog, and a
    report only the administrator opens, linked from the orders."""
    architecture = skeleton.information_architecture
    administrator = Actor(
        id="ACT-3",
        name="Administrator",
        description="Runs the shop.",
        sign_in_screen_id=Shop.SIGN_IN,
        after_sign_in_screen_id="SCR-009",
    )
    report = make_architecture_screen(
        "SCR-010", "Sales report", "dashboard", "SEC-5", ["ACT-3"]
    )
    admin_home = make_architecture_screen(
        "SCR-009", "Admin home", "dashboard", "SEC-5", ["ACT-3"], ["SCR-010"]
    )
    orders = next(screen for screen in skeleton.screens if screen.id == Shop.ORDERS)
    screens = [
        orders.model_copy(
            update={"global_navigation": [*orders.global_navigation, "SCR-010"]}
        )
        if screen.id == Shop.ORDERS
        else screen
        for screen in skeleton.screens
    ]
    return skeleton.model_copy(
        update={
            "information_architecture": architecture.model_copy(
                update={
                    "actors": [*architecture.actors, administrator],
                    "sections": [
                        *architecture.sections,
                        Section(id="SEC-5", name="Admin", description="Back office."),
                    ],
                }
            ),
            "screens": [*screens, admin_home, report],
        }
    )


def test_a_page_goes_in_the_area_of_the_actor_that_opens_it():
    # The orders link to the report, but customers cannot open it: it hangs
    # from the administrator's home instead.
    diagram = build_site_map(with_administrator(make_shop_skeleton()))

    assert homes(diagram) == [Shop.CATALOG, "SCR-009", Shop.SIGN_IN]
    assert under(diagram, "SCR-009") == ["SCR-010"]
    assert "SCR-010" not in under(diagram, Shop.ORDERS)


def test_a_page_reached_once_per_item_is_a_template():
    skeleton = make_shop_skeleton()
    screens = [
        screen.model_copy(update={"route": "/products/{productId}"})
        if screen.id == Shop.PRODUCT
        else screen
        for screen in skeleton.screens
    ]

    diagram = build_site_map(skeleton.model_copy(update={"screens": screens}))

    templates = [node.screen_id for node in diagram.nodes if node.subtitle == TEMPLATE]
    assert templates == [Shop.PRODUCT]
    assert "template" in diagram.legend


def test_a_page_nothing_reaches_goes_under_other_pages():
    skeleton = make_shop_skeleton()
    lonely = make_architecture_screen(
        "SCR-009", "Lonely", "detail", Shop.CATALOG_SECTION, None
    )

    diagram = build_site_map(
        skeleton.model_copy(update={"screens": [*skeleton.screens, lonely]})
    )

    assert under(diagram, "Other pages") == ["SCR-009"]


def test_every_page_appears_once():
    diagram = build_site_map(make_shop_skeleton())

    pages = [node.screen_id for node in diagram.nodes]

    assert len(pages) == len(set(pages))
    assert set(pages) == {screen.id for screen in make_shop_skeleton().screens}


def test_a_site_map_renders_the_same_png_every_time():
    first = render_png(build_site_map(make_shop_skeleton()))

    assert first.startswith(b"\x89PNG\r\n\x1a\n")
    assert render_png(build_site_map(make_shop_skeleton())) == first
