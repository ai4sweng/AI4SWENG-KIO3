from anyio import to_thread

from src.core.config import Config
from src.core.exceptions.base import ValidationException
from src.features.wireframe.engine.services import execute_pipeline
from src.features.wireframe.schemas import GenerateWireframesIn, GenerateWireframesOut

# Model used when neither the request nor WIREFRAME_MODEL names one. The
# engine's huggingface client is left out: its libraries (torch, transformers,
# xgrammar) are not dependencies of this project.
_DEFAULT_MODELS: dict[str, str] = {
    "openai": "gpt-5.4-mini",
    "gemini": "gemini-2.5-flash",
}


class GenerateWireframesHandler:
    def __init__(self, config: Config) -> None:
        self.config = config

    async def handle(self, request: GenerateWireframesIn) -> GenerateWireframesOut:
        configured_provider = _normalize(self.config.WIREFRAME_PROVIDER)
        provider = _normalize(request.provider or configured_provider)
        if provider not in _DEFAULT_MODELS:
            raise ValidationException(
                message=f"Provider {provider} is unsupported!",
                details={"allowed": list(_DEFAULT_MODELS)},
            )

        model = request.model
        if not model and provider == configured_provider:
            model = self.config.WIREFRAME_MODEL

        api_key = request.api_key or self._api_key(provider)
        if provider == "gemini" and not api_key:
            raise ValidationException(
                message="Gemini needs an API key: set GEMINI_API_KEY or pass api_key.",
                details={"provider": provider},
            )

        resolved = request.model_copy(
            update={
                "provider": provider,
                "model": model or _DEFAULT_MODELS[provider],
                "api_key": api_key,
            }
        )
        artifacts = await to_thread.run_sync(execute_pipeline, resolved)
        return GenerateWireframesOut.model_validate(artifacts)

    def _api_key(self, provider: str) -> str | None:
        keys: dict[str, str | None] = {
            "openai": self.config.OPENAI_API_KEY,
            "gemini": self.config.GEMINI_API_KEY,
        }
        return keys[provider]


def _normalize(provider: str) -> str:
    return provider.lower().strip()
