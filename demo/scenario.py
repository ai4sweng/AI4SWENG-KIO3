import tomllib
from dataclasses import dataclass
from pathlib import Path

DEFAULT_SCENARIO = Path(__file__).parent / "scenario.toml"


@dataclass(frozen=True)
class OwnStory:
    id: str
    text: str


@dataclass(frozen=True)
class Scenario:
    title: str
    brief: str
    main_prompt: str
    own_stories_prompt: str
    off_topic_prompt: str
    audience_examples: list[str]
    own_stories: list[OwnStory]

    @property
    def paragraphs(self) -> list[str]:
        return [p.strip() for p in self.brief.split("\n\n") if p.strip()]


def load_scenario(path: Path = DEFAULT_SCENARIO) -> Scenario:
    raw = tomllib.loads(path.read_text(encoding="utf-8"))
    prompts = raw["prompts"]
    return Scenario(
        title=raw["title"],
        brief=raw["brief"].strip(),
        main_prompt=prompts["main"],
        own_stories_prompt=prompts["own_stories"],
        off_topic_prompt=prompts["off_topic"],
        audience_examples=list(prompts.get("audience_examples", [])),
        own_stories=[OwnStory(**story) for story in raw["own_stories"]],
    )
