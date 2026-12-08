from functools import lru_cache
from typing import Annotated

from fastapi import Depends
from pydantic_settings import BaseSettings, SettingsConfigDict


class Config(BaseSettings):
    LOG_LEVEL: str

    API_KEY: str
    API_KEY_HEADER: str

    DATABASE_ADDRESS: str
    DATABASE_PORT: int
    DATABASE_USER: str
    DATABASE_PASSWORD: str
    DATABASE_NAME: str

    # Default LLM provider and model used by KIO3 agent tools and KIO1 tasks.
    # Supported providers: "groq" (hosted API), "ollama" (local), "openai".
    LLM_PROVIDER: str = "groq"
    LLM_MODEL: str = "openai/gpt-oss-120b"

    # Optional overrides for the kiotool planner agent (defaults to LLM_PROVIDER / LLM_MODEL).
    PLANNER_PROVIDER: str | None = None
    PLANNER_MODEL: str | None = None

    # Provider credentials / endpoints (only the active provider's settings are needed).
    GROQ_API_KEY: str | None = None
    OLLAMA_BASE_URL: str = "http://localhost:11434"
    OPENAI_API_KEY: str | None = None
    GEMINI_API_KEY: str | None = None

    # Optional overrides for wireframe generation. When WIREFRAME_PROVIDER is unset,
    # wireframes inherit LLM_PROVIDER and LLM_MODEL. Supported: "groq", "ollama",
    # "openai", "gemini".
    WIREFRAME_PROVIDER: str | None = None
    WIREFRAME_MODEL: str | None = None

    # KIO1 orchestrator integration settings.
    KIO1_AGENT_ID: str = "KIO3"
    KIO1_BEARER_TOKEN: str | None = None

    model_config = SettingsConfigDict(
        case_sensitive=True,
        env_file=".env",
    )

    @property
    def DATABASE_URL(self) -> str:
        return f"postgresql+asyncpg://{self.DATABASE_USER}:{self.DATABASE_PASSWORD}@{self.DATABASE_ADDRESS}:{self.DATABASE_PORT}/{self.DATABASE_NAME}"


@lru_cache
def read_config() -> Config:
    return Config()  # type: ignore


ConfigDep = Annotated[Config, Depends(read_config)]
