from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Config(BaseSettings):
    LOG_LEVEL: str

    API_KEY: str
    API_KEY_HEADER: str

    model_config = SettingsConfigDict(
        case_sensitive=True,
        env_file=".env",
    )


@lru_cache
def read_config() -> Config:
    return Config()  # type: ignore
