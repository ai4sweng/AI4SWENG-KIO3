from typing import Annotated

from fastapi import APIRouter, Depends, status

from src.core.schemas import KioRequest, KioResponse
from src.features.user_story.controller import UserStoryController
from src.features.user_story.schemas import (
    EvaluateUserStoriesAggregateOut,
    EvaluateUserStoriesIn,
    GenerateAcceptanceCriteriaIn,
    GenerateAcceptanceCriteriaOut,
    GenerateUserStoriesIn,
    GenerateUserStoriesOut,
)

router = APIRouter(prefix="/user-stories", tags=["User Stories"])
UserStoryControllerDep = Annotated[UserStoryController, Depends(UserStoryController)]


@router.post(
    "/",
    response_model=KioResponse[GenerateUserStoriesOut],
    status_code=status.HTTP_201_CREATED,
)
async def post_generate_user_stories(
    request: KioRequest[GenerateUserStoriesIn],
    user_story_controller: UserStoryControllerDep,
) -> KioResponse[GenerateUserStoriesOut]:
    return await user_story_controller.post_generate_user_stories(request)


@router.post(
    "/{user_story_id}/acceptance-criteria",
    response_model=KioResponse[GenerateAcceptanceCriteriaOut],
    status_code=status.HTTP_200_OK,
)
async def post_generate_acceptance_criteria(
    user_story_id: int,
    request: KioRequest[GenerateAcceptanceCriteriaIn],
    user_story_controller: UserStoryControllerDep,
) -> KioResponse[GenerateAcceptanceCriteriaOut]:
    return await user_story_controller.post_generate_acceptance_criteria(
        user_story_id, request
    )


@router.post(
    "/evaluate",
    response_model=KioResponse[EvaluateUserStoriesAggregateOut],
    status_code=status.HTTP_200_OK,
)
async def post_evaluate_user_stories(
    request: KioRequest[EvaluateUserStoriesIn],
    user_story_controller: UserStoryControllerDep,
) -> KioResponse[EvaluateUserStoriesAggregateOut]:
    return await user_story_controller.post_evaluate_user_stories(request)
