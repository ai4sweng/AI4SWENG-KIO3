from fastapi import Depends, HTTPException, Security, status
from fastapi.security import APIKeyHeader

from src.core.config import read_config

__all__ = ["WithAuthentication"]


def _with_authentication(
    api_key: str = Security(APIKeyHeader(name=read_config().API_KEY_HEADER)),
) -> None:
    if api_key != read_config().API_KEY:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid API Key!",
        )


WithAuthentication = Depends(_with_authentication)
