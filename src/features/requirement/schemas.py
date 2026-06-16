from pydantic import BaseModel, ConfigDict

from src.core.schemas import LLMParameters, UseCasesType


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
