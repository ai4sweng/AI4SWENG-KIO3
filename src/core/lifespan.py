from contextlib import asynccontextmanager

from fastapi import FastAPI
from loguru import logger


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("KIO3 microservice started!")
    yield
    logger.info("KIO3 microservice shoutdown!")
