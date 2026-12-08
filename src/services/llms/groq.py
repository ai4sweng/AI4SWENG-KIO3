from litellm import acompletion
from loguru import logger
from pydantic import BaseModel

from src.services.interfaces import ILLM

GROQ_OPENAI_BASE_URL = "https://api.groq.com/openai/v1"


class GroqLLM(ILLM):
    def __init__(self, api_key: str, model: str) -> None:
        self.api_key = api_key
        self.model = model if model.startswith("groq/") else f"groq/{model}"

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
        content = response.choices[0].message.content  # type: ignore
        if not content:
            raise ValueError(
                f"Groq model '{self.model}' returned empty content for {response_format.__name__}."
            )
        parsed_response = response_format.model_validate_json(content)
        logger.debug("parsed_response: {}", parsed_response)
        return parsed_response
