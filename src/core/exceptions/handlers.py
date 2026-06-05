import traceback

from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from loguru import logger
from starlette.exceptions import HTTPException as StarletteHTTPException

from src.core.exceptions.base import ErrorType, KioException
from src.core.schemas import KioErrorResponse


def _get_request_id(request: Request) -> str:
    """Generate a request id from the incoming request."""
    return f"{request.method} {request.url} — client={request.client.host if request.client else 'unknown'}"


async def kio_exception_handler(request: Request, exc: KioException) -> JSONResponse:
    """Handle KioExceptions."""
    rid = _get_request_id(request)

    logger.opt(exception=exc).error(
        "KioException [{}] {} | request_id={}",
        exc.code,
        exc.message,
        rid,
    )

    body = KioErrorResponse(
        code=exc.code,
        type=exc.type,
        message=exc.message,
        details=exc.details,
        request_id=rid,
    )
    return JSONResponse(status_code=exc.code, content=body.model_dump(mode="json"))


async def validation_exception_handler(
    request: Request,
    exc: RequestValidationError,
) -> JSONResponse:
    """Reformat Pydantic/FastAPI request validation errors."""
    rid = _get_request_id(request)

    logger.opt(exception=exc).error(
        "ValidationException request_id={}",
        rid,
    )

    body = KioErrorResponse(
        code=422,
        type=ErrorType.VALIDATION_ERROR,
        message="Request validation failed.",
        details=dict(errors=exc.errors()),
        request_id=rid,
    )
    return JSONResponse(status_code=422, content=body.model_dump(mode="json"))


async def http_exception_handler(
    request: Request,
    exc: StarletteHTTPException,
) -> JSONResponse:
    """Reformat Starlette/FastAPI HTTP exceptions."""
    rid = _get_request_id(request)

    logger.opt(exception=exc).error(
        "HTTPException request_id={}",
        rid,
    )

    body = KioErrorResponse(
        code=exc.status_code,
        type=f"http.{exc.status_code}",
        message=exc.detail,
        request_id=rid,
    )
    return JSONResponse(
        status_code=exc.status_code,
        content=body.model_dump(mode="json"),
    )


async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """Last-resort catch-all. Never expose internal details."""
    rid = _get_request_id(request)

    logger.opt(exception=exc).error(
        "Unhandled exception | request_id={}",
        rid,
    )

    body = KioErrorResponse(
        code=500,
        type=ErrorType.INTERNAL_ERROR,
        message="An unexpected error occurred!",
        details={"stacktrace": traceback.format_exception(exc)},
        request_id=rid,
    )
    return JSONResponse(status_code=500, content=body.model_dump(mode="json"))
