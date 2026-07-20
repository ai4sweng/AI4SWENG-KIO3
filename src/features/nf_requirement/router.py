from typing import Annotated

from fastapi import APIRouter, Depends, status

from src.core.schemas import KioRequest, KioResponse
from src.features.nf_requirement.controller import NFRequirementController
from src.features.nf_requirement.schemas import (
    GenerateNFRequirementsIn,
    NFRequirementsOut,
)

router = APIRouter(prefix="/nf-requirements", tags=["NF Requirements"])
NFRequirementControllerDep = Annotated[
    NFRequirementController, Depends(NFRequirementController)
]


@router.post(
    "/",
    response_model=KioResponse[NFRequirementsOut],
    status_code=status.HTTP_201_CREATED,
)
async def post_generate_nf_requirements(
    request: KioRequest[GenerateNFRequirementsIn],
    nf_requirement_controller: NFRequirementControllerDep,
) -> KioResponse[NFRequirementsOut]:
    return await nf_requirement_controller.post_generate_nf_requirements(request)
