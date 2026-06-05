import traceback
from typing import Annotated, AsyncGenerator

from fastapi import Depends
from loguru import logger
from sqlalchemy.exc import DisconnectionError, OperationalError, SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from src.core.config import read_config
from src.core.exceptions.base import KioException, ServiceUnavailableException

engine = create_async_engine(read_config().DATABASE_URL, echo=True)

AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autoflush=False,
)


async def get_db_session() -> AsyncGenerator[AsyncSession, None]:
    try:
        async with AsyncSessionLocal() as session, session.begin():
            yield session
    except (OperationalError, DisconnectionError) as e:
        logger.error("Database connection error: {}", e)
        raise ServiceUnavailableException(
            details={"stacktrace": traceback.format_exception(e)},
        ) from e
    except SQLAlchemyError as e:
        logger.error("Unexpected database error: {}", e)
        raise KioException(
            message="Internal database error",
            details={"stacktrace": traceback.format_exception(e)},
        ) from e


class Base(DeclarativeBase):
    pass


AsyncSessionDep = Annotated[AsyncSession, Depends(get_db_session)]
