import time

from loguru import logger
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response


class LoggingMiddleware(BaseHTTPMiddleware):
    async def dispatch(
        self,
        request: Request,
        call_next: RequestResponseEndpoint,
    ) -> Response:
        start = time.perf_counter()

        logger.info(
            "{method} {url} — client={client}",
            method=request.method,
            url=str(request.url),
            client=request.client.host if request.client else "unknown",
        )

        response = await call_next(request)

        elapsed_ms = (time.perf_counter() - start) * 1_000
        logger.info(
            "{method} {url} — {status} ({elapsed:.1f}ms)",
            method=request.method,
            url=str(request.url),
            status=response.status_code,
            elapsed=elapsed_ms,
        )

        return response
