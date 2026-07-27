from pydantic import BaseModel


class GeneratedRequirements(BaseModel):
    """A set of functional requirements generated from a source text."""

    requirements: list[str]


class RequirementAcceptanceCriteria(BaseModel):
    """Acceptance criteria for a functional requirement."""

    # requirement not used after generation, but could be useful ... \
    # ... for the model to generate the criteria
    requirement: str
    criteria: list[str]


class RequirementUpdate(BaseModel):
    """The new full text for an existing requirement, referenced by its id."""

    id: int
    text: str


class RefinedRequirements(BaseModel):
    """UPDATE/DELETE operations to apply to an existing set of requirements."""

    updates: list[RequirementUpdate]
    deleted_ids: list[int]
