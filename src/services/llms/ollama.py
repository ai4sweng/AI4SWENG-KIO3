from litellm import acompletion
from loguru import logger
from pydantic import BaseModel

from src.services.interfaces import ILLM


class OllamaLLM(ILLM):
    def __init__(self, base_url: str, model: str) -> None:
        self.base_url = base_url.rstrip("/")
        if model.startswith(("ollama_chat/", "ollama/")):
            self.model = model
        else:
            self.model = f"ollama_chat/{model}"

    async def generate(self, prompt: str) -> str:
        messages = [{"content": prompt, "role": "user"}]
        logger.debug("prompt: {}", prompt)
        response = await acompletion(self.model, messages, api_base=self.base_url)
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
            api_base=self.base_url,
            response_format=response_format,
        )
        content = response.choices[0].message.content  # type: ignore
        if not content:
            raise ValueError(
                f"Ollama model '{self.model}' returned empty content for {response_format.__name__}."
            )
        parsed_response = response_format.model_validate_json(content)
        logger.debug("parsed_response: {}", parsed_response)
        return parsed_response
