"""
requirement_model.py
────────────────────
FormalRequirement — the primary input model for the pipeline.
Identical in structure to ArchPlanner's requirement_model.py so that
the same requirements JSON file can feed both pipelines.
"""
from typing import Annotated

from pydantic import Field

from .common_types import StrictModel
from .architecture_types import RequirementId, RequirementType, RequirementPriority


class FormalRequirement(StrictModel):
    """
    A formal input requirement from an upstream process (e.g., ArchPlanner
    output or a requirements engineering tool).

    This is the "source of truth" that drives screen and flow generation.
    The same JSON format as used in AI4SWeng-ArchPlanner is supported
    to allow both pipelines to share a single requirements file.
    """
    id: RequirementId
    summary: Annotated[str, Field(
        min_length=1,
        description="Short, human-readable summary.",
        json_schema_extra={"examples": ["User Login", "Product Search"]},
    )]
    description: Annotated[str, Field(
        min_length=1,
        description="Full formal statement of the requirement.",
        json_schema_extra={
            "examples": [
                "The system shall allow users to log in using email and password.",
                "Users shall be able to search for products by name, category and price range.",
            ]
        },
    )]
    type: RequirementType = Field(
        description="Classification: functional, non_functional, constraint, or assumption.",
    )
    priority: RequirementPriority = Field(
        description="MoSCoW priority (must, should, could, want).",
    )
    actors: list[str] = Field(
        default_factory=list,
        description="Actors or external systems involved.",
        json_schema_extra={"examples": [["User", "Auth Service"], ["Customer", "Payment Gateway"]]},
    )
    scenario_steps: list[str] = Field(
        default_factory=list,
        description="Ordered steps describing the scenario or user flow.",
        json_schema_extra={
            "examples": [[
                "1. User navigates to the login screen.",
                "2. User enters email and password.",
                "3. System validates credentials.",
                "4. User is redirected to the dashboard.",
            ]]
        },
    )
    acceptance_criteria: list[str] = Field(
        default_factory=list,
        description="Testable conditions that confirm the requirement is satisfied.",
        json_schema_extra={
            "examples": [[
                "Valid credentials grant access to the dashboard.",
                "Invalid credentials display an 'Invalid credentials' error message.",
            ]]
        },
    )
    tags: list[str] = Field(
        default_factory=list,
        description="Arbitrary tags for AKB retrieval and categorisation.",
        json_schema_extra={"examples": [["security", "auth"], ["search", "filtering"]]},
    )
