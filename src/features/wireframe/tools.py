from typing import TypeVar

from src.core.exceptions.base import ValidationException
from src.features.requirement.models import Requirement
from src.features.user_story.models import UserStory
from src.features.wireframe.handlers.generate_wireframes import (
    GenerateWireframesHandler,
)
from src.features.wireframe.schemas import (
    GenerateWireframesOut,
    RequirementIn,
    UserStoryIn,
)
from src.kiotool import ToolDependencies, kiotool

T = TypeVar("T")


@kiotool(
    name="generate_wireframes",
    description="""Generate a low-fidelity wireframe skeleton from software requirements and user stories: the application screens, the navigation flows between them, and the trace links from each requirement and user story to the screens that support it.

    # Important
    Wireframes are derived from the previously generated user stories and
    functional requirements, so generate both first.
    """,
)
async def generate_wireframes(
    deps: ToolDependencies,
    session_id: str,
) -> GenerateWireframesOut:
    user_stories = _required_session_list(
        deps, session_id, "user_stories", UserStory, "generate_user_stories"
    )
    requirements = _required_session_list(
        deps, session_id, "requirements", Requirement, "generate_requirements"
    )

    llm = deps.llm_factory.get("openai", "gpt-6-luna")
    handler = GenerateWireframesHandler(llm)
    result = await handler.handle(
        [RequirementIn.model_validate(requirement) for requirement in requirements],
        [
            _to_user_story_in(user_story, position)
            for position, user_story in enumerate(user_stories, start=1)
        ],
    )
    deps.session.store_value(session_id, "wireframes", result)

    return GenerateWireframesOut(run_id=result.run_id, errors_total=result.errors_total)


def _to_user_story_in(user_story: UserStory, position: int) -> UserStoryIn:
    """Map a session story, giving one sent without an id a positional one."""
    # Stories sent in the agent request may omit their id, and every story needs
    # one to be traced to the screens that support it.
    story_id = user_story.id if user_story.id is not None else f"US-{position}"
    return UserStoryIn(
        id=story_id,
        text=user_story.text,
        acceptance_criteria=user_story.acceptance_criteria,
    )


def _required_session_list(
    deps: ToolDependencies,
    session_id: str,
    key: str,
    item: type[T],
    producer: str,
) -> list[T]:
    """Read a non-empty list an earlier tool stored, naming that tool when absent."""
    try:
        values = deps.session.get_value(session_id, key, list[item])  # type: ignore[valid-type]
    except KeyError:
        values = []

    if not values:
        raise ValidationException(
            message=(
                f"Wireframe generation requires {key} in session. Run {producer} first."
            ),
            details={
                "required_session_key": key,
                "missing_tool_prerequisite": producer,
            },
        )
    return values
