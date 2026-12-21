"""Tests for the site map of a skeleton: its pages as people find them."""

from src.features.wireframe.domain_models.diagram import SiteMapDiagram, SiteMapPage
from src.features.wireframe.domain_models.wireframe import Actor, Section
from src.features.wireframe.services.diagram_rendering import render_png
from src.features.wireframe.services.diagram_site_map import build_site_map
from src.features.wireframe.structured_output import WireframeSkeletonSpec
from tests.features.wireframe.factories import (
    Clinic,
    Shop,
    make_architecture_screen,
    make_private_skeleton,
    make_shop_skeleton,
)


def every_page(diagram: SiteMapDiagram) -> list[SiteMapPage]:
    return [page for area in diagram.areas for page in (area.heading, *area.pages)]


def homes(diagram: SiteMapDiagram) -> list[str | None]:
    return [area.heading.screen_id for area in diagram.areas]


def under(diagram: SiteMapDiagram, page: str) -> list[str | None]:
    return [item.screen_id for item in every_page(diagram) if item.parent_id == page]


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
    locked = {page.screen_id for page in every_page(diagram) if page.locked}
    assert locked == {Shop.CHECKOUT, Shop.ACCOUNT, Shop.ORDERS}


def test_a_private_application_starts_where_each_actor_lands():
    diagram = build_site_map(make_private_skeleton())

    assert homes(diagram) == [Clinic.SCHEDULE]
    assert under(diagram, Clinic.SCHEDULE) == [Clinic.PATIENT]
    assert Clinic.SIGN_IN not in {page.screen_id for page in every_page(diagram)}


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

    templates = [page.screen_id for page in every_page(diagram) if page.template]
    assert templates == [Shop.PRODUCT]
    assert diagram.legend is not None
    assert "template" in diagram.legend.text


def test_a_page_no_area_reaches_hangs_from_the_page_that_opens_it():
    # The customer lands on the account after signing in, so the customer's area
    # starts there and never goes through the cart. The checkout, which only the
    # cart opens, still hangs from the cart instead of going under Other pages.
    skeleton = make_shop_skeleton()
    architecture = skeleton.information_architecture
    actors = [
        actor.model_copy(update={"after_sign_in_screen_id": Shop.ACCOUNT})
        if actor.id == Shop.CUSTOMER
        else actor
        for actor in architecture.actors
    ]

    diagram = build_site_map(
        skeleton.model_copy(
            update={
                "information_architecture": architecture.model_copy(
                    update={"actors": actors}
                )
            }
        )
    )

    assert under(diagram, Shop.CART) == [Shop.CHECKOUT]
    assert None not in homes(diagram)


def test_a_page_nothing_reaches_goes_under_other_pages():
    skeleton = make_shop_skeleton()
    lonely = make_architecture_screen(
        "SCR-009", "Lonely", "detail", Shop.CATALOG_SECTION, None
    )

    diagram = build_site_map(
        skeleton.model_copy(update={"screens": [*skeleton.screens, lonely]})
    )

    [others] = [area for area in diagram.areas if area.heading.screen_id is None]
    assert others.heading.name == "Other pages"
    assert [page.screen_id for page in others.pages] == ["SCR-009"]


def test_every_page_appears_once():
    diagram = build_site_map(make_shop_skeleton())

    pages = [page.screen_id for page in every_page(diagram)]

    assert len(pages) == len(set(pages))
    assert set(pages) == {screen.id for screen in make_shop_skeleton().screens}


def test_a_site_map_renders_the_same_png_every_time():
    first = render_png(build_site_map(make_shop_skeleton()))

    assert first.startswith(b"\x89PNG\r\n\x1a\n")
    assert render_png(build_site_map(make_shop_skeleton())) == first
