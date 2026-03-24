from src.services.interfaces import ILLM


class LLM(ILLM):
    def __init__(self) -> None:
        pass

    async def generate(self, prompt: str) -> str:
        return f"mock LLM response for prompt {prompt}"
