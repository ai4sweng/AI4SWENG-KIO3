from src.features.requirement import prompts, structured_output
from src.features.requirement.models import Requirement
from src.services.interfaces import ILLM, IRequirementRepository


class RefineRequirementsHandler:
    """Applies UPDATE/DELETE refinements to existing functional requirements."""

    def __init__(self, llm: ILLM, requirement_repo: IRequirementRepository) -> None:
        self.llm = llm
        self.requirement_repo = requirement_repo

    async def handle(
        self,
        instruction: str,
        requirements: list[Requirement],
    ) -> list[Requirement]:
        if not requirements:
            return []

        prompt = prompts.render(
            prompts.REFINE_PROMPT,
            instruction=instruction,
            requirements=requirements,
        )
        llm_response = await self.llm.generate_structured(
            prompt, structured_output.RefinedRequirements
        )

        # Ignore operations on ids the LLM may have hallucinated.
        by_id = {req.id: req for req in requirements}

        deleted_ids = {rid for rid in llm_response.deleted_ids if rid in by_id}
        for requirement_id in deleted_ids:
            await self.requirement_repo.delete(requirement_id)

        for update in llm_response.updates:
            if update.id not in by_id or update.id in deleted_ids:
                continue
            # Pin the ref so the traceability code never moves, and keep `text`
            # mirroring `description` while that legacy column exists. `extra`
            # and `acceptance_criteria` are left untouched.
            data = {
                **update.requirement.model_dump(),
                "ref": by_id[update.id].ref,
                "text": update.requirement.description,
            }
            updated = await self.requirement_repo.update(update.id, data)
            if updated is not None:
                by_id[update.id] = updated

        return [by_id[req.id] for req in requirements if req.id not in deleted_ids]
