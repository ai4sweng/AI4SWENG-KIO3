"""
openai_strict.py
────────────────
Adapt the WireframeSpec JSON Schema to OpenAI strict structured outputs.

OpenAI strict mode requires every object to list all its properties in
`required` with `additionalProperties: false`, and forbids keywords next to a
`$ref`. The adapted schema keeps the WireframeSpec contract: properties that
are optional become nullable, and `drop_nulls` removes those nulls from the
response so the model defaults apply, as they do for the other providers.
"""

from __future__ import annotations

import json
from typing import Any

# Keywords whose values are data, not sub-schemas.
_VALUE_KEYWORDS = {"default", "examples", "enum", "const"}


def to_strict_schema(schema: dict[str, Any]) -> dict[str, Any]:
    """Return a copy of `schema` that OpenAI accepts with `strict: true`."""
    return _strict(schema)


def drop_nulls(raw: str) -> str:
    """Remove the nulls of a strict-mode response so model defaults apply."""
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        # Leave unparseable output to the pipeline's own error handling.
        return raw
    return json.dumps(_without_nulls(data), ensure_ascii=False)


def _strict(node: Any) -> Any:
    if isinstance(node, list):
        return [_strict(item) for item in node]
    if not isinstance(node, dict):
        return node

    if "$ref" in node and len(node) > 1:
        # `$ref` cannot have siblings: wrap it to keep its description.
        siblings = {k: _strict_value(k, v) for k, v in node.items() if k != "$ref"}
        return {"anyOf": [{"$ref": node["$ref"]}], **siblings}

    strict = {key: _strict_value(key, value) for key, value in node.items()}
    properties = strict.get("properties")
    if isinstance(properties, dict):
        required = set(node.get("required", []))
        for name, sub_schema in properties.items():
            if name not in required:
                properties[name] = _nullable(sub_schema)
        strict["required"] = list(properties)
        strict["additionalProperties"] = False
    return strict


def _strict_value(key: str, value: Any) -> Any:
    if key in _VALUE_KEYWORDS:
        return value
    if key in ("properties", "$defs"):
        return {name: _strict(sub_schema) for name, sub_schema in value.items()}
    return _strict(value)


def _nullable(schema: dict[str, Any]) -> dict[str, Any]:
    if "anyOf" in schema:
        return {**schema, "anyOf": [*schema["anyOf"], {"type": "null"}]}
    return {"anyOf": [schema, {"type": "null"}]}


def _without_nulls(value: Any) -> Any:
    if isinstance(value, dict):
        return {k: _without_nulls(v) for k, v in value.items() if v is not None}
    if isinstance(value, list):
        return [_without_nulls(item) for item in value]
    return value
