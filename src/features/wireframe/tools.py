from anyio import to_thread

from src.core.exceptions.base import ValidationException
from src.features.wireframe.engine.services import execute_pipeline
from src.features.wireframe.schemas import (
    GenerateWireframesIn,
    GenerateWireframesOut,
    RequirementIn,
)
from src.features.requirement.models import Requirement
from src.kiotool import ToolDependencies, kiotool


@kiotool(
    name="generate_wireframes",
    description=(
        "Generate UI wireframes from software requirements available in the current workflow session. "
        "Usually this tool should run after requirements have been generated."
    ),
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

    requirements = [
        RequirementIn(
            id=str(requirement.id),
            summary=requirement.text,
            description=requirement.text,
        )
        for requirement in generated_requirements
    ]

    request_payload = GenerateWireframesIn(requirements=requirements)

    artifacts = await to_thread.run_sync(execute_pipeline, request_payload)
    result = GenerateWireframesOut.model_validate(artifacts)
    deps.session.store_value(session_id, "wireframes", result)

    return result
