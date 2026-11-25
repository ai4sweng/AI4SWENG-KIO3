"""Tests for the navigation that follows from a skeleton without the LLM."""

from src.features.wireframe.services.navigation import NavigationModel
from tests.features.wireframe.factories import (
    Clinic,
    Shop,
    make_private_skeleton,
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


def test_an_undefined_actor_reaches_nothing():
    assert NavigationModel(make_shop_skeleton()).reachable_by("ACT-404") == set()
