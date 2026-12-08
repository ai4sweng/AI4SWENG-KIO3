from anyio import to_thread

from src.core.config import Config
from src.core.exceptions.base import ValidationException
from src.features.wireframe.engine.services import execute_pipeline
from src.features.wireframe.schemas import GenerateWireframesIn, GenerateWireframesOut
from src.services.llms.groq import GROQ_OPENAI_BASE_URL

# Model used when neither the request nor config names one. The engine's
# huggingface client is left out: its libraries (torch, transformers,
# xgrammar) are not dependencies of this project.
_DEFAULT_MODELS: dict[str, str] = {
    "openai": "gpt-5.4-mini",
    "gemini": "gemini-2.5-flash",
    "groq": "openai/gpt-oss-20b",
    "ollama": "ministral-3:8b",
}


class GenerateWireframesHandler:
    def __init__(self, config: Config) -> None:
        self.config = config

    async def handle(self, request: GenerateWireframesIn) -> GenerateWireframesOut:
        configured_provider = _normalize(
            self.config.WIREFRAME_PROVIDER or self.config.LLM_PROVIDER
        )
        provider = _normalize(request.provider or configured_provider)
        if provider not in _DEFAULT_MODELS:
            raise ValidationException(
                message=f"Provider {provider} is unsupported!",
                details={"allowed": list(_DEFAULT_MODELS)},
            )

        model = request.model
        if not model and provider == configured_provider:
            if self.config.WIREFRAME_MODEL:
                model = self.config.WIREFRAME_MODEL
            elif self.config.WIREFRAME_PROVIDER is None:
                model = self.config.LLM_MODEL

        api_key = request.api_key or self._api_key(provider)
        self._validate_api_key(provider, api_key)

        base_url = request.base_url or self._base_url(provider)

        resolved = request.model_copy(
            update={
                "provider": provider,
                "model": model or _DEFAULT_MODELS[provider],
                "api_key": api_key,
                "base_url": base_url,
            }
        )
        artifacts = await to_thread.run_sync(execute_pipeline, resolved)
        return GenerateWireframesOut.model_validate(artifacts)

    def _api_key(self, provider: str) -> str | None:
        keys: dict[str, str | None] = {
            "openai": self.config.OPENAI_API_KEY,
            "gemini": self.config.GEMINI_API_KEY,
            "groq": self.config.GROQ_API_KEY,
            "ollama": None,
        }
        return keys[provider]

    def _base_url(self, provider: str) -> str | None:
        if provider == "groq":
            return GROQ_OPENAI_BASE_URL
        if provider == "ollama":
            return f"{self.config.OLLAMA_BASE_URL.rstrip('/')}/v1"
        return None

    def _validate_api_key(self, provider: str, api_key: str | None) -> None:
        if api_key or provider == "ollama":
            return
        env_var = {
            "openai": "OPENAI_API_KEY",
            "gemini": "GEMINI_API_KEY",
            "groq": "GROQ_API_KEY",
        }[provider]
        label = provider.capitalize() if provider != "openai" else "OpenAI"
        raise ValidationException(
            message=f"{label} needs an API key: set {env_var} or pass api_key.",
            details={"provider": provider},
        )


def _normalize(provider: str) -> str:
    return provider.lower().strip()
