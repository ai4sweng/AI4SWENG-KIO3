"""Pieces shared by the domain models: patterns, evidence links and StrictModel."""

from enum import Enum
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

# -------------------------
# Patterns
# -------------------------

# Matches semantic versions such as "1.0", "2.1.3", and "0.1.0-alpha".
VERSION_PATTERN = r"^[0-9]+(\.[0-9]+){0,2}(\-[a-zA-Z0-9]+)?$"
# Matches three- or six-digit CSS hexadecimal colours.
HEX_COLOR_PATTERN = r"^#([0-9a-fA-F]{3}|[0-9a-fA-F]{6})$"

# -------------------------
# Enums
# -------------------------


class EvidenceType(str, Enum):
    """
    Kind of source supporting a design or traceability decision.
    """

    document = "document"
    standard = "standard"
    prior_project = "prior_project"
    benchmark = "benchmark"
    test = "test"
    expert_judgement = "expert_judgement"


# -------------------------
# Base Model
# -------------------------


class StrictModel(BaseModel):
    """
    Base model that rejects unknown fields and normalizes input strings.
    """

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
        validate_by_name=True,
        validate_by_alias=True,
    )


# -------------------------
# Shared Evidence Sub-model
# -------------------------


class EvidenceLink(StrictModel):
    """
    Reference to evidence supporting a design or traceability decision.
    """

    type: EvidenceType = Field(description="The category of evidence.")
    ref: Annotated[
        str, Field(min_length=1, description="Reference or URI of the source.")
    ]
    quote_or_summary: str = Field(
        default="", description="Relevant excerpt or summary."
    )
