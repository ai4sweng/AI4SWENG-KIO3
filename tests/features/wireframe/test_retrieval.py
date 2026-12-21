from src.features.wireframe.domain_models.requirements import FormalRequirement
from src.features.wireframe.domain_models.uikb import UIKBEntry
from src.features.wireframe.services.retrieval import retrieve


def make_entry(
    identifier: str,
    name: str,
    entry_type: str = "ui_pattern",
    description: str = "A pattern about something.",
    tags: list[str] | None = None,
) -> UIKBEntry:
    return UIKBEntry(
        id=identifier,
        name=name,
        type=entry_type,
        description=description,
        tags=tags or [],
    )


def make_requirement(identifier: str, title: str, description: str):
    return FormalRequirement(ref=identifier, title=title, description=description)


def catalogue_requirement() -> FormalRequirement:
    return make_requirement(
        "REQ-001",
        "Catalogue browsing",
        "Customers browse the product catalogue and filter results by price.",
    )


def unrelated_requirements(count: int) -> list[FormalRequirement]:
    # Vocabulary deliberately disjoint from any entry, to grow the token pool only.
    return [
        make_requirement(
            f"REQ-{index:03d}",
            f"Unrelated concern {index}",
            f"Auditing subsystem {index} retains immutable telemetry checkpoints.",
        )
        for index in range(2, count + 2)
    ]


def score_of(hits, entry_id: str) -> float:
    return next(hit.score for hit in hits if hit.entry.id == entry_id)


def test_no_requirements_retrieves_nothing():
    assert retrieve([], [make_entry("UIKB-ECOM-01", "Catalogue")]) == []


def test_score_does_not_shrink_as_unrelated_requirements_are_added():
    # Normalising by the entry keeps relevance stable; a Jaccard union over the
    # requirement pool would instead dilute every score as the input grows.
    entry = make_entry(
        "UIKB-ECOM-01",
        "Catalogue",
        description="Customers browse the product catalogue and filter results.",
        tags=["catalog", "browse"],
    )

    small = retrieve([catalogue_requirement()], [entry], guaranteed_anti_patterns=0)
    large = retrieve(
        [catalogue_requirement(), *unrelated_requirements(20)],
        [entry],
        guaranteed_anti_patterns=0,
    )

    assert score_of(small, entry.id) == score_of(large, entry.id)


def test_score_stays_within_the_unit_interval():
    entry = make_entry(
        "UIKB-ECOM-01",
        "Catalogue",
        description="Customers browse the product catalogue and filter results by price.",
        tags=["catalog", "browse"],
    )

    hits = retrieve([catalogue_requirement()], [entry], guaranteed_anti_patterns=0)

    assert 0.0 <= score_of(hits, entry.id) <= 1.0


def test_anti_patterns_are_retrieved_even_when_they_do_not_rank():
    # An anti-pattern shares no vocabulary with the requirements, so similarity
    # alone would always drop it, yet it applies to every project.
    domain_entries = [
        make_entry(
            f"UIKB-ECOM-{index:02d}",
            f"Catalogue pattern {index}",
            description="Customers browse the product catalogue and filter results.",
            tags=["catalog", "browse"],
        )
        for index in range(1, 6)
    ]
    anti_pattern = make_entry(
        "UIKB-ANTI-01",
        "One-Way Funnel",
        entry_type="anti_pattern",
        description="Every flow advances one step and none returns.",
        tags=["dead-end", "linear"],
    )

    hits = retrieve(
        [catalogue_requirement()],
        [*domain_entries, anti_pattern],
        top_k=3,
        guaranteed_anti_patterns=1,
    )

    assert "UIKB-ANTI-01" in {hit.entry.id for hit in hits}


def test_the_anti_pattern_quota_is_not_exceeded():
    anti_patterns = [
        make_entry(
            f"UIKB-ANTI-{index:02d}",
            f"Anti-pattern {index}",
            entry_type="anti_pattern",
            description="Every flow advances one step and none returns.",
        )
        for index in range(1, 6)
    ]

    hits = retrieve(
        [catalogue_requirement()], anti_patterns, guaranteed_anti_patterns=2
    )

    assert len(hits) == 2


def test_quota_of_zero_keeps_ranking_untouched():
    anti_pattern = make_entry(
        "UIKB-ANTI-01",
        "One-Way Funnel",
        entry_type="anti_pattern",
        description="Every flow advances one step and none returns.",
        tags=["dead-end"],
    )

    hits = retrieve(
        [catalogue_requirement()], [anti_pattern], guaranteed_anti_patterns=0
    )

    assert hits == []
