from typing import Annotated

from fastapi import APIRouter, Depends, status

from src.core.schemas import KioRequest, KioResponse
from src.features.requirement.controller import RequirementController
from src.features.requirement.schemas import (
    GenerateRequirementsIn,
    GenerateRequirementsOut,
)

router = APIRouter(prefix="/requirements", tags=["Requirements"])
RequirementControllerDep = Annotated[
    RequirementController, Depends(RequirementController)
]


@router.post(
    "/",
    response_model=KioResponse[GenerateRequirementsOut],
    status_code=status.HTTP_201_CREATED,
)
async def post_generate_requirements(
    request: KioRequest[GenerateRequirementsIn],
    requirement_controller: RequirementControllerDep,
) -> KioResponse[GenerateRequirementsOut]:
    return await requirement_controller.post_generate_requirements(request)


# @router.post(
#     "/evaluate",
#     response_model=KioResponse[EvaluateUserStoriesAggregateOut],
#     status_code=status.HTTP_200_OK,
# )
# async def post_evaluate_user_stories(
#     request: KioRequest[EvaluateUserStoriesIn],
#     user_story_controller: UserStoryControllerDep,
# ) -> KioResponse[EvaluateUserStoriesAggregateOut]:
#     return await user_story_controller.post_evaluate_user_stories(request)
