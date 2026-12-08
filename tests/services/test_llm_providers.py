from typing import Any
from unittest.mock import MagicMock

import pytest

from src.core.config import Config
from src.core.exceptions.base import ValidationException
from src.features.wireframe.engine.llm.client import OpenAIClient
from src.kiotool import agent as agent_module
from src.kiotool.agent import (
    DISABLED_PLANNER_TOOLS,
    _build_planner_model,
    get_plan_agent,
)
from src.services.llm_factory import LLMFactory
from src.services.llms.groq import GROQ_OPENAI_BASE_URL, GroqLLM
from src.services.llms.ollama import OllamaLLM
from src.services.llms.openai import OpenAILLM


def _make_config(**overrides: Any) -> Config:
    base: dict[str, Any] = {
        "LOG_LEVEL": "INFO",
        "API_KEY": "test-api-key",
        "API_KEY_HEADER": "X-API-Key",
        "DATABASE_ADDRESS": "localhost",
        "DATABASE_PORT": 5432,
        "DATABASE_USER": "postgres",
        "DATABASE_PASSWORD": "postgres",
        "DATABASE_NAME": "kio3",
        "LLM_PROVIDER": "groq",
        "LLM_MODEL": "openai/gpt-oss-20b",
        "PLANNER_PROVIDER": None,
        "PLANNER_MODEL": None,
        "GROQ_API_KEY": None,
        "OLLAMA_BASE_URL": "http://localhost:11434",
        "OPENAI_API_KEY": None,
        "GEMINI_API_KEY": None,
        "WIREFRAME_PROVIDER": None,
        "WIREFRAME_MODEL": None,
    }
    return Config.model_construct(**{**base, **overrides})


def test_config_does_not_require_openai_api_key(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    config = Config(
        _env_file=None,  # type: ignore[call-arg]
        LOG_LEVEL="INFO",
        API_KEY="test-key",
        API_KEY_HEADER="X-API-Key",
        DATABASE_ADDRESS="localhost",
        DATABASE_PORT=5432,
        DATABASE_USER="postgres",
        DATABASE_PASSWORD="postgres",
        DATABASE_NAME="kio3",
        GROQ_API_KEY="gsk-test",
    )
    assert config.OPENAI_API_KEY is None
    assert config.LLM_PROVIDER == "groq"
    assert config.LLM_MODEL == "openai/gpt-oss-120b"
    assert config.GROQ_API_KEY == "gsk-test"


def test_llm_factory_builds_groq_and_normalizes_prefix() -> None:
    factory = LLMFactory(_make_config(GROQ_API_KEY="gsk-test"))

    llm = factory.get("groq", "openai/gpt-oss-20b")
    assert isinstance(llm, GroqLLM)
    assert llm.model == "groq/openai/gpt-oss-20b"
    assert llm.api_key == "gsk-test"

    prefixed = factory.get("Groq", "groq/openai/gpt-oss-20b")
    assert isinstance(prefixed, GroqLLM)
    assert prefixed.model == "groq/openai/gpt-oss-20b"


def test_llm_factory_builds_ollama_without_any_api_key() -> None:
    factory = LLMFactory(
        _make_config(OLLAMA_BASE_URL="http://host.docker.internal:11434/")
    )

    llm = factory.get("ollama", "ministral-3:8b")
    assert isinstance(llm, OllamaLLM)
    assert llm.model == "ollama_chat/ministral-3:8b"
    assert llm.base_url == "http://host.docker.internal:11434"

    already_prefixed = factory.get("ollama", "ollama_chat/qwen2.5:7b")
    assert isinstance(already_prefixed, OllamaLLM)
    assert already_prefixed.model == "ollama_chat/qwen2.5:7b"


def test_llm_factory_builds_openai_when_key_present() -> None:
    factory = LLMFactory(_make_config(OPENAI_API_KEY="sk-test"))

    llm = factory.get("openai", "gpt-5.4-mini")
    assert isinstance(llm, OpenAILLM)
    assert llm.model == "gpt-5.4-mini"


def test_llm_factory_rejects_missing_keys_and_unknown_provider() -> None:
    factory = LLMFactory(_make_config())

    with pytest.raises(ValidationException) as groq_exc:
        factory.get("groq", "openai/gpt-oss-20b")
    assert "GROQ_API_KEY" in groq_exc.value.message

    with pytest.raises(ValidationException) as openai_exc:
        factory.get("openai", "gpt-5.4-mini")
    assert "OPENAI_API_KEY" in openai_exc.value.message

    with pytest.raises(ValidationException) as exc_info:
        factory.get("anthropic", "claude-sonnet")
    assert exc_info.value.details == {"allowed": ["groq", "ollama", "openai"]}


def test_build_planner_model_supports_groq_ollama_and_overrides() -> None:
    groq_model = _build_planner_model(
        _make_config(
            LLM_PROVIDER="groq",
            LLM_MODEL="openai/gpt-oss-20b",
            GROQ_API_KEY="gsk-test",
        )
    )
    assert groq_model.model_name == "openai/gpt-oss-20b"
    assert str(groq_model.client.base_url).rstrip("/") == GROQ_OPENAI_BASE_URL

    ollama_model = _build_planner_model(
        _make_config(
            LLM_PROVIDER="ollama",
            LLM_MODEL="ministral-3:8b",
            OLLAMA_BASE_URL="http://host.docker.internal:11434/",
        )
    )
    assert ollama_model.model_name == "ministral-3:8b"
    assert (
        str(ollama_model.client.base_url).rstrip("/")
        == "http://host.docker.internal:11434/v1"
    )

    override_model = _build_planner_model(
        _make_config(
            LLM_PROVIDER="ollama",
            LLM_MODEL="ministral-3:8b",
            PLANNER_PROVIDER="groq",
            PLANNER_MODEL="openai/gpt-oss-120b",
            GROQ_API_KEY="gsk-test",
        )
    )
    assert override_model.model_name == "openai/gpt-oss-120b"


def test_build_planner_model_rejects_missing_key() -> None:
    with pytest.raises(ValidationException) as exc_info:
        _build_planner_model(_make_config(LLM_PROVIDER="groq", GROQ_API_KEY=None))
    assert "GROQ_API_KEY" in exc_info.value.message


def test_plan_agent_excludes_refinements_and_wireframes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        agent_module,
        "read_config",
        lambda: _make_config(LLM_PROVIDER="groq", GROQ_API_KEY="gsk-test"),
    )
    get_plan_agent.cache_clear()
    try:
        agent = get_plan_agent()
        prompt_text = "\n".join(agent._system_prompts)
        for disabled in DISABLED_PLANNER_TOOLS:
            assert f"{disabled}:" not in prompt_text
        for enabled in (
            "generate_user_stories",
            "generate_user_story_acceptance_criteria",
            "evaluate_user_stories",
            "generate_requirements",
            "generate_requirements_acceptance_criteria",
            "generate_nf_requirements",
        ):
            assert f"{enabled}:" in prompt_text
    finally:
        get_plan_agent.cache_clear()


def test_openai_client_non_strict_and_looped_candidates() -> None:
    client = OpenAIClient(
        model_name="openai/gpt-oss-20b",
        api_key="gsk-test",
        base_url=GROQ_OPENAI_BASE_URL,
        schema_mode="json_schema",
        supports_n=False,
    )
    fake_choice = MagicMock()
    fake_choice.message.content = '{"title": "Login", "note": null}'
    fake_response = MagicMock(choices=[fake_choice])
    create = MagicMock(return_value=fake_response)
    client.client.chat.completions.create = create

    results = client.generate_wireframes(
        "prompt",
        n_candidates=2,
        temperature=0.3,
        schema={
            "type": "object",
            "properties": {"title": {"type": "string"}, "note": {"type": "string"}},
            "required": ["title"],
        },
    )

    assert len(results) == 2
    assert results == ['{"title": "Login"}', '{"title": "Login"}']
    assert create.call_count == 2
    for call in create.call_args_list:
        assert call.kwargs["n"] == 1
        assert call.kwargs["response_format"]["json_schema"]["strict"] is False

    groq_client = OpenAIClient(
        model_name="openai/gpt-oss-20b",
        api_key="gsk-test",
        base_url=GROQ_OPENAI_BASE_URL,
        schema_mode="none",
        supports_n=False,
    )
    groq_create = MagicMock(return_value=fake_response)
    groq_client.client.chat.completions.create = groq_create
    groq_client.generate_wireframes(
        "prompt",
        n_candidates=1,
        schema={"type": "object", "properties": {}},
    )
    assert "response_format" not in groq_create.call_args.kwargs
