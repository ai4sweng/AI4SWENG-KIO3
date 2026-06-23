from typing import Annotated

from fastapi import APIRouter, Depends, status

from src.core.schemas import KioRequest, KioResponse
from src.features.wireframe.controller import WireframeController
from src.features.wireframe.schemas import GenerateWireframesIn, GenerateWireframesOut

router = APIRouter(prefix="/wireframes", tags=["Wireframes"])
WireframeControllerDep = Annotated[WireframeController, Depends(WireframeController)]


@router.post(
    "/",
    response_model=KioResponse[GenerateWireframesOut],
    status_code=status.HTTP_201_CREATED,
)
async def post_generate_wireframes(
    request: KioRequest[GenerateWireframesIn],
    wireframe_controller: WireframeControllerDep,
) -> KioResponse[GenerateWireframesOut]:
    return await wireframe_controller.post_generate_wireframes(request)
