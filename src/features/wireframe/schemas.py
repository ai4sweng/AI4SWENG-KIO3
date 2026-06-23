from pydantic import BaseModel, Field


class RequirementIn(BaseModel):
    id: str
    summary: str
    description: str
    type: str = "functional"
    priority: str = "must"
    actors: list[str] = Field(default_factory=list)
    scenario_steps: list[str] = Field(default_factory=list)
    acceptance_criteria: list[str] = Field(default_factory=list)
    tags: list[str] = Field(default_factory=list)


class GenerateWireframesIn(BaseModel):
    requirements: list[RequirementIn]
    provider: str = "gemini"
    model: str = "gemini-2.5-flash"
    temperature: float = 0.4
    api_key: str | None = None
    n_candidates: int = Field(default=1, ge=1)
    use_constraints: bool = True
    max_refinement_rounds: int = Field(default=2, ge=0)


class GenerateWireframesOut(BaseModel):
    run_id: str
    n_wireframes: int
    n_diagrams: int
    errors_total: int
    output_dir: str
