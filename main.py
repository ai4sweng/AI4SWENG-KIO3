from fastapi import FastAPI

import src.features.health.router as health_route
import src.features.user_story.router as user_story_route
from src.core.authentication import WithAuthentication
from src.core.config import read_config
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

app.include_router(health_route.router)
app.include_router(user_story_route.router, dependencies=[WithAuthentication])
