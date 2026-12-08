import hashlib
import json
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

SUPPORTED_SCHEMA_VERSION = "1.0"
MAX_PAYLOAD_BYTES = 1024 * 1024

CORRELATION_FIELDS = (
    "schema_version",
    "workflow_id",
    "step_id",
    "agent_id",
    "idempotency_key",
)

# All KIO3 capabilities listed in KIO1's capabilities.json plus KIO3's
# explicit @kiotool names so both KIO1 catalog names and direct tool names work.
SUPPORTED_KIO1_CAPABILITIES: frozenset[str] = frozenset(
    {
        "generate_user_stories",
        "refine_user_stories",
        "evaluate_user_stories",
        "generate_acceptance_criteria",
        "generate_user_story_acceptance_criteria",
        "generate_requirements_acceptance_criteria",
        "generate_requirements",
        "refine_functional_requirements",
        "retrieve_functional_requirements",
        "generate_nf_requirements",
        "refine_non_functional_requirements",
        "retrieve_non_functional_requirements",
        "generate_wireframes",
    }
)


class Kio1TaskRequest(BaseModel):
    """Incoming synchronous task request defined by KIO Agent Contract v1."""

    model_config = ConfigDict(extra="forbid")

    schema_version: str
    workflow_id: str = Field(min_length=1, max_length=128)
    step_id: str = Field(min_length=1, max_length=128)
    agent_id: str = Field(min_length=1, max_length=64)
    capability: str = Field(min_length=1, max_length=128)
    capabilities: list[str] | None = None
    task: str = Field(min_length=1, max_length=16000)
    data: dict[str, Any] = Field(default_factory=dict)
    dependency_results: dict[str, Any] = Field(default_factory=dict)
    idempotency_key: str = Field(min_length=1, max_length=128)
    deadline_at: str = Field(min_length=1)

    def resolved_capabilities(self) -> list[str]:
        """Return the effective list of capabilities requested for this step."""
        if self.capabilities is not None:
            return list(self.capabilities)
        return [self.capability]

    def semantic_hash(self) -> str:
        """Hash semantic task inputs excluding the changing deadline_at."""
        semantic_inputs: dict[str, Any] = {
            "workflow_id": self.workflow_id,
            "step_id": self.step_id,
            "agent_id": self.agent_id,
            "capability": self.capability,
            "task": self.task,
            "data": self.data,
            "dependency_results": self.dependency_results,
        }
        if self.capabilities is not None:
            semantic_inputs["capabilities"] = self.capabilities
        encoded = json.dumps(semantic_inputs, sort_keys=True, allow_nan=False).encode(
            "utf-8"
        )
        return hashlib.sha256(encoded).hexdigest()


class Kio1TaskError(BaseModel):
    code: str
    message: str
    retryable: bool


class Kio1TaskResponse(BaseModel):
    """Synchronous terminal task response defined by KIO Agent Contract v1."""

    schema_version: str
    workflow_id: str
    step_id: str
    agent_id: str
    idempotency_key: str
    status: Literal["succeeded", "failed"]
    result: dict[str, Any] | None = None
    error: Kio1TaskError | None = None

    def to_contract_dict(self) -> dict[str, Any]:
        return self.model_dump(mode="json", exclude_none=True)
