from uuid import uuid4

from pydantic import BaseModel, Field


# TODO RequirementBase is a temporal schema.
#      It will be replaced by a Requirement model when the database is implemented.
class RequirementBase(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid4()))
    text: str


class RequirementOut(BaseModel):
    id: str
    text: str

    @classmethod
    def from_requirement(cls, requirement: RequirementBase):
        return cls(id=str(requirement.id), text=requirement.text)


class GenerateRequirementsIn(BaseModel):
    text: str


class GenerateRequirementsOut(BaseModel):
    requirements: list[RequirementOut]
