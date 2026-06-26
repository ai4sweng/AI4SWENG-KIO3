from src.features.nf_requirement.generate_nf_requirements import (
    GenerateNFRequirementsHandler,
)
from src.features.nf_requirement.schemas import (
    GenerateNFRequirementsOut,
    NFRequirementOut,
)
from src.kiotool import ToolDependencies, kiotool


@kiotool(
    name="generate_nf_requirements",
    description="""Generate performance non-functional requirements (NFRs)

    Use this tool when the user wants to derive, draft, or extract PERFORMANCE
    non-functional requirements (response time, throughput, resource utilization,
    capacity). It does not produce functional requirements or other NFR categories (security, usability, etc.) so do not call it if there is no intention to generate performance NFRs.

    Returns: A list of generated performance NFRs
    """,
)
async def generate_nf_requirements(
    deps: ToolDependencies,
    session_id: str,
) -> GenerateNFRequirementsOut:
    llm = deps.llm_factory.get("openai", "gpt-5.4-mini")
    handler = GenerateNFRequirementsHandler(llm, deps.nf_requirement_repo)

    text = deps.session.get_value(session_id, "text", str)

    nf_requirements = await handler.handle(text)
    deps.session.store_value(session_id, "nf_requirements", nf_requirements)

    return GenerateNFRequirementsOut(
        nf_requirements=[
            NFRequirementOut.model_validate(req) for req in nf_requirements
        ]
    )
