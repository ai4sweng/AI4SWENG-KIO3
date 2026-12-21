"""The HTTP routes of the wireframe feature.

The docstring of each route is its description in the OpenAPI docs (Swagger).
"""

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response, status

from src.core.schemas import KioRequest, KioResponse
from src.features.wireframe.controller import WireframeController
from src.features.wireframe.schemas import (
    GenerateWireframesIn,
    GenerateWireframesOut,
    RefineWireframesIn,
    RefineWireframesOut,
    WireframeDetail,
    WireframeDetailOut,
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
    """Generate the wireframe skeleton of some requirements and user stories.

    The run is saved, and the answer gives its id, its summary and its diagrams.
    """
    return await wireframe_controller.post_generate_wireframes(request)


@router.get(
    "/{run_id}",
    response_model=KioResponse[WireframeDetailOut | WireframeOut],
    status_code=status.HTTP_200_OK,
)
async def get_wireframe(
    run_id: str,
    wireframe_controller: WireframeControllerDep,
    detail: Annotated[
        WireframeDetail,
        Query(
            description=(
                "summary: what the generation returns, with the skeleton. full: "
                "also the validation issues, the judgement and the navigation "
                "worked out from the skeleton."
            )
        ),
    ] = WireframeDetail.summary,
) -> KioResponse[WireframeDetailOut | WireframeOut]:
    """Return a saved run, with its skeleton.

    With detail=full it also returns what serves to debug or audit the run.
    """
    return await wireframe_controller.get_wireframe(run_id, detail)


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
    """Apply feedback in natural language to a saved run.

    The run is not changed: the result is saved as a new run that points to it.
    """
    return await wireframe_controller.post_refine_wireframes(run_id, request)


@router.get(
    "/{run_id}/diagrams",
    response_class=Response,
    status_code=status.HTTP_200_OK,
    responses={
        status.HTTP_200_OK: {
            "content": {"application/zip": {}},
            "description": (
                "Every diagram of the run as a PNG image, with manifest.json saying "
                "which file is which diagram."
            ),
        }
    },
)
async def get_wireframe_diagrams(
    run_id: str,
    wireframe_controller: WireframeControllerDep,
) -> Response:
    """Return every diagram of a saved run in a ZIP file."""
    return await wireframe_controller.get_wireframe_diagrams(run_id)


@router.get(
    "/{run_id}/diagrams/{diagram_id}",
    response_class=Response,
    status_code=status.HTTP_200_OK,
    responses={
        status.HTTP_200_OK: {
            "content": {"image/png": {}},
            "description": "One diagram of the run, as a PNG image.",
        }
    },
)
async def get_wireframe_diagram(
    run_id: str,
    diagram_id: str,
    wireframe_controller: WireframeControllerDep,
) -> Response:
    """Return one diagram of a saved run; the run's diagram list gives the ids."""
    return await wireframe_controller.get_wireframe_diagram(run_id, diagram_id)
