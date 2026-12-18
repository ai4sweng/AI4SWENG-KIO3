"""Tests for the task flow diagram of a user journey."""

from src.features.wireframe.domain_models.wireframe import UserJourney
from src.features.wireframe.services.diagram_journey import build_journey_diagram
from src.features.wireframe.services.diagram_rendering import render_png
from src.features.wireframe.structured_output import WireframeSkeletonSpec
from tests.features.wireframe.factories import Shop, journey_steps, make_shop_skeleton


def journey(skeleton: WireframeSkeletonSpec, journey_id: str) -> UserJourney:
    return next(
        journey
        for journey in skeleton.information_architecture.journeys
        if journey.id == journey_id
    )


def with_steps(
    skeleton: WireframeSkeletonSpec,
    journey_id: str,
    *screens: str,
    optional: tuple[str, ...] = (),
) -> WireframeSkeletonSpec:
    architecture = skeleton.information_architecture
    journeys = [
        journey.model_copy(update={"steps": journey_steps(*screens, optional=optional)})
        if journey.id == journey_id
        else journey
        for journey in architecture.journeys
    ]
    return skeleton.model_copy(
        update={
            "information_architecture": architecture.model_copy(
                update={"journeys": journeys}
            )
        }
    )


def connectors(skeleton: WireframeSkeletonSpec, journey_id: str) -> list[tuple]:
    diagram = build_journey_diagram(skeleton, journey(skeleton, journey_id))
    return [
        (edge.from_node, edge.to_node, edge.kind.value, edge.label)
        for edge in diagram.edges
    ]


def test_each_step_is_a_card_in_one_row_in_order():
    skeleton = make_shop_skeleton()

    diagram = build_journey_diagram(skeleton, journey(skeleton, "JRN-1"))

    assert [node.screen_id for node in diagram.nodes] == [
        Shop.CATALOG,
        Shop.PRODUCT,
        Shop.CART,
        Shop.SIGN_IN,
        Shop.CHECKOUT,
    ]
    lefts = [node.bounds.x for node in diagram.nodes]
    assert lefts == sorted(lefts)
    assert len({node.bounds.y for node in diagram.nodes}) == 1
    assert diagram.app_name == "Buy a product · Customer · story 1"


def test_each_connector_says_how_the_journey_moves_on():
    # The catalog and the product lead on by flows; the checkout needs signing
    # in, and signing in continues to the checkout that was requested.
    assert connectors(make_shop_skeleton(), "JRN-1") == [
        (Shop.CATALOG, Shop.PRODUCT, "flow", "Open product"),
        (Shop.PRODUCT, Shop.CART, "flow", "Add to cart"),
        (Shop.CART, Shop.SIGN_IN, "sign_in", "Sign in required"),
        (Shop.SIGN_IN, Shop.CHECKOUT, "sign_in", "Signed in"),
    ]


def test_persistent_navigation_is_named_after_what_gives_it():
    # The account's tabs lead to the orders, and the header back to the catalog.
    skeleton = with_steps(
        make_shop_skeleton(),
        "JRN-2",
        Shop.CATALOG,
        Shop.SIGN_IN,
        Shop.ACCOUNT,
        Shop.ORDERS,
        Shop.CATALOG,
    )

    assert connectors(skeleton, "JRN-2")[2:] == [
        (Shop.ACCOUNT, Shop.ORDERS, "navigation", "Tab"),
        (Shop.ORDERS, Shop.CATALOG, "navigation", "Menu"),
    ]


def test_an_optional_step_is_dashed_and_an_arc_goes_past_it():
    skeleton = with_steps(
        make_shop_skeleton(),
        "JRN-1",
        Shop.CATALOG,
        Shop.PRODUCT,
        Shop.CART,
        Shop.SIGN_IN,
        Shop.CHECKOUT,
        optional=(Shop.PRODUCT,),
    )

    diagram = build_journey_diagram(skeleton, journey(skeleton, "JRN-1"))

    assert [node.optional for node in diagram.nodes] == [
        False,
        True,
        False,
        False,
        False,
    ]
    [arc] = [edge for edge in diagram.edges if edge.kind.value == "bypass"]
    # Without the product, the header takes the customer to the cart.
    assert (arc.from_node, arc.to_node, arc.label) == (Shop.CATALOG, Shop.CART, "Menu")
    assert arc.waypoints[1].y < diagram.nodes[0].bounds.y


def test_a_missing_link_is_drawn_as_broken():
    skeleton = with_steps(make_shop_skeleton(), "JRN-2", Shop.CATALOG, Shop.REGISTER)

    assert connectors(skeleton, "JRN-2") == [
        (Shop.CATALOG, Shop.REGISTER, "broken", "No link")
    ]


def test_a_journey_diagram_renders_the_same_png_every_time():
    skeleton = make_shop_skeleton()
    diagram = build_journey_diagram(skeleton, journey(skeleton, "JRN-1"))

    first = render_png(diagram)

    assert first.startswith(b"\x89PNG\r\n\x1a\n")
    assert (
        render_png(build_journey_diagram(skeleton, journey(skeleton, "JRN-1"))) == first
    )


def test_cards_and_gaps_grow_so_that_long_names_and_labels_are_not_shortened():
    skeleton = make_shop_skeleton()
    long_name = "Product detail with photos and price"
    screens = [
        screen.model_copy(update={"name": long_name})
        if screen.id == Shop.PRODUCT
        else screen
        for screen in skeleton.screens
    ]
    long_label = "Open the product to see its photos and stock"
    flows = [
        flow.model_copy(update={"trigger_label": long_label})
        if flow.id == "FLOW-001"
        else flow
        for flow in skeleton.flows
    ]
    skeleton = skeleton.model_copy(update={"screens": screens, "flows": flows})

    diagram = build_journey_diagram(skeleton, journey(skeleton, "JRN-1"))

    assert diagram.nodes[1].title == long_name
    assert diagram.edges[0].label == long_label
