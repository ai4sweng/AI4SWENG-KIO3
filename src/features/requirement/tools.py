from src.core.config import read_config
from src.features.requirement.generate_acceptance_criteria import (
    GenerateAcceptanceCriteriaHandler,
)
from src.features.requirement.generate_requirements import GenerateRequirementsHandler
from src.features.requirement.models import Requirement
from src.features.requirement.refine_requirements import RefineRequirementsHandler
from src.features.requirement.schemas import (
    AcceptanceCriteriaForRequirementOut,
    GenerateRequirementsAcceptanceCriteriaAggregateOut,
    RequirementOut,
    RequirementsOut,
)
from src.features.user_story.models import UserStory
from src.kiotool import ToolDependencies, kiotool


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
    config = read_config()
    llm = deps.llm_factory.get(config.LLM_PROVIDER, config.LLM_MODEL)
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
    description="""Get the functional requirements already generated in the current session.

    # Important
    This tool only returns the functional requirements produced earlier in the current execution.
    If no requirements have been generated yet, it returns an empty list.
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


@kiotool(
    name="refine_functional_requirements",
    description="""Refine (update or delete) functional requirements already generated.

    # Important
    Use this tool when the user wants to modify, reword, correct, or remove existing functional requirements.
    It does NOT create new requirements: it applies the user's instructions to the requirements produced earlier in the current execution.

    Returns: The resulting set of functional requirements after the refinement.
    """,
)
async def refine_functional_requirements(
    deps: ToolDependencies,
    session_id: str,
) -> RequirementsOut:
    config = read_config()
    llm = deps.llm_factory.get(config.LLM_PROVIDER, config.LLM_MODEL)
    handler = RefineRequirementsHandler(llm, deps.requirement_repo)

    instruction = deps.session.get_value(session_id, "text", str)
    requirements = deps.session.get_value(session_id, "requirements", list[Requirement])

    refined = await handler.handle(instruction, requirements)
    deps.session.store_value(session_id, "requirements", refined)

    return RequirementsOut(
        requirements=[RequirementOut.model_validate(req) for req in refined]
    )


@kiotool(
    name="generate_requirements_acceptance_criteria",
    description="""Generate acceptance criteria for the functional requirements already generated.

    # Important
    Acceptance criteria are always tied to a specific functional requirement, so the
    requirements must already exist before this tool is called. If no functional
    requirements have been generated yet, generate them first (with the functional
    requirement tool), then call this tool.

    This tool does NOT create new functional requirements: it only derives the acceptance
    criteria of the ones produced earlier in the current execution. It is also NOT for
    user stories: to derive acceptance criteria for user stories, use
    `generate_user_story_acceptance_criteria` instead.

    Returns: Each functional requirement together with its acceptance criteria.
    """,
)
async def generate_requirements_acceptance_criteria(
    deps: ToolDependencies,
    session_id: str,
) -> GenerateRequirementsAcceptanceCriteriaAggregateOut:
    config = read_config()
    llm = deps.llm_factory.get(config.LLM_PROVIDER, config.LLM_MODEL)
    handler = GenerateAcceptanceCriteriaHandler(llm, deps.requirement_repo)

    requirements = deps.session.get_value(session_id, "requirements", list[Requirement])

    # Use the source text (when supplied in the payload) as the prompt's `task`
    # context so criteria are scoped to the described work.
    try:
        text = deps.session.get_value(session_id, "text", str)
        context = {"task": text}
    except KeyError:
        context = None

    results: list[AcceptanceCriteriaForRequirementOut] = []
    updated_requirements: list[Requirement] = []
    for requirement in requirements:
        updated = await handler.handle(requirement, context)
        if updated is None:
            continue
        updated_requirements.append(updated)
        results.append(
            AcceptanceCriteriaForRequirementOut(
                requirement=RequirementOut.model_validate(updated),
                acceptance_criteria=updated.acceptance_criteria or [],
            )
        )

    # Keep the session in sync so later tools see the enriched requirements.
    deps.session.store_value(session_id, "requirements", updated_requirements)

    return GenerateRequirementsAcceptanceCriteriaAggregateOut(results=results)
