from fastapi import Depends, Security
from fastapi.security import APIKeyHeader

from src.core.config import read_config
from src.core.exceptions.base import UnauthorizedException

__all__ = ["WithAuthentication"]


def _with_authentication(
    api_key: str = Security(APIKeyHeader(name=read_config().API_KEY_HEADER)),
) -> None:
    if api_key != read_config().API_KEY:
        raise UnauthorizedException(message="Invalid API key!")


WithAuthentication = Depends(_with_authentication)
