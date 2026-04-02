from typing import Annotated

from fastapi import APIRouter, Depends, status

from src.features.user_story.controller import UserStoryController
from src.features.user_story.schemas import (
    EvaluateUserStoriesAggregateOut,
    EvaluateUserStoriesIn,
    GenerateUserStoriesIn,
    GenerateUserStoriesOut,
)

router = APIRouter(prefix="/user-stories", tags=["User Stories"])
UserStoryControllerDep = Annotated[UserStoryController, Depends(UserStoryController)]


@router.post(
    "/",
    response_model=GenerateUserStoriesOut,
    status_code=status.HTTP_201_CREATED,
)
async def post_generate_user_stories(
    request: GenerateUserStoriesIn,
    user_story_controller: UserStoryControllerDep,
) -> GenerateUserStoriesOut:
    return await user_story_controller.post_generate_user_stories(request)


@router.post(
    "/evaluate",
    response_model=EvaluateUserStoriesAggregateOut,
    status_code=status.HTTP_200_OK,
)
async def post_evaluate_user_stories(
    request: EvaluateUserStoriesIn,
    user_story_controller: UserStoryControllerDep,
) -> EvaluateUserStoriesAggregateOut:
    return await user_story_controller.post_evaluate_user_stories(request)
