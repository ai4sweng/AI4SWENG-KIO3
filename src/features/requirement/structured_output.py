from pydantic import BaseModel, Field


class GeneratedRequirement(BaseModel):
    """A single functional requirement"""

    ref: str = Field(
        description="Requirement reference code in the format SW-FUNC-XXX, unique "
        "within the generated set and stable across the set."
    )
    title: str = Field(description="Short, behavior-oriented name of the requirement.")
    description: str = Field(
        description="Statement of the behavior the software shall provide."
    )
    goal: str = Field(description="Goal or purpose the requirement serves.")
    stakeholders: str = Field(description="Stakeholders involved in the behavior.")
    preconditions: str = Field(
        description="Conditions that must hold before the behavior executes."
    )
    postconditions: str = Field(
        description="Conditions that hold after the behavior has executed."
    )
    expected_behavior: str = Field(
        description="Process or expected behavior, including how the observable result is produced."
    )
    trigger: str = Field(description="Event or condition that activates the behavior.")
    inputs: str = Field(description="Inputs or conditions the behavior acts upon.")
    outputs: str = Field(description="Observable outputs or results produced.")


class GeneratedRequirements(BaseModel):
    """A set of functional requirements generated from a source text."""

    requirements: list[GeneratedRequirement]


class RequirementAcceptanceCriteria(BaseModel):
    """Acceptance criteria for a functional requirement."""

    # requirement not used after generation, but could be useful ... \
    # ... for the model to generate the criteria
    requirement: str
    criteria: list[str]


class RequirementUpdate(BaseModel):
    """The complete new version of an existing requirement, referenced by its id."""

    id: int
    requirement: GeneratedRequirement


class RefinedRequirements(BaseModel):
    """UPDATE/DELETE operations to apply to an existing set of requirements."""

    updates: list[RequirementUpdate]
    deleted_ids: list[int]
