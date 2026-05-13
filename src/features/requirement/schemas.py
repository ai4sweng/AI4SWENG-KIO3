from __future__ import annotations

from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field

from src.core.schemas import UseCasesType


class RequirementOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    text: str


class GenerateRequirementsIn(BaseModel):
    text: str
    llm: LLMParameters
    use_case: UseCasesType = "fpga"


class GenerateRequirementsOut(BaseModel):
    requirements: list[RequirementOut]


class LLMParameters(BaseModel):
    provider: str = "openai"
    model: str
