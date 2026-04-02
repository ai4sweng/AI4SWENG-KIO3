from litellm import acompletion
from loguru import logger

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
