from pydantic import BaseModel


class GeneratedUserStories(BaseModel):
    """A set of user stories generated from a source text."""

    user_stories: list[str]


class AcceptanceCriteria(BaseModel):
    """Acceptance criteria for an user story."""

    # user story not used after generation, but could be useful ... \
    # ... for the model to generate the criteria
    user_story: str
    criteria: list[str]


class QUSEvaluation(BaseModel):
    """Quality User Story (QUS) criteria evaluation for a single user story."""

    well_formed: bool
    atomic: bool
    minimal: bool
    conceptually_sound: bool
    problem_oriented: bool
    unambiguous: bool
    full_sentence: bool
    estimable: bool


class RefinedUserStory(BaseModel):
    """A user story after refinement; `id` is None for newly added stories."""

    id: int | None
    text: str


class RefinedUserStories(BaseModel):
    """The full revised set of user stories after applying a refinement instruction."""

    user_stories: list[RefinedUserStory]
