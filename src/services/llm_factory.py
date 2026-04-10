from src.core.config import ConfigDep
from src.core.exceptions.base import ValidationException
from src.services.interfaces import ILLM, ILLMFactory
from src.services.llms.openai import OpenAILLM

_SUPPORTED_PROVIDERS = ["openai"]


class LLMFactory(ILLMFactory):
    def __init__(self, config: ConfigDep) -> None:
        self.config = config

    def get(self, provider: str, model: str) -> ILLM:
        match provider.lower().strip():
            case "openai":
                return OpenAILLM(self.config.OPENAI_API_KEY, model)
            case _:
                raise ValidationException(
                    message=f"Provider {provider} is unsupported!",
                    details={"allowed": _SUPPORTED_PROVIDERS},
                )
