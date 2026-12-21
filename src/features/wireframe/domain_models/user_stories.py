"""A user story as the pipeline takes it in."""

from typing import Annotated

from pydantic import Field

from src.features.wireframe.domain_models.common import StrictModel

# -------------------------
# ID / Ref Types
# -------------------------

UserStoryId = Annotated[
    str,
    Field(min_length=1, description="Unique user story identifier."),
]

# -------------------------
# Main Model
# -------------------------


class FormalUserStory(StrictModel):
    """
    Validated user-story context consumed by prompt generation.
    """

    id: Annotated[str, Field(min_length=1, description="Unique user story identifier.")]
    text: Annotated[str, Field(min_length=1, description="User story statement.")]
    acceptance_criteria: list[str] = Field(
        default_factory=list,
        description="Testable conditions that demonstrate story fulfillment.",
    )
