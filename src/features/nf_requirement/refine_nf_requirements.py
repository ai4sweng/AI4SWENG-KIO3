from src.features.nf_requirement import prompts, structured_output
from src.features.nf_requirement.models import NFRequirement
from src.services.interfaces import ILLM, INFRequirementRepository


class RefineNFRequirementsHandler:
    """Applies UPDATE/DELETE refinements to existing non-functional requirements."""

    def __init__(
        self, llm: ILLM, nf_requirement_repo: INFRequirementRepository
    ) -> None:
        self.llm = llm
        self.nf_requirement_repo = nf_requirement_repo

    async def handle(
        self,
        instruction: str,
        nf_requirements: list[NFRequirement],
    ) -> list[NFRequirement]:
        if not nf_requirements:
            return []

        prompt = prompts.render(
            prompts.REFINE_PROMPT,
            instruction=instruction,
            nf_requirements=nf_requirements,
        )
        llm_response = await self.llm.generate_structured(
            prompt, structured_output.RefinedNFRequirements
        )

        # Ignore operations on ids the LLM may have hallucinated.
        by_id = {nfr.id: nfr for nfr in nf_requirements}

        deleted_ids = {rid for rid in llm_response.deleted_ids if rid in by_id}
        for nf_requirement_id in deleted_ids:
            await self.nf_requirement_repo.delete(nf_requirement_id)

        for update in llm_response.updates:
            if update.id not in by_id or update.id in deleted_ids:
                continue
            updated = await self.nf_requirement_repo.update(
                update.id, {"text": update.text}
            )
            if updated is not None:
                by_id[update.id] = updated

        return [by_id[nfr.id] for nfr in nf_requirements if nfr.id not in deleted_ids]
