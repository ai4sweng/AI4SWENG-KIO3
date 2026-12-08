from fastapi import APIRouter, status

from src.core.config import read_config

router = APIRouter(prefix="/health", tags=["Health Check"])


@router.get("", status_code=status.HTTP_200_OK)
@router.get("/", status_code=status.HTTP_200_OK, include_in_schema=False)
async def get_health_check() -> dict[str, str]:
    return {"status": "ok", "agent_id": read_config().KIO1_AGENT_ID}
