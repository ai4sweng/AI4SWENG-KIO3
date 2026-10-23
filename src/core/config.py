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

    OPENAI_API_KEY: str
    GEMINI_API_KEY: str | None = None

    # LLM used for wireframe generation when a request does not choose one.
    # WIREFRAME_MODEL empty or unset means the provider's default model.
    WIREFRAME_PROVIDER: str = "openai"
    WIREFRAME_MODEL: str | None = None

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
