"""Requests extracted from the feedback a user gives on a wireframe."""

from enum import Enum
from typing import Annotated

from pydantic import Field

from src.features.wireframe.domain_models.common import StrictModel

FEEDBACK_REQUEST_ID_PATTERN = r"^FB-[0-9]{1,}$"

FeedbackRequestId = Annotated[
    str,
    Field(
        pattern=FEEDBACK_REQUEST_ID_PATTERN,
        description="Identifier of one request extracted from user feedback.",
    ),
]


# Whether the skeleton was changed for a request or already did what it asks.
# A comment and not a docstring: a docstring would change the schema sent to the LLM.
class FeedbackRequestStatus(str, Enum):
    applied = "applied"
    already_satisfied = "already_satisfied"


class FeedbackRequest(StrictModel):
    """
    One change the user asked for, extracted from their feedback.
    """

    id: FeedbackRequestId
    text: Annotated[
        str,
        Field(
            min_length=1,
            description="The request restated as one self-contained sentence.",
        ),
    ]
    status: FeedbackRequestStatus = Field(
        description="Whether the skeleton was changed for it or already did it."
    )
    explanation: Annotated[
        str,
        Field(
            min_length=1,
            description=(
                "The screens and flows changed for it, or the ones that already "
                "do what it asks."
            ),
        ),
    ]
