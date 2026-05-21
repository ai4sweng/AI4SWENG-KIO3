"""
common_types.py
───────────────
Base Pydantic configuration and shared primitive types reused across
all WirePlanner models.
"""
from enum import Enum
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

# ─── Constants ────────────────────────────────────────────────────────────────

# Matches semantic version strings: "1.0", "2.1.3", "0.1.0-alpha"
VERSION_PATTERN = r"^[0-9]+(\.[0-9]+){0,2}(\-[a-zA-Z0-9]+)?$"

# Matches a 6-digit CSS hex colour: "#6366f1", "#fff", "#AABBCC"
HEX_COLOR_PATTERN = r"^#([0-9a-fA-F]{3}|[0-9a-fA-F]{6})$"


# ─── Shared Enums ─────────────────────────────────────────────────────────────

class EvidenceType(str, Enum):
    """Type of external evidence supporting a design decision."""
    document         = "document"
    standard         = "standard"
    prior_project    = "prior_project"
    benchmark        = "benchmark"
    test             = "test"
    expert_judgement = "expert_judgement"


# ─── Base Model ───────────────────────────────────────────────────────────────

class StrictModel(BaseModel):
    """
    Base Pydantic model with strict validation enabled:
    - Forbid extra fields (prevents silent data loss).
    - Strip whitespace from strings.
    - Support both field name and alias for population.
    """
    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
        validate_by_name=True,
        validate_by_alias=True,
    )


# ─── Shared Sub-models ────────────────────────────────────────────────────────

class EvidenceLink(StrictModel):
    """
    A link to external evidence (document, benchmark, standard) supporting
    a design decision or trace link.
    """
    type: EvidenceType = Field(description="The category of evidence.")
    ref: Annotated[str, Field(min_length=1, description="URI, file path, or citation string.")]
    quote_or_summary: str = Field(
        default="",
        description="Optional excerpt or summary relevant to the design choice.",
    )
