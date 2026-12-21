from src.features.wireframe.domain_models.judgement import AssessmentStatus
from src.features.wireframe.domain_models.run_summary import CoverageCounts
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
    # Every status is counted, also those the judge gave to none.
    no_gaps = {"covered": 1, "partially_covered": 0, "missing": 0, "not_applicable": 0}
    assert summary.coverage.model_dump() == {
        "user_stories": no_gaps,
        "requirements": no_gaps,
    }


def test_the_coverage_counts_every_status_the_judge_can_give():
    # A status added to the judge must be added to the counts as well.
    assert list(CoverageCounts.model_fields) == [
        status.value for status in AssessmentStatus
    ]


def test_a_run_that_was_not_judged_has_no_coverage():
    summary = summarize_run(make_skeleton(), None)

    assert summary.coverage is None
