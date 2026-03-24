from dataclasses import dataclass


@dataclass(frozen=True)
class UserStory:
    id: str | None
    text: str
