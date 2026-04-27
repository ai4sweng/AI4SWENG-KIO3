from pathlib import Path

from jinja2 import Environment, FileSystemLoader

_prompts_dir = Path(__file__).parent

_env = Environment(loader=FileSystemLoader(str(_prompts_dir)))


def build_prompt(domain: str, context: dict) -> str:
    template_name = "base_prompt.md" if domain == "base" else f"{domain}_prompt.md"
    template = _env.get_template(template_name)
    return template.render(**context)


__all__ = ["build_prompt"]
