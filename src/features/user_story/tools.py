from src.core.config import read_config
from src.kiotool import ToolDependencies, kiotool
from src.features.user_story.handlers.evaluate_stories import EvaluateUserStoriesHandler
from src.features.user_story.handlers.generate_stories import GenerateUserStoriesHandler
from src.features.user_story.handlers.refine_stories import RefineUserStoriesHandler
from src.features.user_story.models import UserStory
from src.features.user_story.schemas import (
    AcceptanceCriteriaForStoryOut,
    EvaluateUserStoriesAggregateOut,
    GenerateAcceptanceCriteriaAggregateOut,
    GenerateUserStoriesOut,
    UserStoryOut,
)


@kiotool(
    name="generate_user_stories",
    description="""Generate user stories starting from natural language text.

    # Important
    User stories counts as software requirements. When asked for generating software requirements, also include user stories as a first step.
    """,
)
async def generate_user_stories(
    deps: ToolDependencies,
    session_id: str,
) -> GenerateUserStoriesOut:
    config = read_config()
    llm = deps.llm_factory.get(config.LLM_PROVIDER, config.LLM_MODEL)
    handler = GenerateUserStoriesHandler(llm, deps.user_story_repo)

    text = deps.session.get_value(session_id, "text", str)
    user_stories = await handler.handle(text)
    deps.session.store_value(session_id, "user_stories", user_stories)

    return GenerateUserStoriesOut.from_user_stories(user_stories)


@kiotool(
    name="refine_user_stories",
    description="""Refine EXISTING user stories based on the user's instruction:
    modify, rewrite, split, merge, add or delete user stories generated in a
    previous request of the same session.

    # Important
    Use this tool ONLY when user stories already exist in the session (i.e. the
    request refers to previously generated stories). Do NOT use it to generate
    user stories from scratch — use the generate tool for that. Do NOT chain it
    with the generate tool in the same plan.
    """,
)
async def refine_user_stories(
    deps: ToolDependencies,
    session_id: str,
) -> GenerateUserStoriesOut:
    config = read_config()
    llm = deps.llm_factory.get(config.LLM_PROVIDER, config.LLM_MODEL)
    handler = RefineUserStoriesHandler(llm, deps.user_story_repo)

    instruction = deps.session.get_value(session_id, "prompt", str)
    user_stories = deps.session.get_value(session_id, "user_stories", list[UserStory])

    refined_stories = await handler.handle(instruction, user_stories)
    deps.session.store_value(session_id, "user_stories", refined_stories)

    return GenerateUserStoriesOut.from_user_stories(refined_stories)


@kiotool(
    name="generate_user_story_acceptance_criteria",
    description="""Generate acceptance criteria for a set of existing user stories.
    Acceptance criteria are always tied to a specific user story, so the user stories
    must already exist before this tool is called. If no user stories have been generated
    yet, generate them first (with the user-story tool), then call this tool.

    By default, generate acceptance criteria immediately after generating user stories,
    in the same workflow. Only skip this step if the user explicitly asks you not to
    generate acceptance criteria.

    This tool is NOT for functional requirements: to derive acceptance criteria for
    functional requirements, use `generate_requirements_acceptance_criteria` instead.
    """,
)
async def generate_user_story_acceptance_criteria(
    deps: ToolDependencies,
    session_id: str,
) -> GenerateAcceptanceCriteriaAggregateOut:
    config = read_config()
    llm = deps.llm_factory.get(config.LLM_PROVIDER, config.LLM_MODEL)
    handler = GenerateUserStoriesHandler(llm, deps.user_story_repo)

    user_stories = deps.session.get_value(session_id, "user_stories", list[UserStory])

    # Use the source text (when supplied in the payload) as the prompt's `task`
    # context so criteria are scoped to the described work.
    try:
        text = deps.session.get_value(session_id, "text", str)
        context = {"task": text}
    except KeyError:
        context = None

    results: list[AcceptanceCriteriaForStoryOut] = []
    for user_story in user_stories:
        updated = await handler.handle_acceptance_criteria(user_story.id, context)
        if updated is None:
            continue
        results.append(
            AcceptanceCriteriaForStoryOut(
                user_story=UserStoryOut.from_user_story(updated),
                acceptance_criteria=updated.acceptance_criteria or [],
            )
        )

    return GenerateAcceptanceCriteriaAggregateOut(results=results)


@kiotool(
    name="evaluate_user_stories",
    description="Evaluate the quality, completeness and correctness of a given set of user stories.",
)
async def evaluate_user_stories(
    deps: ToolDependencies,
    session_id: str,
) -> EvaluateUserStoriesAggregateOut:
    config = read_config()
    llm = deps.llm_factory.get(config.LLM_PROVIDER, config.LLM_MODEL)
    handler = EvaluateUserStoriesHandler(llm)

    text = deps.session.get_value(session_id, "text", str)
    # This can be inferred using different strategies (text lenght, heuristics, LLM, ecc...)
    chunking_strategy = "paragraph"
    user_stories = deps.session.get_value(session_id, "user_stories", list[UserStory])

    coverage, correctness, matches, qus_results, qus = await handler.handle(
        text=text,
        user_stories=user_stories,
        chunking_strategy=chunking_strategy,
    )

    return EvaluateUserStoriesAggregateOut(
        coverage=coverage,
        correctness=correctness,
        matches=matches,
        qus_results=qus_results,
        qus=qus,
    )
