from pydantic import BaseModel


class GeneratedRequirements(BaseModel):
    """A set of functional requirements generated from a source text."""

    requirements: list[str]
