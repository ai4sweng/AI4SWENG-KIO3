import pytest

from src.core.exceptions.base import ValidationException
from src.features.wireframe import tools
from src.features.wireframe.schemas import (
    GenerateWireframesIn,
    GenerateWireframesOut,
    RequirementIn,
)
from src.kiotool import ToolDependencies
from src.services.session.in_memory_session import InMemorySession
from tests.features.requirement.factories import make_requirement
from tests.features.wireframe.factories import ARTIFACTS, make_config


@pytest.fixture(autouse=True)
def _config(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(tools, "read_config", make_config)


def _deps(session: InMemorySession) -> ToolDependencies:
    # The tool only uses the session.
    return ToolDependencies(session, None, None, None, None)  # type: ignore[arg-type]


@pytest.mark.asyncio
async def test_tool_maps_structured_requirements(
    pipeline_calls: list[GenerateWireframesIn],
) -> None:
    session = InMemorySession()
    session_id = session.init_session()
    requirement = make_requirement(
        id=7,
        title="Log in",
        description="The system shall let customers log in.",
        stakeholders="Customer",
        preconditions="The customer has an account.",
        trigger="The customer submits the login form.",
        inputs="Email and password.",
        expected_behavior="The system checks the credentials.",
        outputs="The customer dashboard.",
        postconditions="The customer is authenticated.",
    )
    session.store_value(session_id, "requirements", [requirement])

    result = await tools.generate_wireframes(_deps(session), session_id)

    assert result == GenerateWireframesOut(**ARTIFACTS)
    assert session.get_value(session_id, "wireframes", GenerateWireframesOut) == result
    [call] = pipeline_calls
    assert call.provider == "openai"
    assert call.requirements == [
        RequirementIn(
            id="REQ-7",
            summary="Log in",
            description="The system shall let customers log in.",
            actors=["Customer"],
            scenario_steps=[
                "Preconditions: The customer has an account.",
                "Trigger: The customer submits the login form.",
                "Inputs: Email and password.",
                "Expected behavior: The system checks the credentials.",
            ],
            acceptance_criteria=[
                "Outputs: The customer dashboard.",
                "Postconditions: The customer is authenticated.",
            ],
        )
    ]


@pytest.mark.asyncio
async def test_tool_skips_empty_requirement_fields(
    pipeline_calls: list[GenerateWireframesIn],
) -> None:
    session = InMemorySession()
    session_id = session.init_session()
    requirement = make_requirement(id=1, stakeholders="", inputs="", outputs="")
    session.store_value(session_id, "requirements", [requirement])

    await tools.generate_wireframes(_deps(session), session_id)

    [mapped] = pipeline_calls[0].requirements
    assert mapped.actors == []
    assert not any(step.startswith("Inputs:") for step in mapped.scenario_steps)
    assert not any(c.startswith("Outputs:") for c in mapped.acceptance_criteria)


@pytest.mark.asyncio
@pytest.mark.parametrize("stored", [None, []], ids=["missing", "empty"])
async def test_tool_requires_requirements_in_session(
    pipeline_calls: list[GenerateWireframesIn],
    stored: list | None,
) -> None:
    session = InMemorySession()
    session_id = session.init_session()
    if stored is not None:
        session.store_value(session_id, "requirements", stored)

    with pytest.raises(ValidationException) as exc_info:
        await tools.generate_wireframes(_deps(session), session_id)

    assert (
        exc_info.value.details["missing_tool_prerequisite"] == "generate_requirements"
    )
    assert pipeline_calls == []
