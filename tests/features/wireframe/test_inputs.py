import pytest
from pydantic import ValidationError

from src.features.requirement.models import Requirement
from src.features.user_story.models import UserStory
from src.features.wireframe.schemas import (
    GenerateWireframesIn,
    RequirementIn,
    UserStoryIn,
)
from src.features.wireframe.services.prompting import build_skeleton_prompt
from src.features.wireframe.handlers.generate_wireframes import (
    prepare_requirements,
    prepare_user_stories,
)
from tests.features.wireframe.factories import (
    make_requirement_payload,
    make_user_story_payload,
)


def make_request(**overrides) -> GenerateWireframesIn:
    fields = {
        "requirements": [make_requirement_payload()],
        "user_stories": [make_user_story_payload()],
        "llm": {"provider": "openai", "model": "gpt-5.4-mini"},
    }
    return GenerateWireframesIn.model_validate({**fields, **overrides})


def test_requirements_are_accepted_as_the_requirement_feature_returns_them():
    # The legacy plain-text view is kept by the requirement feature for older
    # consumers; it must not be required here.
    request = make_request(
        requirements=[make_requirement_payload(text="ID: SW-FUNC-001")]
    )

    assert [requirement.ref for requirement in request.requirements] == ["SW-FUNC-001"]


def test_requirements_and_user_stories_are_both_required():
    llm = {"model": "gpt-6-luna"}
    requirements = [make_requirement_payload()]
    stories = [make_user_story_payload()]

    for body in (
        {"requirements": requirements, "llm": llm},
        {"requirements": requirements, "user_stories": [], "llm": llm},
        {"requirements": [], "user_stories": stories, "llm": llm},
    ):
        with pytest.raises(ValidationError):
            GenerateWireframesIn.model_validate(body)


def test_missing_acceptance_criteria_become_an_empty_list():
    story = UserStoryIn.model_validate(
        make_user_story_payload(acceptance_criteria=None)
    )

    assert story.acceptance_criteria == []


def test_orm_rows_map_onto_the_inputs():
    requirement = Requirement(**make_requirement_payload(), text="legacy")
    story = UserStory(
        id=7, text="As a customer, I want to pay.", acceptance_criteria=None
    )

    assert RequirementIn.model_validate(requirement).ref == "SW-FUNC-001"
    assert UserStoryIn.model_validate(story).acceptance_criteria == []


def test_a_requirement_ref_needs_no_particular_format():
    # The requirement feature asks its model for SW-FUNC-XXX without enforcing it,
    # so a code in another shape must not fail the request.
    request = make_request(requirements=[make_requirement_payload(ref="FR-7")])

    requirements = prepare_requirements(request.requirements)

    assert requirements[0].ref == "FR-7"


def test_numeric_user_story_ids_become_text():
    request = make_request()

    stories = prepare_user_stories(request.user_stories)

    assert stories[0].id == "1"


def test_the_model_sees_the_ref_but_never_the_database_id():
    request = make_request()
    requirements = prepare_requirements(request.requirements)
    stories = prepare_user_stories(request.user_stories)

    prompt = build_skeleton_prompt(requirements, stories, [])

    assert "SW-FUNC-001" in prompt
    assert '"id": 146' not in prompt
