import asyncio

from src.features.wireframe.domain_models.requirements import FormalRequirement
from src.features.wireframe.domain_models.user_stories import FormalUserStory
from src.features.wireframe.services.skeleton import generate_skeleton
from src.features.wireframe.structured_output import WireframeSkeletonSpec
from tests.features.wireframe.factories import make_redundant_flow, make_shop_skeleton


class FakeLLM:
    def __init__(self, skeleton: WireframeSkeletonSpec) -> None:
        self.skeleton = skeleton
        self.prompt = ""

    async def generate_structured(self, prompt, response_format):
        self.prompt = prompt
        assert response_format is WireframeSkeletonSpec
        return self.skeleton


def test_generate_skeleton_builds_its_own_prompt():
    requirements = [
        FormalRequirement(
            ref="REQ-001",
            title="Log in",
            description="Users can log in.",
        )
    ]
    user_stories = [FormalUserStory(id="US-001", text="Users access their account.")]
    expected = WireframeSkeletonSpec(app_name="Test application")
    llm = FakeLLM(expected)

    skeleton = asyncio.run(generate_skeleton(llm, requirements, user_stories, []))

    assert skeleton == expected
    assert "REQ-001" in llm.prompt
    assert "US-001" in llm.prompt
    assert "WireframeSkeletonSpec" in llm.prompt


def test_the_generated_skeleton_has_no_flows_that_repeat_its_navigation():
    expected = make_shop_skeleton()
    llm = FakeLLM(
        expected.model_copy(update={"flows": [*expected.flows, make_redundant_flow()]})
    )

    skeleton = asyncio.run(generate_skeleton(llm, [], [], []))

    assert skeleton.flows == expected.flows
