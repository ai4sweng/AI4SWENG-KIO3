"""A functional requirement as the pipeline takes it in."""

from typing import Annotated, Any

from pydantic import Field

from src.features.wireframe.domain_models.common import StrictModel

# -------------------------
# ID / Ref Types
# -------------------------

# Requirements are referenced by the code KIO3 assigns them, such as "SW-FUNC-001".
# KIO3 asks its own model for that format without enforcing it, so no pattern is
# imposed here either: rejecting a slightly different code would fail the whole
# request over something the pipeline does not depend on.
RequirementRef = Annotated[
    str,
    Field(
        min_length=1,
        description="Stable requirement reference code, such as 'SW-FUNC-001'.",
        json_schema_extra={"examples": ["SW-FUNC-001"]},
    ),
]

# -------------------------
# Main Model
# -------------------------


class FormalRequirement(StrictModel):
    """
    Functional requirement as produced by KIO3, consumed by retrieval and prompts.
    """

    # The database identifier travels with the requirement for traceability back to
    # KIO3, but the model only ever sees and cites `ref`.
    id: int | None = Field(default=None, description="KIO3 database identifier.")
    ref: RequirementRef
    title: Annotated[str, Field(min_length=1, description="Short requirement title.")]
    description: Annotated[
        str,
        Field(min_length=1, description="Requirement statement."),
    ]
    goal: str = Field(default="", description="Purpose the requirement serves.")
    stakeholders: str = Field(default="", description="Stakeholders involved.")
    preconditions: str = Field(default="", description="State required beforehand.")
    postconditions: str = Field(default="", description="State guaranteed afterwards.")
    expected_behavior: str = Field(default="", description="Expected system behaviour.")
    trigger: str = Field(default="", description="Event that starts the behaviour.")
    inputs: str = Field(default="", description="Inputs the behaviour consumes.")
    outputs: str = Field(default="", description="Results the behaviour produces.")
    extra: dict[str, Any] = Field(
        default_factory=dict,
        description="Additional producer-specific fields.",
    )
