from typing import Any

from litellm import acompletion
from loguru import logger
from pydantic import BaseModel

from src.core import tracing
from src.services.interfaces import ILLM


def _usage(response: Any) -> dict[str, int]:
    usage = getattr(response, "usage", None)
    if usage is None:
        return {}
    return {
        "input_tokens": usage.prompt_tokens,
        "output_tokens": usage.completion_tokens,
    }


class OpenAILLM(ILLM):
    def __init__(self, api_key: str, model: str) -> None:
        self.api_key = api_key
        self.model = model

    async def generate(self, prompt: str) -> str:
        messages = [{"content": prompt, "role": "user"}]
        logger.debug("prompt: {}", prompt)
        with tracing.llm_call(self.model, "text") as call:
            response = await acompletion(self.model, messages, api_key=self.api_key)
            call.update(_usage(response))
        content = response.choices[0].message.content  # type: ignore
        logger.debug("content: {}", content)
        return str(content)

    async def generate_structured[T: BaseModel](
        self, prompt: str, response_format: type[T]
    ) -> T:
        messages = [{"content": prompt, "role": "user"}]
        logger.debug("prompt: {}", prompt)
        with tracing.llm_call(self.model, response_format.__name__) as call:
            response = await acompletion(
                self.model,
                messages,
                api_key=self.api_key,
                response_format=response_format,
            )
            call.update(_usage(response))
        # TODO Handle error when content is None
        parsed_response = response_format.model_validate_json(
            response.choices[0].message.content  # type: ignore
        )
        logger.debug("parsed_response: {}", parsed_response)
        return parsed_response
