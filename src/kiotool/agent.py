import importlib
import pkgutil
from dataclasses import dataclass
from functools import cache
from typing import Any, Awaitable, Callable, Literal, ParamSpec, TypeVar

from pydantic import BaseModel
from pydantic_ai import Agent
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.providers.openai import OpenAIProvider

from src.core.config import read_config
from src.services.interfaces import (
    ILLMFactory,
    INFRequirementRepository,
    IRequirementRepository,
    ISession,
    IUserStoryRepository,
)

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


PLANNER_MODEL = "gpt-5.4"


def planner_system_prompt() -> str:
    """The planner's system prompt, listing every registered tool."""
    discover_tools()

    return (
        "You are a planning assistant. Given a user request, produce a "
        "step-by-step plan as a list of tool calls using ONLY the available tools listed below.\n"
        "If you cannot find useful tools for solving the user task, return the `unknown_tool` only.\n\n"
        f"{'\n'.join([f'{t.name}: {t.description}' for t in _TOOL_REGISTRY])}"
    )


@cache
def get_plan_agent() -> Agent[None, Any]:
    """Build the planning agent, lazily and exactly once, after tool discovery."""
    discover_tools()

    _ToolName = Literal[tuple(tool.name for tool in _TOOL_REGISTRY)]

    model = OpenAIChatModel(
        PLANNER_MODEL,
        provider=OpenAIProvider(api_key=read_config().OPENAI_API_KEY),
    )

    return Agent(
        model,
        output_type=list[_ToolName],
        system_prompt=planner_system_prompt(),
    )
