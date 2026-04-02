from functools import lru_cache
from typing import Annotated

from fastapi import Depends
from pydantic_settings import BaseSettings, SettingsConfigDict


class Config(BaseSettings):
    LOG_LEVEL: str

    API_KEY: str
    API_KEY_HEADER: str

    OPENAI_API_KEY: str

    model_config = SettingsConfigDict(
        case_sensitive=True,
        env_file=".env",
    )


@lru_cache
def read_config() -> Config:
    return Config()  # type: ignore


ConfigDep = Annotated[Config, Depends(read_config)]
