from src.features.wireframe.services.run_summary import summarize_run
from tests.features.wireframe.factories import make_judgement, make_skeleton


def test_the_summary_reports_what_the_run_designed():
    summary = summarize_run(make_skeleton(), make_judgement())

    assert summary.app_name == "Shop"
    assert summary.entry_screen is not None
    assert summary.entry_screen.model_dump() == {"id": "SCR-001", "name": "Catalog"}
    assert [actor.name for actor in summary.actors] == ["Customer"]
    assert summary.counts.model_dump() == {
        "sections": 1,
        "screens": 2,
        "flows": 2,
        "journeys": 1,
    }
    assert [journey.id for journey in summary.journeys] == ["JRN-1"]
    assert summary.coverage is not None
    assert summary.coverage.model_dump() == {
        "user_stories": {"covered": 1},
        "requirements": {"covered": 1},
    }


def test_a_run_that_was_not_judged_has_no_coverage():
    summary = summarize_run(make_skeleton(), None)

    assert summary.coverage is None
