"""Tests for the navigation that follows from a skeleton without the LLM."""

from src.features.wireframe.domain_models.derived_navigation import StepLink
from src.features.wireframe.services.navigation import (
    NavigationModel,
    derive_navigation,
    drop_redundant_flows,
)
from src.features.wireframe.services.prompting import render_derived_navigation
from tests.features.wireframe.factories import (
    Clinic,
    Shop,
    make_private_skeleton,
    make_redundant_flow,
    make_shop_skeleton,
)


def test_a_screen_links_to_its_flows_and_its_persistent_navigation():
    navigation = NavigationModel(make_shop_skeleton())

    # The product's flow leads to the cart, and its header to the catalog,
    # the cart and the account. The link to itself is left out.
    assert navigation.links(Shop.PRODUCT) == {Shop.CATALOG, Shop.CART, Shop.ACCOUNT}
    assert navigation.links(Shop.CART) == {Shop.CATALOG, Shop.ACCOUNT, Shop.CHECKOUT}
    assert navigation.links(Shop.ACCOUNT) == {Shop.CATALOG, Shop.CART, Shop.ORDERS}


def test_links_to_undefined_screens_are_left_out():
    skeleton = make_shop_skeleton()
    catalog = skeleton.screens[0].model_copy(
        update={"global_navigation": [Shop.CART, "SCR-404"]}
    )
    skeleton = skeleton.model_copy(update={"screens": [catalog, *skeleton.screens[1:]]})

    assert NavigationModel(skeleton).links(Shop.CATALOG) == {Shop.PRODUCT, Shop.CART}


def test_who_can_open_each_screen():
    navigation = NavigationModel(make_shop_skeleton())

    assert navigation.can_open(Shop.VISITOR, Shop.CART)
    assert not navigation.can_open(Shop.VISITOR, Shop.CHECKOUT)
    assert navigation.can_open(Shop.CUSTOMER, Shop.CHECKOUT)
    # Public screens open for everyone, signed in or not.
    assert navigation.can_open(Shop.VISITOR, Shop.REGISTER)
    assert navigation.can_open(Shop.CUSTOMER, Shop.REGISTER)


def test_a_public_screen_ignores_any_actor_it_lists():
    skeleton = make_shop_skeleton()
    catalog = skeleton.screens[0].model_copy(
        update={"allowed_actor_ids": [Shop.VISITOR]}
    )
    skeleton = skeleton.model_copy(update={"screens": [catalog, *skeleton.screens[1:]]})

    assert NavigationModel(skeleton).can_open(Shop.CUSTOMER, Shop.CATALOG)


def test_a_screen_that_requires_signing_in_names_its_sign_in_screen():
    navigation = NavigationModel(make_shop_skeleton())

    assert navigation.sign_in_screens_for(Shop.CHECKOUT) == {Shop.SIGN_IN}
    assert navigation.sign_in_screens_for(Shop.ORDERS) == {Shop.SIGN_IN}
    # Public and access screens need no sign-in.
    assert navigation.sign_in_screens_for(Shop.CATALOG) == set()
    assert navigation.sign_in_screens_for(Shop.SIGN_IN) == set()


def test_a_visitor_reaches_the_sign_in_screen_through_the_detours():
    navigation = NavigationModel(make_shop_skeleton())

    # The cart leads to the checkout and the header to the account, which
    # require signing in: the visitor ends up on the sign-in screen instead.
    assert navigation.reachable_by(Shop.VISITOR) == {
        Shop.CATALOG,
        Shop.PRODUCT,
        Shop.CART,
        Shop.SIGN_IN,
        Shop.REGISTER,
    }


def test_a_customer_reaches_every_screen():
    navigation = NavigationModel(make_shop_skeleton())

    assert navigation.reachable_by(Shop.CUSTOMER) == {
        screen.id for screen in make_shop_skeleton().screens
    }


def test_in_a_private_application_the_actor_starts_from_its_sign_in_screen():
    navigation = NavigationModel(make_private_skeleton())

    assert navigation.reachable_by(Clinic.DOCTOR) == {
        Clinic.SIGN_IN,
        Clinic.SCHEDULE,
        Clinic.PATIENT,
    }


def test_without_a_session_the_entry_leads_to_public_screens_and_sign_in():
    # The account in the header needs signing in, so it leads to the sign-in
    # screen, but neither the account nor the checkout opens.
    reached = NavigationModel(make_shop_skeleton()).reachable_without_session()

    assert {Shop.CATALOG, Shop.PRODUCT, Shop.CART, Shop.SIGN_IN} <= reached
    assert not reached & {Shop.CHECKOUT, Shop.ACCOUNT, Shop.ORDERS}


def test_how_a_journey_moves_from_one_step_to_the_next():
    navigation = NavigationModel(make_shop_skeleton())
    steps = [Shop.CATALOG, Shop.PRODUCT, Shop.CART, Shop.SIGN_IN, Shop.CHECKOUT]

    assert [navigation.step_link(steps, index) for index in range(1, 5)] == [
        StepLink.flow,
        StepLink.flow,
        StepLink.sign_in_detour,
        StepLink.signed_in,
    ]
    assert navigation.step_link([Shop.PRODUCT, Shop.CATALOG], 1) is (
        StepLink.global_navigation
    )
    assert navigation.step_link([Shop.ACCOUNT, Shop.ORDERS], 1) is (
        StepLink.section_navigation
    )
    assert navigation.step_link([Shop.CATALOG, Shop.REGISTER], 1) is None


def test_an_undefined_actor_reaches_nothing():
    assert NavigationModel(make_shop_skeleton()).reachable_by("ACT-404") == set()


# -------------------------
# Derived navigation
# -------------------------


def test_the_derived_navigation_groups_menus_and_detours():
    text = render_derived_navigation(make_shop_skeleton())

    assert text.splitlines() == [
        "## Entry",
        f"- Arriving at the application without asking for a particular screen "
        f"opens {Shop.CATALOG}.",
        "",
        "## Persistent navigation",
        f"- Header or main menu [{Shop.CATALOG}, {Shop.CART}, {Shop.ACCOUNT}] on: "
        f"{Shop.CATALOG}, {Shop.PRODUCT}, {Shop.CART}, {Shop.ACCOUNT}, {Shop.ORDERS}",
        f"- Header or main menu [{Shop.CATALOG}] on: {Shop.CHECKOUT}",
        f"- Section tabs [{Shop.ORDERS}] on: {Shop.ACCOUNT}",
        f"- Section tabs [{Shop.ACCOUNT}] on: {Shop.ORDERS}",
        "",
        "## Sign-in detours",
        f"- Without a session as {Shop.CUSTOMER} (Customer), requesting "
        f"{Shop.CHECKOUT}, {Shop.ACCOUNT}, {Shop.ORDERS} goes through "
        f"{Shop.SIGN_IN} and then on to the requested screen.",
        f"- Signing in on {Shop.SIGN_IN} as {Shop.CUSTOMER} (Customer) returns to "
        "the screen it was opened from, or to the entry screen when opened from "
        "none.",
    ]


def test_in_a_private_application_signing_in_leads_to_a_fixed_screen():
    text = render_derived_navigation(make_private_skeleton())

    assert f"opens {Clinic.SIGN_IN}." in text
    assert (
        f"- Signing in on {Clinic.SIGN_IN} as {Clinic.DOCTOR} (Doctor) leads to "
        f"{Clinic.SCHEDULE}."
    ) in text


def test_a_navigation_flow_along_the_header_is_dropped():
    skeleton = make_shop_skeleton()
    skeleton = skeleton.model_copy(
        update={"flows": [*skeleton.flows, make_redundant_flow()]}
    )

    assert drop_redundant_flows(skeleton).flows == make_shop_skeleton().flows


def test_other_flows_are_kept():
    # "Add to cart" is an action that lands on the cart, which the header also
    # links to; "Proceed to checkout" is navigation the header does not give.
    skeleton = make_shop_skeleton()
    flows = {flow.id: flow for flow in skeleton.flows}
    cart = next(screen for screen in skeleton.screens if screen.id == Shop.CART)

    assert (flows["FLOW-002"].trigger.value, flows["FLOW-002"].to_screen) == (
        "action",
        Shop.CART,
    )
    assert flows["FLOW-003"].from_screen == Shop.CART
    assert flows["FLOW-003"].to_screen not in cart.global_navigation
    assert drop_redundant_flows(skeleton) == skeleton


def test_the_derived_navigation_states_what_moving_through_the_shop_finds():
    navigation = derive_navigation(make_shop_skeleton())

    # Screens come in skeleton order.
    assert navigation.reachable_without_sign_in == [
        Shop.CATALOG,
        Shop.PRODUCT,
        Shop.CART,
        Shop.SIGN_IN,
        Shop.REGISTER,
    ]
    screens = {screen.id: screen for screen in navigation.screens}
    assert screens[Shop.CART].links == [Shop.CATALOG, Shop.CHECKOUT, Shop.ACCOUNT]
    assert screens[Shop.CART].sign_in_via == []
    assert screens[Shop.CHECKOUT].sign_in_via == [Shop.SIGN_IN]
    reachable = {actor.id: actor.reachable for actor in navigation.actors}
    assert Shop.CHECKOUT not in reachable[Shop.VISITOR]
    assert Shop.CHECKOUT in reachable[Shop.CUSTOMER]


def test_each_journey_step_says_how_the_actor_gets_there():
    navigation = derive_navigation(make_shop_skeleton())

    purchase = navigation.journeys[0]
    assert [(step.screen_id, step.link) for step in purchase.steps] == [
        (Shop.CATALOG, None),
        (Shop.PRODUCT, StepLink.flow),
        (Shop.CART, StepLink.flow),
        (Shop.SIGN_IN, StepLink.sign_in_detour),
        (Shop.CHECKOUT, StepLink.signed_in),
    ]
