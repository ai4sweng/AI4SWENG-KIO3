from pydantic import BaseModel


class AcceptanceCriteria(BaseModel):
    """Acceptance criteria for an user story."""

    # user story not used after generation, but could be useful ... \
    # ... for the model to generate the criteria
    user_story: str
    criteria: list[str]
