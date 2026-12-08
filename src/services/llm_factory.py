from src.core.config import ConfigDep
from src.core.exceptions.base import ValidationException
from src.services.interfaces import ILLM, ILLMFactory
from src.services.llms.groq import GroqLLM
from src.services.llms.ollama import OllamaLLM
from src.services.llms.openai import OpenAILLM

_SUPPORTED_PROVIDERS = ["groq", "ollama", "openai"]


class LLMFactory(ILLMFactory):
    def __init__(self, config: ConfigDep) -> None:
        self.config = config

    def get(self, provider: str, model: str) -> ILLM:
        normalized = provider.lower().strip()
        match normalized:
            case "groq":
                if not self.config.GROQ_API_KEY:
                    raise ValidationException(
                        message="Groq requires GROQ_API_KEY to be configured.",
                        details={"provider": normalized},
                    )
                return GroqLLM(self.config.GROQ_API_KEY, model)
            case "ollama":
                return OllamaLLM(self.config.OLLAMA_BASE_URL, model)
            case "openai":
                if not self.config.OPENAI_API_KEY:
                    raise ValidationException(
                        message="OpenAI requires OPENAI_API_KEY to be configured.",
                        details={"provider": normalized},
                    )
                return OpenAILLM(self.config.OPENAI_API_KEY, model)
            case _:
                raise ValidationException(
                    message=f"Provider {provider} is unsupported!",
                    details={"allowed": _SUPPORTED_PROVIDERS},
                )
