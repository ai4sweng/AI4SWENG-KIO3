from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from src.core.schemas import LLMParameters, UseCasesType


class RequirementOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    ref: str
    title: str
    description: str
    goal: str
    stakeholders: str
    preconditions: str
    postconditions: str
    expected_behavior: str
    trigger: str
    inputs: str
    outputs: str
    extra: dict[str, Any] = Field(default_factory=dict)


class GenerateRequirementsIn(BaseModel):
    text: str
    llm: LLMParameters
    use_case: UseCasesType = "fpga"


class GenerateRequirementsOut(BaseModel):
    requirements: list[RequirementOut]
