from src.kiotool import ToolDependencies, kiotool
from src.features.requirement.generate_requirements import GenerateRequirementsHandler
from src.features.requirement.schemas import GenerateRequirementsOut, RequirementOut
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
) -> GenerateRequirementsOut:
    llm = deps.llm_factory.get("openai", "gpt-5.4-mini")
    handler = GenerateRequirementsHandler(llm, deps.requirement_repo)

    text = deps.session.get_value(session_id, "text", str)
    user_stories = deps.session.get_value(session_id, "user_stories", list[UserStory])

    # Combine the source text with the user stories into the single text input.
    rendered_user_stories = "\n".join(f"- {us.text}" for us in user_stories)
    combined_text = f"{text}\n\n# User Stories\n{rendered_user_stories}"

    requirements = await handler.handle(combined_text, domain="base")
    deps.session.store_value(session_id, "requirements", requirements)

    return GenerateRequirementsOut(
        requirements=[RequirementOut.model_validate(req) for req in requirements]
    )
