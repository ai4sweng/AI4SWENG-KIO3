"""Tests for the validation rules of the information architecture."""

from collections.abc import Sequence

from src.features.wireframe.domain_models.requirements import FormalRequirement
from src.features.wireframe.domain_models.user_stories import FormalUserStory
from src.features.wireframe.domain_models.validation import WireframeValidationIssue
from src.features.wireframe.domain_models.wireframe import (
    Actor,
    NavigationFlowBase,
    Section,
    TraceInputRef,
    UIScreenBase,
    UserJourney,
    WireframeTraceLink,
)
from src.features.wireframe.services.integrity_validation import (
    validate_skeleton_integrity,
)
from src.features.wireframe.structured_output import WireframeSkeletonSpec
from tests.features.wireframe.factories import (
    REQUIREMENT_REF,
    Clinic,
    Shop,
    journey_steps,
    make_architecture_screen,
    make_private_skeleton,
    make_shop_skeleton,
)

# -------------------------
# Helpers
# -------------------------


def validate(
    skeleton: WireframeSkeletonSpec, story_ids: Sequence[str] = ("1", "2")
) -> list[WireframeValidationIssue]:
    requirements = [
        FormalRequirement(
            ref=REQUIREMENT_REF, title="Shop", description="A test requirement."
        )
    ]
    user_stories = [
        FormalUserStory(id=story_id, text="A test user story.")
        for story_id in story_ids
    ]
    return validate_skeleton_integrity(skeleton, requirements, user_stories)


def codes(issues: Sequence[WireframeValidationIssue]) -> set[str]:
    return {issue.code for issue in issues}


def only(
    issues: Sequence[WireframeValidationIssue], code: str
) -> list[WireframeValidationIssue]:
    return [issue for issue in issues if issue.code == code]


def change_screen(
    skeleton: WireframeSkeletonSpec, screen_id: str, **changes
) -> WireframeSkeletonSpec:
    screens = [
        screen.model_copy(update=changes) if screen.id == screen_id else screen
        for screen in skeleton.screens
    ]
    return skeleton.model_copy(update={"screens": screens})


def change_architecture(skeleton: WireframeSkeletonSpec, **changes):
    architecture = skeleton.information_architecture.model_copy(update=changes)
    return skeleton.model_copy(update={"information_architecture": architecture})


def change_actor(
    skeleton: WireframeSkeletonSpec, actor_id: str, **changes
) -> WireframeSkeletonSpec:
    actors = [
        actor.model_copy(update=changes) if actor.id == actor_id else actor
        for actor in skeleton.information_architecture.actors
    ]
    return change_architecture(skeleton, actors=actors)


def change_journey(
    skeleton: WireframeSkeletonSpec,
    journey_id: str,
    *,
    steps: Sequence[str] | None = None,
    optional: tuple[str, ...] = (),
    **changes,
) -> WireframeSkeletonSpec:
    """Change one journey; its steps are given as screens, ``optional`` the optional ones."""
    if steps is not None:
        changes["steps"] = journey_steps(*steps, optional=optional)
    journeys = [
        journey.model_copy(update=changes) if journey.id == journey_id else journey
        for journey in skeleton.information_architecture.journeys
    ]
    return change_architecture(skeleton, journeys=journeys)


def add_screens(
    skeleton: WireframeSkeletonSpec,
    screens: Sequence[UIScreenBase],
    flows: Sequence[NavigationFlowBase] = (),
) -> WireframeSkeletonSpec:
    """Add screens traced to the requirement, so they raise no untraced warning."""
    traces = [
        WireframeTraceLink(
            id=f"WTRACE-{100 + index}",
            from_input=[
                TraceInputRef(
                    id=REQUIREMENT_REF, input_type="requirement", relation="satisfies"
                )
            ],
            to_screen=screen.id,
        )
        for index, screen in enumerate(screens)
    ]
    return skeleton.model_copy(
        update={
            "screens": [*skeleton.screens, *screens],
            "flows": [*skeleton.flows, *flows],
            "trace_links": [*skeleton.trace_links, *traces],
        }
    )


def navigation_flow(flow_id: str, source: str, target: str) -> NavigationFlowBase:
    return NavigationFlowBase(
        id=flow_id,
        from_screen=source,
        to_screen=target,
        trigger="navigation",
        trigger_label="Go",
    )


# -------------------------
# Valid skeletons
# -------------------------


def test_the_shop_has_no_issues():
    assert validate(make_shop_skeleton()) == []


def test_the_private_application_has_no_issues():
    assert validate(make_private_skeleton(), story_ids=[Clinic.SCHEDULE_STORY]) == []


def test_repeated_actor_section_and_journey_ids_are_duplicates():
    skeleton = make_shop_skeleton()
    architecture = skeleton.information_architecture
    skeleton = change_architecture(
        skeleton,
        actors=[*architecture.actors, architecture.actors[0]],
        sections=[*architecture.sections, architecture.sections[0]],
        journeys=[*architecture.journeys, architecture.journeys[0]],
    )

    duplicates = only(validate(skeleton), "duplicate_id")

    assert {(issue.entity_type, issue.entity_id) for issue in duplicates} == {
        ("actor", Shop.VISITOR),
        ("section", Shop.CATALOG_SECTION),
        ("journey", "JRN-1"),
    }


# -------------------------
# Sections
# -------------------------


def test_a_screen_in_an_undefined_section_is_an_error():
    skeleton = change_screen(make_shop_skeleton(), Shop.CART, section_id="SEC-404")

    [issue] = validate(skeleton)

    assert (issue.code, issue.severity, issue.entity_id) == (
        "unknown_section",
        "error",
        Shop.CART,
    )


def test_a_section_without_screens_is_a_warning():
    skeleton = make_shop_skeleton()
    empty = Section(id="SEC-9", name="Help", description="Nothing yet.")
    skeleton = change_architecture(
        skeleton, sections=[*skeleton.information_architecture.sections, empty]
    )

    [issue] = validate(skeleton)

    assert (issue.code, issue.severity, issue.entity_id) == (
        "empty_section",
        "warning",
        "SEC-9",
    )


# -------------------------
# Actors and access
# -------------------------


def test_undefined_actors_are_reported_on_screens_and_journeys():
    skeleton = change_screen(
        make_shop_skeleton(), Shop.ORDERS, allowed_actor_ids=[Shop.CUSTOMER, "ACT-9"]
    )
    skeleton = change_journey(skeleton, "JRN-2", actor_id="ACT-9")

    unknown = only(validate(skeleton), "unknown_actor")

    assert {(issue.entity_type, issue.entity_id) for issue in unknown} == {
        ("screen", Shop.ORDERS),
        ("journey", "JRN-2"),
    }


def test_a_private_screen_must_allow_some_actor():
    skeleton = change_screen(make_shop_skeleton(), Shop.ORDERS, allowed_actor_ids=[])

    # Nobody can open the orders any more, so the screen is also unreachable
    # and the journey through it is not allowed.
    issues = validate(skeleton)
    [issue] = only(issues, "missing_allowed_actors")

    assert codes(issues) == {
        "missing_allowed_actors",
        "unreachable_screen",
        "journey_step_not_allowed",
    }

    assert (issue.code, issue.severity, issue.entity_id) == (
        "missing_allowed_actors",
        "error",
        Shop.ORDERS,
    )


def test_access_screens_must_be_public():
    # A sign-in screen that required signing in could never be opened.
    skeleton = change_screen(
        make_private_skeleton(),
        Clinic.SIGN_IN,
        is_public=False,
        allowed_actor_ids=[Clinic.DOCTOR],
    )

    issues = validate(skeleton, story_ids=[Clinic.SCHEDULE_STORY])

    # It is also the entry of this private application, which must be public.
    assert codes(issues) == {"access_screen_not_public", "entry_not_public"}


def test_an_actor_without_an_account_cannot_be_allowed_on_a_private_screen():
    skeleton = change_screen(
        make_shop_skeleton(),
        Shop.CHECKOUT,
        allowed_actor_ids=[Shop.VISITOR, Shop.CUSTOMER],
    )

    [issue] = validate(skeleton)

    assert (issue.code, issue.entity_id) == (
        "actor_without_account_on_private_screen",
        Shop.CHECKOUT,
    )
    assert f"'{Shop.VISITOR}', who has no account" in issue.message


def test_a_public_screen_that_lists_actors_is_a_warning():
    skeleton = change_screen(
        make_shop_skeleton(), Shop.CATALOG, allowed_actor_ids=[Shop.VISITOR]
    )

    [issue] = validate(skeleton)

    assert (issue.code, issue.severity, issue.entity_id) == (
        "public_screen_lists_actors",
        "warning",
        Shop.CATALOG,
    )


def test_the_application_needs_an_entry_screen():
    undefined = change_architecture(make_shop_skeleton(), entry_screen_id="SCR-404")
    missing = change_architecture(make_shop_skeleton(), entry_screen_id=None)

    [undefined_issue] = only(validate(undefined), "unknown_entry_screen")
    [missing_issue] = only(validate(missing), "unknown_entry_screen")

    assert "undefined screen 'SCR-404'" in undefined_issue.message
    assert missing_issue.message == "The application has no entry screen."


def test_the_entry_screen_must_be_public():
    # Whoever arrives has not signed in yet.
    skeleton = change_architecture(make_shop_skeleton(), entry_screen_id=Shop.CHECKOUT)

    [issue] = only(validate(skeleton), "entry_not_public")

    assert issue.entity_id == Shop.CHECKOUT


def test_entering_through_the_sign_in_screen_needs_somewhere_to_go():
    # Arriving at a private application leads straight to its sign-in screen,
    # so the doctor has no screen to return to after signing in.
    skeleton = change_actor(
        make_private_skeleton(), Clinic.DOCTOR, after_sign_in_screen_id=None
    )

    issues = validate(skeleton, story_ids=[Clinic.SCHEDULE_STORY])

    # Nothing leads to the schedule any more, so it is unreachable as well.
    assert codes(issues) == {"missing_after_sign_in_screen", "unreachable_screen"}


def test_the_screen_after_signing_in_must_be_one_to_work_on():
    undefined = change_actor(
        make_shop_skeleton(), Shop.CUSTOMER, after_sign_in_screen_id="SCR-404"
    )
    access = change_actor(
        make_shop_skeleton(), Shop.CUSTOMER, after_sign_in_screen_id=Shop.REGISTER
    )
    no_account = change_actor(
        make_shop_skeleton(), Shop.VISITOR, after_sign_in_screen_id=Shop.CATALOG
    )

    messages = [
        issue.message
        for skeleton in (undefined, access, no_account)
        for issue in only(validate(skeleton), "invalid_after_sign_in_screen")
    ]

    assert messages == [
        f"Actor '{Shop.CUSTOMER}' goes to 'SCR-404' after signing in, an undefined "
        "screen.",
        f"Actor '{Shop.CUSTOMER}' goes to '{Shop.REGISTER}' after signing in, an "
        "access screen.",
        f"Actor '{Shop.VISITOR}' goes to '{Shop.CATALOG}' after signing in, but it "
        "has no account to sign in with.",
    ]


def test_a_sign_in_screen_must_exist_and_be_an_access_screen():
    undefined = change_actor(
        make_shop_skeleton(), Shop.CUSTOMER, sign_in_screen_id="SCR-404"
    )
    not_access = change_actor(
        make_shop_skeleton(), Shop.CUSTOMER, sign_in_screen_id=Shop.ACCOUNT
    )

    [undefined_issue] = only(validate(undefined), "invalid_sign_in_screen")
    [not_access_issue] = only(validate(not_access), "invalid_sign_in_screen")

    assert "an undefined screen" in undefined_issue.message
    assert "'profile', not 'auth'" in not_access_issue.message


# -------------------------
# Navigation
# -------------------------


def test_persistent_navigation_must_point_to_defined_screens():
    skeleton = change_screen(
        make_shop_skeleton(), Shop.ORDERS, section_navigation=[Shop.ACCOUNT, "SCR-404"]
    )

    [issue] = validate(skeleton)

    assert issue.code == "unknown_navigation_target"
    assert "field 'section_navigation'" in issue.message


def test_section_navigation_stays_within_its_section():
    skeleton = change_screen(
        make_shop_skeleton(), Shop.ACCOUNT, section_navigation=[Shop.ORDERS, Shop.CART]
    )

    [issue] = validate(skeleton)

    assert (issue.code, issue.entity_id) == (
        "section_navigation_outside_section",
        Shop.ACCOUNT,
    )


def test_a_screen_only_linked_from_another_actors_screens_is_unreachable():
    # The orders screen links to an administration report, but the
    # administrator never gets there from where signing in takes it.
    skeleton = make_shop_skeleton()
    administrator = Actor(
        id="ACT-3",
        name="Administrator",
        description="Runs the shop.",
        sign_in_screen_id=Shop.SIGN_IN,
        after_sign_in_screen_id="SCR-009",
    )
    skeleton = change_architecture(
        skeleton,
        actors=[*skeleton.information_architecture.actors, administrator],
        sections=[
            *skeleton.information_architecture.sections,
            Section(id="SEC-5", name="Administration", description="The back office."),
        ],
    )
    skeleton = add_screens(
        skeleton,
        [
            make_architecture_screen(
                "SCR-009", "Admin home", "dashboard", "SEC-5", ["ACT-3"]
            ),
            make_architecture_screen(
                "SCR-010", "Sales report", "dashboard", "SEC-5", ["ACT-3"]
            ),
        ],
        [navigation_flow("FLOW-009", Shop.ORDERS, "SCR-010")],
    )

    [issue] = validate(skeleton)

    assert (issue.code, issue.severity, issue.entity_id) == (
        "unreachable_screen",
        "error",
        "SCR-010",
    )


# -------------------------
# Journeys
# -------------------------


def test_journeys_must_cite_known_stories_and_screens():
    skeleton = change_journey(
        make_shop_skeleton(),
        "JRN-2",
        user_story_ids=[Shop.ORDERS_STORY, "99"],
        steps=[Shop.CATALOG, Shop.ACCOUNT, "SCR-404"],
    )

    unknown = only(validate(skeleton), "unknown_journey_reference")

    assert [issue.message for issue in unknown] == [
        "Journey 'JRN-2' references user story '99', which is not present in the input.",
        "Journey 'JRN-2' references undefined screen 'SCR-404'.",
    ]


def test_a_journey_cannot_go_through_a_screen_its_actor_cannot_open():
    skeleton = change_journey(make_shop_skeleton(), "JRN-1", actor_id=Shop.VISITOR)

    [issue] = validate(skeleton)

    assert issue.code == "journey_step_not_allowed"
    assert f"'{Shop.CHECKOUT}'" in issue.message


def test_consecutive_steps_without_a_link_break_the_journey():
    skeleton = change_journey(
        make_shop_skeleton(), "JRN-2", steps=[Shop.CATALOG, Shop.REGISTER]
    )

    [issue] = validate(skeleton)

    assert issue.code == "broken_journey"
    assert f"from step '{Shop.CATALOG}' to step '{Shop.REGISTER}'" in issue.message


def test_a_journey_starts_where_its_actor_enters_the_application():
    # The shop's entry is its catalog, and the catalog leads to the sign-in
    # screen, so a customer's journey cannot start on either of the others.
    from_product = change_journey(
        make_shop_skeleton(), "JRN-1", steps=[Shop.PRODUCT, Shop.CART]
    )
    from_sign_in = change_journey(
        make_shop_skeleton(), "JRN-2", steps=[Shop.SIGN_IN, Shop.ORDERS]
    )

    [issue] = validate(from_product)
    assert issue.code == "journey_not_from_entry"
    assert f"starts on screen '{Shop.PRODUCT}'" in issue.message
    assert codes(validate(from_sign_in)) == {"journey_not_from_entry"}


def test_an_actor_may_start_on_a_sign_in_screen_the_entry_does_not_lead_to():
    # The administrator signs in to a back office of its own, which no screen
    # of the shop links to.
    skeleton = make_shop_skeleton()
    administrator = Actor(
        id="ACT-3",
        name="Administrator",
        description="Runs the shop.",
        sign_in_screen_id="SCR-009",
        after_sign_in_screen_id="SCR-010",
    )
    skeleton = change_architecture(
        skeleton,
        actors=[*skeleton.information_architecture.actors, administrator],
        sections=[
            *skeleton.information_architecture.sections,
            Section(id="SEC-5", name="Administration", description="The back office."),
        ],
    )
    skeleton = add_screens(
        skeleton,
        [
            make_architecture_screen("SCR-009", "Admin sign in", "auth", "SEC-5", None),
            make_architecture_screen(
                "SCR-010", "Admin home", "dashboard", "SEC-5", ["ACT-3"]
            ),
        ],
    )
    skeleton = change_architecture(
        skeleton,
        journeys=[
            *skeleton.information_architecture.journeys,
            UserJourney(
                id="JRN-3",
                name="Open the back office",
                actor_id="ACT-3",
                user_story_ids=[Shop.ORDERS_STORY],
                steps=journey_steps("SCR-009", "SCR-010"),
            ),
        ],
    )

    assert validate(skeleton) == []


def test_in_a_private_application_a_journey_starts_on_the_sign_in_screen():
    # Signing in takes the doctor to its schedule, and a patient record
    # requested by its URL is reached through the same sign-in screen.
    to_schedule = change_journey(
        make_private_skeleton(), "JRN-1", steps=[Clinic.SIGN_IN, Clinic.SCHEDULE]
    )
    by_url = change_journey(
        make_private_skeleton(), "JRN-1", steps=[Clinic.SIGN_IN, Clinic.PATIENT]
    )

    assert validate(to_schedule) == []
    assert validate(by_url) == []


def test_a_journey_signs_in_before_a_screen_that_needs_it():
    skeleton = change_journey(
        make_shop_skeleton(), "JRN-2", steps=[Shop.CATALOG, Shop.ACCOUNT, Shop.ORDERS]
    )

    [issue] = validate(skeleton)

    assert issue.code == "journey_skips_sign_in"
    assert f"reaches screen '{Shop.ACCOUNT}' before" in issue.message


def test_submitting_a_form_that_leads_to_a_private_screen_signs_the_actor_in():
    # Registering from the catalog leads straight into the account.
    skeleton = make_shop_skeleton()
    skeleton = skeleton.model_copy(
        update={
            "flows": [
                *skeleton.flows,
                navigation_flow("FLOW-010", Shop.CATALOG, Shop.REGISTER),
                NavigationFlowBase(
                    id="FLOW-011",
                    from_screen=Shop.REGISTER,
                    to_screen=Shop.ACCOUNT,
                    trigger="submission",
                    trigger_label="Create the account",
                ),
            ]
        }
    )
    skeleton = change_journey(
        skeleton,
        "JRN-2",
        steps=[Shop.CATALOG, Shop.REGISTER, Shop.ACCOUNT, Shop.ORDERS],
    )

    assert validate(skeleton) == []


def test_an_optional_step_may_be_skipped_when_the_steps_around_it_are_linked():
    # The header takes the customer from the catalog straight to the cart.
    skeleton = change_journey(
        make_shop_skeleton(),
        "JRN-1",
        steps=[Shop.CATALOG, Shop.PRODUCT, Shop.CART, Shop.SIGN_IN, Shop.CHECKOUT],
        optional=(Shop.PRODUCT,),
    )

    assert validate(skeleton) == []


def test_an_optional_step_that_cannot_be_skipped_breaks_the_journey():
    # Without the account, signing in would have to lead to the orders.
    skeleton = change_journey(
        make_shop_skeleton(),
        "JRN-2",
        steps=[Shop.CATALOG, Shop.SIGN_IN, Shop.ACCOUNT, Shop.ORDERS],
        optional=(Shop.ACCOUNT,),
    )

    [issue] = validate(skeleton)

    assert issue.code == "broken_journey"
    assert issue.message.endswith(f"when it skips '{Shop.ACCOUNT}'.")


def test_an_optional_sign_in_cannot_be_skipped():
    skeleton = change_journey(
        make_shop_skeleton(),
        "JRN-1",
        steps=[Shop.CATALOG, Shop.PRODUCT, Shop.CART, Shop.SIGN_IN, Shop.CHECKOUT],
        optional=(Shop.SIGN_IN,),
    )

    [issue] = validate(skeleton)

    assert issue.code == "journey_skips_sign_in"
    assert issue.message.endswith(f"when it skips '{Shop.SIGN_IN}'.")


def test_the_first_and_last_steps_of_a_journey_are_never_optional():
    skeleton = change_journey(
        make_shop_skeleton(),
        "JRN-1",
        steps=[Shop.CATALOG, Shop.PRODUCT, Shop.CART, Shop.SIGN_IN, Shop.CHECKOUT],
        optional=(Shop.CHECKOUT,),
    )

    assert codes(validate(skeleton)) == {"optional_journey_end"}


def test_after_a_detour_the_journey_continues_to_the_requested_screen():
    # The catalog's header leads to the account, which requires signing in.
    # Once signed in, the customer lands on the account, not on the orders.
    to_requested = change_journey(
        make_shop_skeleton(),
        "JRN-2",
        steps=[Shop.CATALOG, Shop.SIGN_IN, Shop.ACCOUNT, Shop.ORDERS],
    )
    elsewhere = change_journey(
        make_shop_skeleton(), "JRN-2", steps=[Shop.CATALOG, Shop.SIGN_IN, Shop.ORDERS]
    )

    assert validate(to_requested) == []
    [issue] = validate(elsewhere)
    assert issue.code == "broken_journey"
    assert f"from step '{Shop.SIGN_IN}' to step '{Shop.ORDERS}'" in issue.message


def test_signing_in_on_purpose_returns_to_where_the_customer_was():
    back = [Shop.CATALOG, Shop.PRODUCT, Shop.SIGN_IN, Shop.PRODUCT]
    to_account = [Shop.CATALOG, Shop.PRODUCT, Shop.SIGN_IN, Shop.ACCOUNT]
    returning = make_shop_skeleton()
    fixed = change_actor(returning, Shop.CUSTOMER, after_sign_in_screen_id=Shop.ACCOUNT)

    assert validate(change_journey(returning, "JRN-2", steps=back)) == []
    assert codes(validate(change_journey(fixed, "JRN-2", steps=back))) == {
        "broken_journey"
    }
    assert validate(change_journey(fixed, "JRN-2", steps=to_account)) == []
