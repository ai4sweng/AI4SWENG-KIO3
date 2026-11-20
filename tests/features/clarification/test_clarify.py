from collections.abc import Callable

import pytest
from fastapi.testclient import TestClient
from pydantic import BaseModel

from src.features.clarification.clarify import (
    AnalyzePromptHandler,
    compose_brief,
    triage,
)
from src.features.clarification.structured_output import (
    Gap,
    PromptAnalysis,
    StatedFact,
)

PROMPT = "Build ShopLite, an online shop for small retailers."

ANALYSIS = PromptAnalysis(
    stated=[
        StatedFact(slot="product", text="ShopLite, an online shop for small retailers"),
        StatedFact(slot="who", text="Customers and retailers"),
    ],
    gaps=[
        Gap(
            slot="rules_scope",
            kind="in_domain",
            impact="medium",
            topic="Discounts",
            question="Can retailers set discounts?",
            assumption="retailers set percentage discounts",
        ),
        Gap(
            slot="constraints",
            kind="technical",
            impact="high",
            topic="Platform",
            question="Web or mobile?",
            assumption="responsive web app",
        ),
        Gap(
            slot="who",
            kind="in_domain",
            impact="high",
            topic="Guest checkout",
            question="Can customers buy without an account?",
            assumption="Guest checkout: no, an account is required",
        ),
        Gap(
            slot="what",
            kind="inferable",
            impact="medium",
            topic="Shopping cart",
            question="Is there a cart?",
            assumption="customers use a cart",
        ),
        Gap(
            slot="rules_scope",
            kind="in_domain",
            impact="high",
            topic="Payment methods",
            question="Which payment methods?",
            assumption="card only",
        ),
    ],
)


def _actions(patience: int) -> dict[str, str]:
    return {gap.topic: gap.action for gap in triage(PROMPT, ANALYSIS, patience).gaps}


def test_triage_asks_the_most_impactful_in_domain_gaps_within_the_patience() -> None:
    assert _actions(2) == {
        "Guest checkout": "ask",
        "Payment methods": "ask",
        "Discounts": "assume",  # in-domain, but beyond the patience
        "Platform": "assume",  # technical: never asked, even with high impact
        "Shopping cart": "infer",
    }


def test_triage_with_no_patience_asks_nothing() -> None:
    assert "ask" not in _actions(0).values()


def test_triage_never_asks_more_than_the_in_domain_gaps() -> None:
    clarification = triage(PROMPT, ANALYSIS, 5)
    assert [q.topic for q in clarification.questions] == [
        "Guest checkout",
        "Payment methods",
        "Discounts",
    ]


def test_triage_drops_the_topic_repeated_in_the_assumption() -> None:
    gaps = {gap.topic: gap for gap in triage(PROMPT, ANALYSIS, 0).gaps}
    assert gaps["Guest checkout"].assumption == "no, an account is required"
    assert gaps["Platform"].assumption == "responsive web app"


def test_triage_lists_questions_first_with_unique_ids() -> None:
    gaps = triage(PROMPT, ANALYSIS, 1).gaps
    assert [gap.action for gap in gaps] == [
        "ask",
        "assume",
        "assume",
        "assume",
        "infer",
    ]
    assert len({gap.id for gap in gaps}) == len(gaps)


def test_compose_brief_tags_every_value_with_its_source() -> None:
    clarification = triage(PROMPT, ANALYSIS, 2)
    ids = {q.topic: q.id for q in clarification.questions}
    answers = {ids["Payment methods"]: "card and PayPal"}  # guest checkout unanswered

    result = compose_brief(clarification, answers)

    sources = {item.text: item.source for item in result.items}
    assert sources == {
        "ShopLite, an online shop for small retailers": "given",
        "Customers and retailers": "given",
        "Payment methods: card and PayPal": "asked",
        # an unanswered question keeps its assumption; the repeated topic is dropped
        "Guest checkout: no, an account is required": "assumed",
        "Discounts: retailers set percentage discounts": "assumed",
        "Platform: responsive web app": "assumed",
        "Shopping cart: customers use a cart": "inferred",
    }
    assert result.brief.startswith(f"Project brief for the request: {PROMPT}")
    assert "- Payment methods: card and PayPal [asked]" in result.brief
    assert "4. Why (value)\n- (nothing specified)" in result.brief


class AnalysisLLM:
    def __init__(self) -> None:
        self.prompts: list[str] = []

    async def generate(self, prompt: str) -> str:
        raise NotImplementedError

    async def generate_structured[T: BaseModel](
        self, prompt: str, response_format: type[T]
    ) -> T:
        self.prompts.append(prompt)
        return ANALYSIS  # type: ignore[return-value]


@pytest.mark.asyncio
async def test_analyze_prompt_handler_renders_the_template_with_the_prompt() -> None:
    llm = AnalysisLLM()
    analysis = await AnalyzePromptHandler(llm).handle(PROMPT)
    assert analysis == ANALYSIS
    assert PROMPT in llm.prompts[0]
    assert "in_domain" in llm.prompts[0]


def test_clarify_then_brief_endpoints(make_client: Callable[..., TestClient]) -> None:
    client = make_client(llm=AnalysisLLM())

    response = client.post(
        "/clarification/", json={"payload": {"prompt": PROMPT, "patience": 1}}
    )
    assert response.status_code == 200
    clarification = response.json()["data"]
    question = next(g for g in clarification["gaps"] if g["action"] == "ask")
    assert question["topic"] == "Guest checkout"

    response = client.post(
        "/clarification/brief",
        json={
            "payload": {
                "clarification": clarification,
                "answers": {question["id"]: "yes, guests can buy"},
            }
        },
    )
    assert response.status_code == 200
    assert (
        "Guest checkout: yes, guests can buy [asked]"
        in (response.json()["data"]["brief"])
    )


def test_clarify_rejects_a_patience_out_of_range(
    make_client: Callable[..., TestClient],
) -> None:
    client = make_client(llm=AnalysisLLM())
    response = client.post(
        "/clarification/", json={"payload": {"prompt": PROMPT, "patience": 9}}
    )
    assert response.status_code == 422
