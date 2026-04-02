from contextlib import asynccontextmanager

from fastapi import FastAPI
from loguru import logger

from src.core.database import engine


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("KIO3 microservice started!")

    yield

    await engine.dispose()
    logger.info("KIO3 microservice shoutdown!")
