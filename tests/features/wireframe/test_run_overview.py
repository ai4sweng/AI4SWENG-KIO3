from src.features.wireframe.schemas import GenerateWireframesOut
from tests.features.wireframe.factories import make_wireframe


def test_the_response_carries_the_summary_of_the_run():
    out = GenerateWireframesOut.from_wireframe(make_wireframe())

    assert out.summary.app_name == "Shop"
    assert out.summary.coverage is not None


def test_each_diagram_is_listed_with_the_url_of_its_image():
    out = GenerateWireframesOut.from_wireframe(make_wireframe(run_id="run-1"))

    assert [diagram.url for diagram in out.diagrams] == [
        "/wireframes/run-1/diagrams/site-map",
        "/wireframes/run-1/diagrams/journey-jrn-1",
    ]
    assert out.suggestions == []
