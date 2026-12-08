from pydantic import BaseModel, ConfigDict, Field

from src.features.wireframe.engine.models.architecture_types import (
    RequirementId,
    RequirementPriority,
    RequirementType,
)


class RequirementIn(BaseModel):
    # Same constraints as the engine's FormalRequirement, so that invalid input
    # is rejected with a 422 instead of failing inside the pipeline.
    model_config = ConfigDict(str_strip_whitespace=True)

    id: RequirementId
    summary: str = Field(min_length=1)
    description: str = Field(min_length=1)
    type: RequirementType = RequirementType.functional
    priority: RequirementPriority = RequirementPriority.must
    actors: list[str] = Field(default_factory=list)
    scenario_steps: list[str] = Field(default_factory=list)
    acceptance_criteria: list[str] = Field(default_factory=list)
    tags: list[str] = Field(default_factory=list)


class GenerateWireframesIn(BaseModel):
    requirements: list[RequirementIn]
    # Unset provider, model and api_key come from the config (WIREFRAME_PROVIDER
    # or LLM_PROVIDER, WIREFRAME_MODEL or LLM_MODEL, and the provider's API key).
    provider: str | None = None
    model: str | None = None
    temperature: float = 0.4
    api_key: str | None = None
    base_url: str | None = None
    n_candidates: int = Field(default=1, ge=1)
    use_constraints: bool = True
    max_refinement_rounds: int = Field(default=2, ge=0)


class GenerateWireframesOut(BaseModel):
    run_id: str
    n_wireframes: int
    n_diagrams: int
    errors_total: int
    output_dir: str
