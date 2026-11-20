"""What the LLM returns when it analyses a prompt against the brief template."""

from typing import Literal

from pydantic import BaseModel

# The slots of the brief template. Who / What / Why are the role / means / ends
# of a user story (Lucassen et al., REJ 2016).
SlotName = Literal["product", "who", "what", "why", "rules_scope", "constraints"]

# The three kinds of gap, after Zave & Jackson (TOSEM 1997):
# in_domain = requirement (R), only the stakeholder can decide it  -> ask
# technical = specification (S), an engineering default            -> assume
# inferable = domain knowledge (K), or already in the prompt       -> infer
GapKind = Literal["in_domain", "technical", "inferable"]

Impact = Literal["high", "medium", "low"]


class StatedFact(BaseModel):
    slot: SlotName
    text: str


class Gap(BaseModel):
    slot: SlotName
    kind: GapKind
    impact: Impact
    topic: str
    question: str
    assumption: str


class PromptAnalysis(BaseModel):
    stated: list[StatedFact]
    gaps: list[Gap]
