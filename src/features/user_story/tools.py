from src.kiotool import ToolDependencies, kiotool
from src.features.user_story.handlers.evaluate_stories import EvaluateUserStoriesHandler
from src.features.user_story.handlers.generate_stories import GenerateUserStoriesHandler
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
    llm = deps.llm_factory.get("openai", "gpt-5.4-mini")
    handler = GenerateUserStoriesHandler(llm, deps.user_story_repo)

    text = deps.session.get_value(session_id, "text", str)
    user_stories = await handler.handle(text)
    deps.session.store_value(session_id, "user_stories", user_stories)

    return GenerateUserStoriesOut.from_user_stories(user_stories)


@kiotool(
    name="generate_acceptance_criteria",
    description="""Generate acceptance criteria for a set of previously generated user stories.

    # Important
    Acceptance criteria are generated per user story, so user stories must exist
    first. Generate user stories before asking for their acceptance criteria.
    """,
)
async def generate_acceptance_criteria(
    deps: ToolDependencies,
    session_id: str,
) -> GenerateAcceptanceCriteriaAggregateOut:
    llm = deps.llm_factory.get("openai", "gpt-5.4-mini")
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
    llm = deps.llm_factory.get("openai", "gpt-5-mini")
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
