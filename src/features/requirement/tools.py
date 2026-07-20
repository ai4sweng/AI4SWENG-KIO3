from src.kiotool import ToolDependencies, kiotool
from src.features.requirement.generate_requirements import GenerateRequirementsHandler
from src.features.requirement.models import Requirement
from src.features.requirement.schemas import RequirementsOut, RequirementOut
from src.features.user_story.models import UserStory


@kiotool(
    name="generate_requirements",
    description="""Generate software requirements starting from natural language text and a set of user stories.

    # Important
    Requirements are derived from the source text together with the previously
    generated user stories, so generate user stories first when both are needed.
    """,
)
async def generate_requirements(
    deps: ToolDependencies,
    session_id: str,
) -> RequirementsOut:
    llm = deps.llm_factory.get("openai", "gpt-5.4-mini")
    handler = GenerateRequirementsHandler(llm, deps.requirement_repo)

    text = deps.session.get_value(session_id, "text", str)
    user_stories = deps.session.get_value(session_id, "user_stories", list[UserStory])

    # Combine the source text with the user stories into the single text input.
    rendered_user_stories = "\n".join(f"- {us.text}" for us in user_stories)
    combined_text = f"{text}\n\n# User Stories\n{rendered_user_stories}"

    requirements = await handler.handle(combined_text, domain="base")
    deps.session.store_value(session_id, "requirements", requirements)

    return RequirementsOut(
        requirements=[RequirementOut.model_validate(req) for req in requirements]
    )


@kiotool(
    name="retrieve_functional_requirements",
    description="""Retrieve the functional requirements already generated in the current session.

    # Important
    This tool does NOT generate anything: it only returns the functional
    requirements produced earlier in the current execution (e.g. by
    `generate_requirements`). If no requirements have been generated yet,
    it returns an empty list.
    """,
)
async def retrieve_functional_requirements(
    deps: ToolDependencies,
    session_id: str,
) -> RequirementsOut:
    requirements = deps.session.get_value(session_id, "requirements", list[Requirement])

    return RequirementsOut(
        requirements=[RequirementOut.model_validate(req) for req in requirements]
    )
