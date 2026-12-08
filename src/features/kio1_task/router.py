import hmac
import json
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request, status
from fastapi.responses import JSONResponse
from pydantic import ValidationError

from src.core.config import ConfigDep
from src.features.kio1_task.controller import Kio1TaskController
from src.features.kio1_task.schemas import (
    CORRELATION_FIELDS,
    MAX_PAYLOAD_BYTES,
    SUPPORTED_SCHEMA_VERSION,
    Kio1TaskRequest,
)

router = APIRouter(tags=["KIO1 Orchestrator Tasks"])
Kio1TaskControllerDep = Annotated[Kio1TaskController, Depends(Kio1TaskController)]


@router.post("/tasks", status_code=status.HTTP_200_OK)
async def post_task(
    http_request: Request,
    controller: Kio1TaskControllerDep,
    config: ConfigDep,
) -> JSONResponse:
    # Optional Bearer token authentication configured via KIO1_BEARER_TOKEN.
    if config.KIO1_BEARER_TOKEN:
        auth_header = http_request.headers.get("authorization", "")
        expected = f"Bearer {config.KIO1_BEARER_TOKEN}"
        if not hmac.compare_digest(auth_header, expected):
            return JSONResponse(
                status_code=status.HTTP_401_UNAUTHORIZED,
                content={"error": "Invalid or missing bearer token."},
            )

    content_type = http_request.headers.get("content-type", "")
    media_type = content_type.split(";", 1)[0].strip().lower()
    if media_type != "application/json":
        return JSONResponse(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            content={"error": "Content-Type must be application/json."},
        )

    raw_body = await http_request.body()
    if len(raw_body) == 0:
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={"error": "Task body must contain 1 byte to 1 MiB."},
        )
    if len(raw_body) > MAX_PAYLOAD_BYTES:
        return JSONResponse(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            content={"error": "Task body must not exceed 1 MiB."},
        )

    try:
        payload: Any = json.loads(raw_body)
    except (ValueError, UnicodeDecodeError, RecursionError):
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={"error": "Task body must be valid JSON."},
        )

    if not isinstance(payload, dict) or any(
        not isinstance(payload.get(field), str) or not payload[field]
        for field in CORRELATION_FIELDS
    ):
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={"error": "Missing task correlation fields."},
        )

    if payload["schema_version"] != SUPPORTED_SCHEMA_VERSION:
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={"error": "Unsupported schema_version."},
        )

    if payload["agent_id"] != config.KIO1_AGENT_ID:
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={"error": "Incorrect agent_id for this service."},
        )

    header_key = http_request.headers.get("idempotency-key")
    if header_key != payload["idempotency_key"]:
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={"error": "Idempotency-Key header must match the body."},
        )

    try:
        task_request = Kio1TaskRequest.model_validate(payload)
    except ValidationError as exc:
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={"error": "Invalid task request payload.", "details": exc.errors()},
        )

    response_payload = await controller.post_task(task_request)
    return JSONResponse(status_code=status.HTTP_200_OK, content=response_payload)
