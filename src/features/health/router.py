from fastapi import APIRouter, status

router = APIRouter(prefix="/health", tags=["Health Check"])


@router.get("/", status_code=status.HTTP_200_OK)
async def get_health_check():
    return {"status": "ok"}
