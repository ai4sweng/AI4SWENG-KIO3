from typing import Any

from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import DisconnectionError, OperationalError, SQLAlchemyError

from src.core.database import AsyncSessionLocal
from src.core.exceptions.base import KioException, ServiceUnavailableException
from src.features.kio1_task.models import Kio1TaskExecution
from src.services.interfaces import IKio1TaskRepository


class Kio1TaskRepository(IKio1TaskRepository):
    """Stores KIO1 task idempotency records in independent committed transactions.

    Using short, dedicated transactions ensures an atomic reservation is
    immediately visible to concurrent duplicate requests without holding a
    database row lock across long-running LLM calls.
    """

    def __init__(self) -> None:
        # Explicit no-arg __init__ prevents FastAPI from inheriting Protocol's
        # (*args, **kwargs) signature as required query parameters.
        pass

    async def reserve(
        self, execution: Kio1TaskExecution
    ) -> tuple[bool, Kio1TaskExecution]:
        try:
            async with AsyncSessionLocal() as session, session.begin():
                stmt = (
                    pg_insert(Kio1TaskExecution)
                    .values(
                        idempotency_key=execution.idempotency_key,
                        workflow_id=execution.workflow_id,
                        step_id=execution.step_id,
                        agent_id=execution.agent_id,
                        request_hash=execution.request_hash,
                        status=execution.status,
                        response_payload=execution.response_payload,
                    )
                    .on_conflict_do_nothing(
                        index_elements=[Kio1TaskExecution.idempotency_key]
                    )
                    .returning(Kio1TaskExecution)
                )
                result = await session.execute(stmt)
                inserted = result.scalars().first()
                if inserted is not None:
                    return True, inserted

                existing_result = await session.execute(
                    select(Kio1TaskExecution).where(
                        Kio1TaskExecution.idempotency_key == execution.idempotency_key
                    )
                )
                existing = existing_result.scalars().first()
                if existing is None:
                    raise KioException(
                        message="Failed to resolve existing task idempotency record."
                    )
                return False, existing
        except (OperationalError, DisconnectionError) as exc:
            raise ServiceUnavailableException(
                message="Database unavailable while reserving task idempotency key."
            ) from exc
        except SQLAlchemyError as exc:
            raise KioException(
                message="Database error while reserving task idempotency key."
            ) from exc

    async def complete(
        self,
        idempotency_key: str,
        status: str,
        response_payload: dict[str, Any],
    ) -> None:
        try:
            async with AsyncSessionLocal() as session, session.begin():
                stmt = (
                    update(Kio1TaskExecution)
                    .where(Kio1TaskExecution.idempotency_key == idempotency_key)
                    .values(status=status, response_payload=response_payload)
                )
                await session.execute(stmt)
        except (OperationalError, DisconnectionError) as exc:
            raise ServiceUnavailableException(
                message="Database unavailable while saving task response."
            ) from exc
        except SQLAlchemyError as exc:
            raise KioException(
                message="Database error while saving task response."
            ) from exc

    async def get(self, idempotency_key: str) -> Kio1TaskExecution | None:
        try:
            async with AsyncSessionLocal() as session:
                result = await session.execute(
                    select(Kio1TaskExecution).where(
                        Kio1TaskExecution.idempotency_key == idempotency_key
                    )
                )
                return result.scalars().first()
        except (OperationalError, DisconnectionError) as exc:
            raise ServiceUnavailableException(
                message="Database unavailable while reading task idempotency record."
            ) from exc
        except SQLAlchemyError as exc:
            raise KioException(
                message="Database error while reading task idempotency record."
            ) from exc
