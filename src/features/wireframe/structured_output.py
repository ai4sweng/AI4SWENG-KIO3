"""Structured LLM output contract for wireframe generation."""

from typing import Annotated

from pydantic import Field

from src.features.wireframe.domain_models.common import VERSION_PATTERN, StrictModel
from src.features.wireframe.domain_models.feedback import FeedbackRequest
from src.features.wireframe.domain_models.wireframe import (
    InformationArchitecture,
    UIScreenBase,
    NavigationFlowBase,
    WireframeTraceLink,
)


# -------------------------
# Generation and automatic refinement
# -------------------------


class WireframeSkeletonSpec(StrictModel):
    """
    LLM-facing contract for the skeleton stage of generation.
    """

    spec_id: Annotated[
        str,
        Field(
            pattern=VERSION_PATTERN,
            default="1.0",
            description="Version or revision identifier of this wireframe specification.",
        ),
    ]
    app_name: Annotated[
        str,
        Field(min_length=1, description="Application or product name."),
    ]
    description: str = Field(
        default="",
        description=(
            "Purpose and scope of the application: what it is for and what this "
            "wireframe covers."
        ),
    )
    # Declared before the screens so the model settles who uses the application
    # and how it is organised before it writes the screens that refer to it.
    information_architecture: InformationArchitecture = Field(
        default_factory=InformationArchitecture,
        description="Actors, sections and user journeys of the application.",
    )
    screens: list[UIScreenBase] = Field(
        default_factory=list,
        description="Application screens decided for this wireframe.",
    )
    flows: list[NavigationFlowBase] = Field(
        default_factory=list,
        description="Navigation flows connecting the screens.",
    )
    trace_links: list[WireframeTraceLink] = Field(
        default_factory=list,
        description="Links from requirements/user stories to screens that address them.",
    )


# -------------------------
# Refinement by user feedback
# -------------------------


class WireframeFeedbackRefinement(StrictModel):
    """
    LLM-facing contract for refining a skeleton from user feedback.
    """

    # Declared before the skeleton so the model settles what is being asked
    # before it writes the skeleton that applies it.
    requests: list[FeedbackRequest] = Field(
        default_factory=list,
        description="Requests extracted from the feedback; empty when it asks for no change.",
    )
    skeleton: WireframeSkeletonSpec = Field(
        description="Complete skeleton after applying the requests."
    )
