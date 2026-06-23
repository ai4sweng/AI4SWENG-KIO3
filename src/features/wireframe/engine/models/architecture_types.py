import re
from enum import Enum
from typing import Annotated

from pydantic import Field


# -------------------------
# ID Patterns
# -------------------------
# Single source of truth for ID patterns.
# All identifiers are validated via these regex patterns.
# Patterns are wrapped to allow empty strings as defaults (avoiding null/anyOf in schema).

REQ_ID_PATTERN = r"^(REQ-([A-Z0-9-]{1,20}-)?[0-9]{1,})$"


# -------------------------
# ID / Ref Types
# -------------------------
# Annotated types enforcing the regex patterns defined above.

RequirementId = Annotated[
    str,
    Field(
        pattern=REQ_ID_PATTERN,
        description="Unique requirement identifier, e.g. 'REQ-001'.",
        json_schema_extra={"examples": ["REQ-001", "REQ-AUTH-01"]},
    ),
]


# -------------------------
# Enums
# -------------------------

class RequirementType(str, Enum):
    """Categorization of requirements."""
    functional     = "functional"
    non_functional = "non_functional"
    constraint     = "constraint"
    assumption     = "assumption"


class RequirementPriority(str, Enum):
    """MoSCoW prioritization."""
    must   = "must"
    should = "should"
    could  = "could"
    want   = "want"