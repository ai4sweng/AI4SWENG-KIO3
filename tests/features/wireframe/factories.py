"""Test factories for wireframe generation."""

from typing import Any

from src.core.config import Config
from src.features.wireframe.schemas import RequirementIn

# What the engine's execute_pipeline returns for a successful run.
ARTIFACTS: dict[str, Any] = {
    "run_id": "run_20261023000000_abcd1234",
    "n_wireframes": 1,
    "n_diagrams": 1,
    "errors_total": 0,
    "output_dir": "output/run_20261023000000_abcd1234",
}


def make_config(**overrides: Any) -> Config:
    """Build a Config with only the LLM settings, without reading the env."""
    fields: dict[str, Any] = {
        "LLM_PROVIDER": "groq",
        "LLM_MODEL": "openai/gpt-oss-20b",
        "GROQ_API_KEY": None,
        "OLLAMA_BASE_URL": "http://localhost:11434",
        "OPENAI_API_KEY": "sk-openai",
        "GEMINI_API_KEY": None,
        "WIREFRAME_PROVIDER": "openai",
        "WIREFRAME_MODEL": None,
    }
    return Config.model_construct(**{**fields, **overrides})


def make_requirement_in(**overrides: Any) -> RequirementIn:
    """Build a RequirementIn with sensible defaults."""
    fields: dict[str, Any] = {
        "id": "REQ-1",
        "summary": "Log in",
        "description": "The system shall let customers log in with email and password.",
    }
    return RequirementIn(**{**fields, **overrides})
