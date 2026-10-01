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
    description="""Generate non-functional requirements (NFRs) starting from natural language text.

    The NFRs produced are performance-oriented (response time, throughput,
    resource utilization, capacity), but the user does not need to mention
    performance explicitly for this tool to apply.

    # Important
    NFRs count as software requirements. When asked for generating software
    requirements, also include this tool, unless explicitly instructed to not
    include NFRs.

    Also include it whenever the request involves non-functional requirements,
    quality attributes or constraints in general, or hints at performance
    concerns (speed, load, scalability, number of users, data volume).
    Only skip it if the user explicitly restricts the request to functional
    requirements or to a different, specific NFR category (e.g. security only).

    It works directly on the source text and does not depend on other tools.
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
