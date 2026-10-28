"""Diagnostics produced while validating a structured wireframe."""

from dataclasses import dataclass
from typing import Literal

Mode = Literal["draft", "strict"]
Severity = Literal["error", "warning"]


@dataclass(frozen=True)
class WireframeValidationIssue:
    """A single semantic finding for a generated wireframe."""

    code: str
    message: str
    severity: Severity = "error"
    entity_type: str = ""
    entity_id: str = ""
