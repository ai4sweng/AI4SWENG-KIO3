import json

from src.features.wireframe.engine.akb.retrieval import retrieve_uiakb
from src.features.wireframe.engine.io.load import load_uiakb
from src.features.wireframe.engine.llm.prompts import assemble_prompt
from src.features.wireframe.engine.models.architecture_types import (
    RequirementPriority,
    RequirementType,
)
from src.features.wireframe.engine.models.requirement_model import FormalRequirement
from src.features.wireframe.engine.services import AKB_DIR


def test_every_akb_entry_matches_the_model() -> None:
    expected = sum(
        len(json.loads(path.read_text(encoding="utf-8")))
        for path in AKB_DIR.glob("*.json")
    )

    entries = load_uiakb(AKB_DIR)

    assert expected > 0
    assert len(entries) == expected


def test_the_prompt_includes_the_retrieved_ui_patterns() -> None:
    requirements = [
        FormalRequirement(
            id="REQ-1",
            summary="Product catalog",
            description="Customers shall browse products, add them to the cart and check out.",
            type=RequirementType.functional,
            priority=RequirementPriority.must,
        )
    ]

    hits = retrieve_uiakb(requirements, load_uiakb(AKB_DIR))
    prompt = assemble_prompt(requirements, hits)

    assert hits[0].entry.id == "UIAKB-ECOM-01"
    assert "Relevant UI Patterns" in prompt
    assert (
        "Suggested screens: Product Listing, Product Detail, Cart, Checkout" in prompt
    )
