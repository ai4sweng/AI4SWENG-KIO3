from typing import Any

from pydantic import BaseModel


class ErrorResponse(BaseModel):
    code: int
    type: str
    message: str
    details: dict[str, Any] | None = None
    request_id: str | None = None
