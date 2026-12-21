"""The wireframe tools of the KIO agent: generation and refinement in a session."""

from typing import TypeVar

from src.core.exceptions.base import ValidationException
from src.features.requirement.models import Requirement
from src.features.user_story.models import UserStory
from src.features.wireframe.handlers.generate_wireframes import (
    GenerateWireframesHandler,
)
from src.features.wireframe.handlers.refine_wireframes import RefineWireframesHandler
from src.features.wireframe.models import Wireframe
from src.features.wireframe.schemas import (
    GenerateWireframesOut,
    RefineWireframesOut,
    RequirementIn,
    UserStoryIn,
)
from src.kiotool import ToolDependencies, kiotool

T = TypeVar("T")

# The LLM every wireframe tool uses: the agent request does not choose one.
LLM_PROVIDER = "openai"
LLM_MODEL = "gpt-6-luna"

# -------------------------
# generate_wireframes
# -------------------------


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
    """Generate the wireframes of the session's requirements and user stories.

    The new run is stored in the session, so a later refinement starts from it.
    """
    user_stories = _required_session_list(
        deps, session_id, "user_stories", UserStory, "generate_user_stories"
    )
    requirements = _required_session_list(
        deps, session_id, "requirements", Requirement, "generate_requirements"
    )

    llm = deps.llm_factory.get(LLM_PROVIDER, LLM_MODEL)
    handler = GenerateWireframesHandler(llm, deps.wireframe_repo)
    wireframe = await handler.handle(
        [RequirementIn.model_validate(requirement) for requirement in requirements],
        [
            _to_user_story_in(user_story, position)
            for position, user_story in enumerate(user_stories, start=1)
        ],
    )
    deps.session.store_value(session_id, "wireframes", wireframe)

    return GenerateWireframesOut.from_wireframe(wireframe)


# -------------------------
# refine_wireframes
# -------------------------


@kiotool(
    name="refine_wireframes",
    description="""Refine the EXISTING wireframe skeleton from the user's feedback: merge, split, add or remove screens, change the entry points, or reorganize the navigation flows of the wireframe generated in a previous request of the same session.

    # Important
    Use this tool ONLY when a wireframe already exists in the session and the
    request asks to change it. It does not change user stories or requirements:
    refine those with their own tools. Do NOT chain it with generate_wireframes
    in the same plan.
    """,
)
async def refine_wireframes(
    deps: ToolDependencies,
    session_id: str,
) -> RefineWireframesOut:
    """Refine the session's wireframes with the request prompt as feedback.

    The new run replaces the old one in the session.
    """
    wireframe = _required_session_wireframe(deps, session_id)
    # The request prompt is the feedback, as in the other refinement tools.
    feedback = deps.session.get_value(session_id, "prompt", str)

    llm = deps.llm_factory.get(LLM_PROVIDER, LLM_MODEL)
    handler = RefineWireframesHandler(llm, deps.wireframe_repo)
    refined = await handler.handle(wireframe.run_id, feedback)
    # The next refinement in this session starts from this version.
    deps.session.store_value(session_id, "wireframes", refined)

    return RefineWireframesOut.from_wireframe(refined)


# -------------------------
# Helpers
# -------------------------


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


def _required_session_wireframe(deps: ToolDependencies, session_id: str) -> Wireframe:
    """Read the wireframe an earlier tool stored, naming that tool when absent."""
    try:
        return deps.session.get_value(session_id, "wireframes", Wireframe)
    except KeyError:
        raise ValidationException(
            message=(
                "Wireframe refinement requires wireframes in session. "
                "Run generate_wireframes first."
            ),
            details={
                "required_session_key": "wireframes",
                "missing_tool_prerequisite": "generate_wireframes",
            },
        ) from None
