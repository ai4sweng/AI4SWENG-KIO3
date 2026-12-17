from src.features.wireframe.domain_models.flow_diagram import DiagramView
from src.features.wireframe.services.diagram_catalog import list_diagrams
from tests.features.wireframe.factories import make_shop_skeleton, make_skeleton


def test_a_run_lists_its_site_map_and_each_journey():
    skeleton = make_shop_skeleton()

    entries = list_diagrams(skeleton)

    journeys = skeleton.information_architecture.journeys
    assert journeys
    assert [entry.id for entry in entries] == ["site-map"] + [
        f"journey-{journey.id.lower()}" for journey in journeys
    ]
    assert [entry.view for entry in entries] == [DiagramView.site_map] + [
        DiagramView.journey
    ] * len(journeys)


def test_each_diagram_is_drawn_with_the_title_it_is_listed_with():
    for entry in list_diagrams(make_shop_skeleton()):
        assert entry.draw().app_name == entry.title


def test_a_journey_is_described_by_its_actor_and_where_it_starts_and_ends():
    journey = next(
        entry
        for entry in list_diagrams(make_skeleton())
        if entry.view is DiagramView.journey
    )

    assert journey.description == (
        "Journey JRN-1 of the Customer, Find a product: "
        "2 steps from Catalog to Product detail."
    )
