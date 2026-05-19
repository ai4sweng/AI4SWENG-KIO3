from litellm import acompletion
from loguru import logger
from pydantic import BaseModel

from src.services.interfaces import ILLM


class OpenAILLM(ILLM):
    def __init__(self, api_key: str, model: str) -> None:
        self.api_key = api_key
        self.model = model

    async def generate(self, prompt: str) -> str:
        messages = [{"content": prompt, "role": "user"}]
        logger.debug("prompt: {}", prompt)
        response = await acompletion(self.model, messages, api_key=self.api_key)
        content = response.choices[0].message.content  # type: ignore
        logger.debug("content: {}", content)
        return str(content)

    async def generate_structured[T: BaseModel](
        self, prompt: str, response_format: type[T]
    ) -> T:
        messages = [{"content": prompt, "role": "user"}]
        logger.debug("prompt: {}", prompt)
        response = await acompletion(
            self.model,
            messages,
            api_key=self.api_key,
            response_format=response_format,
        )
        # TODO Handle error when content is None
        parsed_response = response_format.model_validate_json(
            response.choices[0].message.content  # type: ignore
        )
        logger.debug("parsed_response: {}", parsed_response)
        return parsed_response
