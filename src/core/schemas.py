from datetime import datetime, timezone
from typing import Any, Generic, Literal, Optional, TypeVar

from pydantic import BaseModel, Field

T = TypeVar("T")
R = TypeVar("R")
UseCasesType = Literal["base", "fpga"]


class LLMParameters(BaseModel):
    provider: str = "openai"
    model: str


# TODO: align KioRequest, KioResponse and KioErrorResponse to support the fields of the chosen communication format
# TODO: exceptions and exceptions' schemas might be aligned accordingly
class KioRequest(BaseModel, Generic[T]):
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    payload: T


class KioResponse(BaseModel, Generic[R]):
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    data: Optional[R] = None


class KioErrorResponse(BaseModel):
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    code: int
    type: str
    message: str
    details: dict[str, Any] | None = None
    request_id: str | None = None
