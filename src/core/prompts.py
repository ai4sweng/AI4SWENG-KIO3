from pathlib import Path

from jinja2 import Environment, FileSystemLoader


def get_prompt_render(prompts_dir: Path):
    env = Environment(
        loader=FileSystemLoader(str(prompts_dir)),
        keep_trailing_newline=True,
    )

    def render(template_name: str, **context: object) -> str:
        return env.get_template(template_name).render(**context)

    return render
