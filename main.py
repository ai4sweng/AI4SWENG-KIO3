from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException as StarletteHTTPException

import src.features.clarification.router as clarification_route
import src.features.health.router as health_route
import src.features.nf_requirement.router as nf_requirement_route
import src.features.requirement.router as requirement_route
import src.features.user_story.router as user_story_route
import src.features.wireframe.router as wireframe_route
import src.kiotool.router as agent_route
import src.kiotool.trace_router as agent_trace_route
from src.core.authentication import WithAuthentication
from src.core.config import read_config
from src.core.exceptions.base import KioException
from src.core.exceptions.handlers import (
    http_exception_handler,
    kio_exception_handler,
    unhandled_exception_handler,
    validation_exception_handler,
)
from src.core.lifespan import lifespan
from src.core.logging import setup_logging
from src.core.middlewares.logging import LoggingMiddleware

setup_logging(read_config().LOG_LEVEL)

app = FastAPI(
    title="KIO3",
    description="KIO3 microservice",
    version="0.0.1",
    lifespan=lifespan,
)

app.add_middleware(LoggingMiddleware)

app.add_exception_handler(KioException, kio_exception_handler)  # type: ignore
app.add_exception_handler(RequestValidationError, validation_exception_handler)  # type: ignore
app.add_exception_handler(StarletteHTTPException, http_exception_handler)  # type: ignore
app.add_exception_handler(
    Exception,
    unhandled_exception_handler,
)


app.include_router(health_route.router)
app.include_router(agent_route.router)
# the step before the planner, open like the agent it feeds
app.include_router(clarification_route.router)
if read_config().DEMO_TRACE:
    app.include_router(agent_trace_route.router)
app.include_router(user_story_route.router, dependencies=[WithAuthentication])
app.include_router(requirement_route.router, dependencies=[WithAuthentication])
app.include_router(nf_requirement_route.router, dependencies=[WithAuthentication])
app.include_router(wireframe_route.router, dependencies=[WithAuthentication])
