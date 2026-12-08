import pytest

from src.core.exceptions.base import ValidationException
from src.features.wireframe.generate_wireframes import GenerateWireframesHandler
from src.features.wireframe.schemas import GenerateWireframesIn
from tests.features.wireframe.factories import (
    ARTIFACTS,
    make_config,
    make_requirement_in,
)


def _request(**overrides: str) -> GenerateWireframesIn:
    return GenerateWireframesIn(requirements=[make_requirement_in()], **overrides)


@pytest.mark.asyncio
async def test_handle_defaults_to_openai_with_the_config_key(
    pipeline_calls: list[GenerateWireframesIn],
) -> None:
    handler = GenerateWireframesHandler(make_config())

    result = await handler.handle(_request())

    assert result.model_dump() == ARTIFACTS
    [call] = pipeline_calls
    assert (call.provider, call.model, call.api_key) == (
        "openai",
        "gpt-5.4-mini",
        "sk-openai",
    )


@pytest.mark.asyncio
async def test_handle_uses_gemini_when_configured(
    pipeline_calls: list[GenerateWireframesIn],
) -> None:
    config = make_config(WIREFRAME_PROVIDER="gemini", GEMINI_API_KEY="gemini-key")
    handler = GenerateWireframesHandler(config)

    await handler.handle(_request())

    [call] = pipeline_calls
    assert (call.provider, call.model, call.api_key) == (
        "gemini",
        "gemini-2.5-flash",
        "gemini-key",
    )


@pytest.mark.asyncio
async def test_handle_uses_the_configured_model(
    pipeline_calls: list[GenerateWireframesIn],
) -> None:
    handler = GenerateWireframesHandler(make_config(WIREFRAME_MODEL="gpt-5.4"))

    await handler.handle(_request())

    assert pipeline_calls[0].model == "gpt-5.4"


@pytest.mark.asyncio
async def test_handle_ignores_the_configured_model_for_another_provider(
    pipeline_calls: list[GenerateWireframesIn],
) -> None:
    config = make_config(WIREFRAME_MODEL="gpt-5.4", GEMINI_API_KEY="gemini-key")
    handler = GenerateWireframesHandler(config)

    await handler.handle(_request(provider="gemini"))

    [call] = pipeline_calls
    assert (call.provider, call.model) == ("gemini", "gemini-2.5-flash")


@pytest.mark.asyncio
async def test_handle_keeps_the_choices_of_the_request(
    pipeline_calls: list[GenerateWireframesIn],
) -> None:
    handler = GenerateWireframesHandler(make_config())

    await handler.handle(
        _request(provider="OpenAI", model="gpt-4o", api_key="sk-request")
    )

    [call] = pipeline_calls
    assert (call.provider, call.model, call.api_key) == (
        "openai",
        "gpt-4o",
        "sk-request",
    )


@pytest.mark.asyncio
async def test_handle_rejects_gemini_without_a_key(
    pipeline_calls: list[GenerateWireframesIn],
) -> None:
    handler = GenerateWireframesHandler(make_config(WIREFRAME_PROVIDER="gemini"))

    with pytest.raises(ValidationException):
        await handler.handle(_request())

    assert pipeline_calls == []


@pytest.mark.asyncio
@pytest.mark.parametrize("provider", ["mistral", "huggingface"])
async def test_handle_rejects_an_unsupported_provider(
    pipeline_calls: list[GenerateWireframesIn],
    provider: str,
) -> None:
    handler = GenerateWireframesHandler(make_config())

    with pytest.raises(ValidationException) as exc_info:
        await handler.handle(_request(provider=provider))

    assert exc_info.value.details == {"allowed": ["openai", "gemini", "groq", "ollama"]}
    assert pipeline_calls == []


@pytest.mark.asyncio
async def test_handle_inherits_groq_from_default_llm_config(
    pipeline_calls: list[GenerateWireframesIn],
) -> None:
    config = make_config(
        OPENAI_API_KEY=None,
        WIREFRAME_PROVIDER=None,
        WIREFRAME_MODEL=None,
        LLM_PROVIDER="groq",
        LLM_MODEL="openai/gpt-oss-20b",
        GROQ_API_KEY="gsk-test",
    )
    handler = GenerateWireframesHandler(config)

    await handler.handle(_request())

    [call] = pipeline_calls
    assert (call.provider, call.model, call.api_key, call.base_url) == (
        "groq",
        "openai/gpt-oss-20b",
        "gsk-test",
        "https://api.groq.com/openai/v1",
    )


@pytest.mark.asyncio
async def test_handle_inherits_ollama_without_any_api_key(
    pipeline_calls: list[GenerateWireframesIn],
) -> None:
    config = make_config(
        OPENAI_API_KEY=None,
        GROQ_API_KEY=None,
        WIREFRAME_PROVIDER=None,
        WIREFRAME_MODEL=None,
        LLM_PROVIDER="ollama",
        LLM_MODEL="ministral-3:8b",
        OLLAMA_BASE_URL="http://host.docker.internal:11434/",
    )
    handler = GenerateWireframesHandler(config)

    await handler.handle(_request())

    [call] = pipeline_calls
    assert (call.provider, call.model, call.api_key, call.base_url) == (
        "ollama",
        "ministral-3:8b",
        None,
        "http://host.docker.internal:11434/v1",
    )


@pytest.mark.asyncio
async def test_handle_rejects_groq_without_a_key(
    pipeline_calls: list[GenerateWireframesIn],
) -> None:
    config = make_config(
        OPENAI_API_KEY=None,
        WIREFRAME_PROVIDER="groq",
        GROQ_API_KEY=None,
    )
    handler = GenerateWireframesHandler(config)

    with pytest.raises(ValidationException):
        await handler.handle(_request())

    assert pipeline_calls == []
