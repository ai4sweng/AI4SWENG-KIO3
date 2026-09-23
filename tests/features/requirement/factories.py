"""Test factories for structured functional requirements."""

from typing import Any

from src.features.requirement.models import Requirement
from src.features.requirement.structured_output import GeneratedRequirement

_DEFAULTS: dict[str, str] = {
    "ref": "SW-FUNC-001",
    "title": "Perform vector addition",
    "description": "The system shall add two input vectors element-wise.",
    "goal": "Provide a hardware-accelerated vector adder.",
    "stakeholders": "Host application.",
    "preconditions": "Both input vectors are available in memory.",
    "postconditions": "The result vector is written to the output stream.",
    "expected_behavior": "On start, the system reads both vectors and streams the sum.",
    "trigger": "The start signal is asserted.",
    "inputs": "Two vectors of 32-bit integers.",
    "outputs": "One vector of 32-bit integers.",
}


def make_generated_requirement(**overrides: str) -> GeneratedRequirement:
    """Build a GeneratedRequirement with sensible defaults."""
    return GeneratedRequirement(**{**_DEFAULTS, **overrides})


def make_requirement(id: int | None = None, **overrides: Any) -> Requirement:
    """Build a Requirement ORM instance with sensible defaults."""
    fields: dict[str, Any] = {**_DEFAULTS, **overrides}
    fields.setdefault("text", fields["description"])
    fields.setdefault("extra", {})
    return Requirement(id=id, **fields)
