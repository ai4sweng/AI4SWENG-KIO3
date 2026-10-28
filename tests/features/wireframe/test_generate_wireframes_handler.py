import json
from pathlib import Path

import httpx
import openai
import pytest
from pydantic import ValidationError

from src.core.exceptions.base import (
    KioException,
    ServiceUnavailableException,
    ValidationException,
)
from src.features.wireframe.handlers.generate_wireframes import (
    GenerateWireframesHandler,
)
from src.features.wireframe.schemas import RequirementIn, UserStoryIn
from src.features.wireframe.structured_output import WireframeSkeletonSpec
from tests.features.wireframe.factories import (
    FakeWireframeLLM,
    make_judgement,
    make_requirement_payload,
    make_skeleton,
    make_user_story_payload,
)


def inputs() -> tuple[list[RequirementIn], list[UserStoryIn]]:
    return (
        [RequirementIn.model_validate(make_requirement_payload())],
        [UserStoryIn.model_validate(make_user_story_payload())],
    )


@pytest.mark.asyncio
async def test_a_clean_skeleton_is_generated_and_judged_once() -> None:
    llm = FakeWireframeLLM()

    result = await GenerateWireframesHandler(llm).handle(*inputs())

    assert result.skeleton == make_skeleton()
    assert result.validation_issues == []
    assert result.errors_total == 0
    assert result.judgement == make_judgement()
    # Nothing to repair: one skeleton and one judgement, no refinement round.
    assert llm.requested == ["WireframeSkeletonSpec", "WireframeJudgement"]


@pytest.mark.asyncio
async def test_each_run_writes_its_development_output(
    development_output_dir: Path,
) -> None:
    result = await GenerateWireframesHandler(FakeWireframeLLM()).handle(*inputs())

    run_dir = development_output_dir / result.run_id
    assert {path.name for path in run_dir.iterdir()} == {
        "input.json",
        "skeleton.json",
        "result.json",
        "flow.png",
    }
    skeleton = json.loads((run_dir / "skeleton.json").read_text(encoding="utf-8"))
    assert skeleton["app_name"] == "Shop"


@pytest.mark.asyncio
async def test_an_input_the_domain_rejects_is_a_validation_error() -> None:
    requirements, user_stories = inputs()
    requirements[0].title = "   "

    with pytest.raises(ValidationException):
        await GenerateWireframesHandler(FakeWireframeLLM()).handle(
            requirements, user_stories
        )


class FailingSkeletonLLM(FakeWireframeLLM):
    """Fails the skeleton generation call with the given exception."""

    def __init__(self, error: Exception) -> None:
        super().__init__()
        self.error = error

    async def generate_structured(self, prompt, response_format):  # type: ignore[override]
        if response_format is WireframeSkeletonSpec:
            raise self.error
        return await super().generate_structured(prompt, response_format)


@pytest.mark.asyncio
async def test_a_provider_failure_during_generation_is_service_unavailable() -> None:
    error = openai.APIConnectionError(
        request=httpx.Request("POST", "https://api.openai.com/v1/chat/completions")
    )

    with pytest.raises(ServiceUnavailableException) as exc_info:
        await GenerateWireframesHandler(FailingSkeletonLLM(error)).handle(*inputs())

    assert exc_info.value.code == 503
    assert exc_info.value.details["provider_error"] == "APIConnectionError"


@pytest.mark.asyncio
async def test_an_answer_outside_the_schema_is_an_internal_error() -> None:
    try:
        WireframeSkeletonSpec.model_validate({})
    except ValidationError as error:
        invalid_answer = error

    with pytest.raises(KioException) as exc_info:
        await GenerateWireframesHandler(FailingSkeletonLLM(invalid_answer)).handle(
            *inputs()
        )

    assert exc_info.value.code == 500
    assert not isinstance(exc_info.value, ServiceUnavailableException)
    assert exc_info.value.details["errors"]
