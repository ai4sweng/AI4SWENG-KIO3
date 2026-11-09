from src.core.config import read_config
from src.core.exceptions.base import ValidationException
from src.features.requirement.models import Requirement
from src.features.wireframe.generate_wireframes import GenerateWireframesHandler
from src.features.wireframe.schemas import (
    GenerateWireframesIn,
    GenerateWireframesOut,
    RequirementIn,
)
from src.kiotool import ToolDependencies, kiotool


@kiotool(
    name="generate_wireframes",
    description="""Generate low-fidelity UI wireframes (screens, their UI components and the navigation between them) from software requirements.

    # Important
    Wireframes are derived from the previously generated functional
    requirements, so generate requirements first.
    """,
)
async def generate_wireframes(
    deps: ToolDependencies,
    session_id: str,
) -> GenerateWireframesOut:
    try:
        generated_requirements = deps.session.get_value(
            session_id,
            "requirements",
            list[Requirement],
        )
    except KeyError:
        generated_requirements = []

    if not generated_requirements:
        raise ValidationException(
            message=(
                "Wireframe generation requires requirements in session. "
                "Run generate_requirements first."
            ),
            details={
                "required_session_key": "requirements",
                "missing_tool_prerequisite": "generate_requirements",
            },
        )

    request_payload = GenerateWireframesIn(
        requirements=[_to_requirement_in(req) for req in generated_requirements]
    )

    handler = GenerateWireframesHandler(read_config())
    result = await handler.handle(request_payload)
    deps.session.store_value(session_id, "wireframes", result)

    return result


def _to_requirement_in(requirement: Requirement) -> RequirementIn:
    """Map a structured functional requirement onto the wireframe engine input."""
    return RequirementIn(
        # The engine only accepts REQ-<n> ids; the database id keeps them unique.
        id=f"REQ-{requirement.id}",
        summary=requirement.title or requirement.text,
        description=requirement.description or requirement.text,
        actors=[requirement.stakeholders] if requirement.stakeholders else [],
        scenario_steps=_labelled(
            ("Preconditions", requirement.preconditions),
            ("Trigger", requirement.trigger),
            ("Inputs", requirement.inputs),
            ("Expected behavior", requirement.expected_behavior),
        ),
        acceptance_criteria=_labelled(
            ("Outputs", requirement.outputs),
            ("Postconditions", requirement.postconditions),
        ),
    )


def _labelled(*fields: tuple[str, str]) -> list[str]:
    return [f"{label}: {value}" for label, value in fields if value]
