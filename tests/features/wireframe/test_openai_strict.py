import copy
import json
from collections.abc import Iterator
from types import SimpleNamespace
from typing import Any

import pytest
from pydantic import ValidationError

from src.features.wireframe.engine.llm.client import OpenAIClient
from src.features.wireframe.engine.llm.openai_strict import drop_nulls, to_strict_schema
from src.features.wireframe.engine.models.wireframe_model import WireframeSpec

# A strict-mode style response: every optional field is present, set to null.
_RESPONSE_WITH_NULLS: dict[str, Any] = {
    "spec_id": None,
    "app_name": "ShopLite",
    "description": None,
    "requirements": None,
    "canvas": None,
    "screens": [
        {
            "id": "SCR-001",
            "name": "Login",
            "description": "Entry point for returning customers.",
            "route": "/login",
            "purpose": "auth",
            "color": None,
            "dimensions": None,
            "notes": None,
            "components": [
                {
                    "id": "CMP-001",
                    "type": "form",
                    "label": "Login form",
                    "flow_ref": None,
                    "notes": None,
                    "widgets": [
                        {
                            "id": "CMP-001-01",
                            "type": "button",
                            "label": "Log in",
                            "flow_ref": None,
                            "placeholder": None,
                            "notes": None,
                        }
                    ],
                }
            ],
        }
    ],
    "flows": None,
    "trace_links": None,
}


def _object_schemas(node: Any) -> Iterator[dict[str, Any]]:
    if isinstance(node, dict):
        if "properties" in node:
            yield node
        for key, value in node.items():
            if key not in ("default", "examples", "enum"):
                yield from _object_schemas(value)
    elif isinstance(node, list):
        for item in node:
            yield from _object_schemas(item)


def _ref_nodes(node: Any) -> Iterator[dict[str, Any]]:
    if isinstance(node, dict):
        if "$ref" in node:
            yield node
        for value in node.values():
            yield from _ref_nodes(value)
    elif isinstance(node, list):
        for item in node:
            yield from _ref_nodes(item)


def test_every_object_requires_all_its_properties() -> None:
    schema = to_strict_schema(WireframeSpec.model_json_schema())

    objects = list(_object_schemas(schema))

    assert objects
    for obj in objects:
        assert obj["required"] == list(obj["properties"])
        assert obj["additionalProperties"] is False


def test_refs_have_no_sibling_keywords() -> None:
    schema = to_strict_schema(WireframeSpec.model_json_schema())

    assert all(list(node) == ["$ref"] for node in _ref_nodes(schema))


def test_only_optional_properties_become_nullable() -> None:
    component = to_strict_schema(WireframeSpec.model_json_schema())["$defs"][
        "UIComponent"
    ]["properties"]

    assert {"type": "null"} in component["flow_ref"]["anyOf"]
    assert {"type": "null"} in component["notes"]["anyOf"]
    assert "anyOf" not in component["label"]


def test_the_original_schema_is_left_untouched() -> None:
    schema = WireframeSpec.model_json_schema()
    original = copy.deepcopy(schema)

    to_strict_schema(schema)

    assert schema == original


def test_drop_nulls_restores_the_model_defaults() -> None:
    raw = json.dumps(_RESPONSE_WITH_NULLS)
    with pytest.raises(ValidationError):
        WireframeSpec.model_validate_json(raw)

    spec = WireframeSpec.model_validate_json(drop_nulls(raw))

    assert spec.spec_id == "1.0"
    assert spec.flows == []
    screen = spec.screens[0]
    assert screen.color == "#6366f1"
    assert screen.components[0].flow_ref is None
    assert screen.components[0].widgets[0].placeholder == ""


def test_drop_nulls_keeps_unparseable_output() -> None:
    assert drop_nulls("not json {") == "not json {"


class _FakeCompletions:
    def __init__(self, content: str) -> None:
        self.content = content
        self.kwargs: dict[str, Any] = {}

    def create(self, **kwargs: Any) -> SimpleNamespace:
        self.kwargs = kwargs
        message = SimpleNamespace(content=self.content)
        return SimpleNamespace(choices=[SimpleNamespace(message=message)])


def _client_with(completions: _FakeCompletions) -> OpenAIClient:
    client = OpenAIClient(model_name="gpt-5.4-mini", api_key="sk-test")
    client.client = SimpleNamespace(chat=SimpleNamespace(completions=completions))  # type: ignore[assignment]
    return client


def test_openai_client_sends_a_strict_schema_and_drops_nulls() -> None:
    completions = _FakeCompletions('{"app_name": "ShopLite", "description": null}')
    client = _client_with(completions)

    responses = client.generate_wireframes(
        "prompt", schema=WireframeSpec.model_json_schema()
    )

    assert responses == ['{"app_name": "ShopLite"}']
    json_schema = completions.kwargs["response_format"]["json_schema"]
    assert json_schema["strict"] is True
    assert json_schema["schema"]["additionalProperties"] is False


def test_openai_client_without_constraints_returns_raw_output() -> None:
    completions = _FakeCompletions('```json\n{"app_name": "ShopLite"}\n```')
    client = _client_with(completions)

    responses = client.generate_wireframes("prompt")

    assert responses == ['```json\n{"app_name": "ShopLite"}\n```']
    assert "response_format" not in completions.kwargs
