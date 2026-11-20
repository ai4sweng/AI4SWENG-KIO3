from typing import Literal

from pydantic import BaseModel, Field

from src.core.schemas import LLMParameters
from src.features.clarification.structured_output import (
    GapKind,
    Impact,
    SlotName,
    StatedFact,
)

MAX_PATIENCE = 5

# what happens to a gap: ask the human, assume a default, or fill it silently
Action = Literal["ask", "assume", "infer"]

# where a value of the enriched brief comes from
Source = Literal["given", "asked", "assumed", "inferred"]


class ClarifyIn(BaseModel):
    prompt: str
    patience: int = Field(
        default=2,
        ge=0,
        le=MAX_PATIENCE,
        description="How many questions the user is willing to answer.",
    )
    llm: LLMParameters = LLMParameters(model="gpt-5.4")


class GapOut(BaseModel):
    id: str
    slot: SlotName
    kind: GapKind
    impact: Impact
    topic: str
    question: str
    assumption: str
    action: Action


class ClarifyOut(BaseModel):
    prompt: str
    patience: int
    stated: list[StatedFact]
    gaps: list[GapOut]

    @property
    def questions(self) -> list[GapOut]:
        return [gap for gap in self.gaps if gap.action == "ask"]


class BriefIn(BaseModel):
    clarification: ClarifyOut
    answers: dict[str, str] = Field(
        default_factory=dict,
        description="Answers by question id; a missing or empty answer keeps "
        "the assumption.",
    )


class BriefItem(BaseModel):
    slot: SlotName
    text: str
    source: Source


class BriefOut(BaseModel):
    brief: str
    items: list[BriefItem]
