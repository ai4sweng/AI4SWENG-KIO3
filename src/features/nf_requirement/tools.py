from src.core.config import read_config
from src.features.nf_requirement.generate_nf_requirements import (
    GenerateNFRequirementsHandler,
)
from src.features.nf_requirement.models import NFRequirement
from src.features.nf_requirement.refine_nf_requirements import (
    RefineNFRequirementsHandler,
)
from src.features.nf_requirement.schemas import (
    NFRequirementsOut,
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
) -> NFRequirementsOut:
    config = read_config()
    llm = deps.llm_factory.get(config.LLM_PROVIDER, config.LLM_MODEL)
    handler = GenerateNFRequirementsHandler(llm, deps.nf_requirement_repo)

    text = deps.session.get_value(session_id, "text", str)

    nf_requirements = await handler.handle(text)
    deps.session.store_value(session_id, "nf_requirements", nf_requirements)

    return NFRequirementsOut(
        nf_requirements=[
            NFRequirementOut.model_validate(req) for req in nf_requirements
        ]
    )


@kiotool(
    name="retrieve_non_functional_requirements",
    description="""Get the non-functional requirements (NFRs) already generated in the current session.

    # Important
    This tool only returns the performance NFRs produced earlier in the current
    execution (e.g. by `generate_nf_requirements`). It does NOT generate anything,
    and it does not return functional requirements. If no NFRs have been generated
    yet, it returns an empty list.
    """,
)
async def retrieve_non_functional_requirements(
    deps: ToolDependencies,
    session_id: str,
) -> NFRequirementsOut:
    nf_requirements = deps.session.get_value(
        session_id, "nf_requirements", list[NFRequirement]
    )

    return NFRequirementsOut(
        nf_requirements=[
            NFRequirementOut.model_validate(req) for req in nf_requirements
        ]
    )


@kiotool(
    name="refine_non_functional_requirements",
    description="""Refine (update or delete) non-functional requirements (NFRs) already generated.

    # Important
    Use this tool when the user wants to modify, reword, correct, or remove existing NFRs.
    It does NOT create new NFRs and does not touch functional requirements:
    it applies the user's instructions to the NFRs produced earlier in the current execution.

    Returns: The resulting set of non-functional requirements after the refinement.
    """,
)
async def refine_non_functional_requirements(
    deps: ToolDependencies,
    session_id: str,
) -> NFRequirementsOut:
    config = read_config()
    llm = deps.llm_factory.get(config.LLM_PROVIDER, config.LLM_MODEL)
    handler = RefineNFRequirementsHandler(llm, deps.nf_requirement_repo)

    instruction = deps.session.get_value(session_id, "text", str)
    nf_requirements = deps.session.get_value(
        session_id, "nf_requirements", list[NFRequirement]
    )

    refined = await handler.handle(instruction, nf_requirements)
    deps.session.store_value(session_id, "nf_requirements", refined)

    return NFRequirementsOut(
        nf_requirements=[NFRequirementOut.model_validate(req) for req in refined]
    )
