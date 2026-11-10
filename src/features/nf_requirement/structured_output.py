from pydantic import BaseModel


class GeneratedNFRequirements(BaseModel):
    """A set of non-functional requirements generated from a source text."""

    rationale: str
    nf_requirements: list[str]


class NFRequirementUpdate(BaseModel):
    id: int
    text: str


class RefinedNFRequirements(BaseModel):
    updates: list[NFRequirementUpdate]
    deleted_ids: list[int]
