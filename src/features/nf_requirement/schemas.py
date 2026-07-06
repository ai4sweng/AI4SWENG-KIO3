from pydantic import BaseModel, ConfigDict

from src.core.schemas import LLMParameters


class NFRequirementOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    text: str


class GenerateNFRequirementsIn(BaseModel):
    text: str
    llm: LLMParameters


class GenerateNFRequirementsOut(BaseModel):
    nf_requirements: list[NFRequirementOut]
