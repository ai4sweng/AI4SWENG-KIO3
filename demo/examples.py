import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

DEFAULT_EXAMPLES = Path(__file__).parent / "examples.toml"


@dataclass(frozen=True)
class Example:
    title: str
    prompt: str
    text: str | None = None
    user_stories: list[dict[str, str]] = field(default_factory=list)

    @property
    def payload(self) -> dict[str, Any]:
        """The request body's payload, as sent to POST /agent/."""
        payload: dict[str, Any] = {"prompt": self.prompt}
        if self.text:
            payload["text"] = self.text
        if self.user_stories:
            payload["user_stories"] = self.user_stories
        return payload

    @property
    def paragraphs(self) -> list[str]:
        return [p.strip() for p in (self.text or "").split("\n\n") if p.strip()]


@dataclass(frozen=True)
class Showcase:
    title: str
    examples: list[Example]
    audience_examples: list[str]


_EXAMPLE_KEYS = {"title", "prompt", "text", "user_stories"}


def load_examples(path: Path = DEFAULT_EXAMPLES) -> Showcase:
    raw = tomllib.loads(path.read_text(encoding="utf-8"))
    for number, example in enumerate(raw["examples"], start=1):
        # e.g. a top-level key written after the last [[examples]] lands here
        unknown = set(example) - _EXAMPLE_KEYS
        if unknown:
            raise ValueError(
                f"{path.name}: example {number} has unknown keys {sorted(unknown)}; "
                "top-level keys must come before the first [[examples]]"
            )
    return Showcase(
        title=raw["title"],
        examples=[
            Example(
                title=example["title"],
                prompt=example["prompt"],
                text=(example.get("text") or "").strip() or None,
                user_stories=list(example.get("user_stories", [])),
            )
            for example in raw["examples"]
        ],
        audience_examples=list(raw.get("audience_examples", [])),
    )
