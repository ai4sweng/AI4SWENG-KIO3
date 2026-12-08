import importlib
import pkgutil
from dataclasses import dataclass
from functools import cache
from typing import Any, Awaitable, Callable, Literal, ParamSpec, TypeVar

from pydantic import BaseModel
from pydantic_ai import Agent, NativeOutput
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.providers.ollama import OllamaProvider
from pydantic_ai.providers.openai import OpenAIProvider

from src.core.config import Config, read_config
from src.core.exceptions.base import ValidationException
from src.services.interfaces import (
    ILLMFactory,
    INFRequirementRepository,
    IRequirementRepository,
    ISession,
    IUserStoryRepository,
)
from src.services.llms.groq import GROQ_OPENAI_BASE_URL

P = ParamSpec("P")
R = TypeVar("R")

type AsyncFunc[**P, R] = Callable[P, Awaitable[R]]


@dataclass
class ToolDependencies:
    session: ISession
    llm_factory: ILLMFactory
    user_story_repo: IUserStoryRepository
    requirement_repo: IRequirementRepository
    nf_requirement_repo: INFRequirementRepository


class Tool(BaseModel):
    name: str
    description: str
    fn: AsyncFunc[[ToolDependencies, str], Any]


_TOOL_REGISTRY: list[Tool] = []
TOOL_MAP: dict[str, Tool] = {}

# Tools excluded from planning for the online one-shot text-generation demo.
# Underlying feature code remains intact and can be re-enabled by removing names here.
DISABLED_PLANNER_TOOLS: frozenset[str] = frozenset(
    {
        "refine_user_stories",
        "refine_functional_requirements",
        "retrieve_functional_requirements",
        "refine_non_functional_requirements",
        "retrieve_non_functional_requirements",
        "generate_wireframes",
    }
)


def kiotool(
    name: str, description: str
) -> Callable[
    [AsyncFunc[[ToolDependencies, str], Any]],
    AsyncFunc[[ToolDependencies, str], Any],
]:
    """Register the decorated async function as a tool."""

    def decorator(
        fn: AsyncFunc[[ToolDependencies, str], Any],
    ) -> AsyncFunc[[ToolDependencies, str], Any]:
        tool = Tool(name=name, description=description, fn=fn)
        _TOOL_REGISTRY.append(tool)
        TOOL_MAP[tool.name] = tool
        return fn

    return decorator


@kiotool(
    name="unknown_tool",
    description="A tool to use when no other tool can be identified as suitable for solving a certain task.",
)
async def unknown_tool(deps: ToolDependencies, session_id: str) -> None: ...


def discover_tools() -> None:
    """Import every feature ``tools`` module so their @kiotool decorators run.
    Only registers tools in the feature folder, defined in tools.py (e.g. ``src/features/<feature>/tools.py``)
    """
    import src.features as features_pkg

    for module_info in pkgutil.iter_modules(features_pkg.__path__):
        if not module_info.ispkg:
            continue

        tools_module = f"{features_pkg.__name__}.{module_info.name}.tools"
        try:
            importlib.import_module(tools_module)
        except ModuleNotFoundError as exc:
            # A feature without a `tools` module is fine; re-raise anything else
            # (e.g. a genuine import error *inside* the tools module).
            if exc.name == tools_module:
                continue
            raise


def _build_planner_model(config: Config) -> OpenAIChatModel:
    provider = (config.PLANNER_PROVIDER or config.LLM_PROVIDER).lower().strip()
    model_name = (config.PLANNER_MODEL or config.LLM_MODEL).strip()

    match provider:
        case "groq":
            if not config.GROQ_API_KEY:
                raise ValidationException(
                    message="Groq planner requires GROQ_API_KEY to be configured.",
                    details={"provider": provider},
                )
            return OpenAIChatModel(
                model_name,
                provider=OpenAIProvider(
                    base_url=GROQ_OPENAI_BASE_URL,
                    api_key=config.GROQ_API_KEY,
                ),
            )
        case "ollama":
            return OpenAIChatModel(
                model_name,
                provider=OllamaProvider(
                    base_url=f"{config.OLLAMA_BASE_URL.rstrip('/')}/v1",
                ),
            )
        case "openai":
            if not config.OPENAI_API_KEY:
                raise ValidationException(
                    message="OpenAI planner requires OPENAI_API_KEY to be configured.",
                    details={"provider": provider},
                )
            return OpenAIChatModel(
                model_name,
                provider=OpenAIProvider(api_key=config.OPENAI_API_KEY),
            )
        case _:
            raise ValidationException(
                message=f"Planner provider {provider} is unsupported!",
                details={"allowed": ["groq", "ollama", "openai"]},
            )


@cache
def get_plan_agent() -> Agent[None, Any]:
    """Build the planning agent, lazily and exactly once, after tool discovery."""
    discover_tools()

    active_tools = [
        tool for tool in _TOOL_REGISTRY if tool.name not in DISABLED_PLANNER_TOOLS
    ]
    _ToolName = Literal[tuple(tool.name for tool in active_tools)]

    model = _build_planner_model(read_config())

    return Agent(
        model,
        output_type=NativeOutput(list[_ToolName]),
        system_prompt="You are a planning assistant. Given a user request, produce a "
        "step-by-step plan as a JSON list of tool name strings using ONLY the available tools listed below. "
        "If you cannot find useful tools for solving the user task, return `unknown_tool` only.\n\n"
        f"{'\n'.join([f'{t.name}: {t.description}' for t in active_tools])}",
    )
