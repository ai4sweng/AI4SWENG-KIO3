from typing import Annotated

from fastapi import APIRouter, Depends, status

from src.core.schemas import KioRequest, KioResponse
from src.features.wireframe.controller import WireframeController
from src.features.wireframe.schemas import (
    GenerateWireframesIn,
    GenerateWireframesOut,
    RefineWireframesIn,
    RefineWireframesOut,
    WireframeOut,
)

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


@router.get(
    "/{run_id}",
    response_model=KioResponse[WireframeOut],
    status_code=status.HTTP_200_OK,
)
async def get_wireframe(
    run_id: str,
    wireframe_controller: WireframeControllerDep,
) -> KioResponse[WireframeOut]:
    return await wireframe_controller.get_wireframe(run_id)


@router.post(
    "/{run_id}/refinements",
    response_model=KioResponse[RefineWireframesOut],
    status_code=status.HTTP_201_CREATED,
)
async def post_refine_wireframes(
    run_id: str,
    request: KioRequest[RefineWireframesIn],
    wireframe_controller: WireframeControllerDep,
) -> KioResponse[RefineWireframesOut]:
    return await wireframe_controller.post_refine_wireframes(run_id, request)
