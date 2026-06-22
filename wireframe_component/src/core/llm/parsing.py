"""
parsing.py
──────────
Extract JSON from raw LLM responses.
Identical logic to ArchPlanner's parsing.py — reused verbatim.
"""
from __future__ import annotations

import json
import re
from typing import Any


def extract_json(text: str) -> Any:
    """
    Extract and parse JSON from a raw LLM response string.

    Strategy (in order):
    1. Look for a ```json ... ``` markdown code fence.
    2. Fall back to parsing the whole text as JSON.
    3. If that fails, scan for the first '{' and last '}' and try parsing the slice.
    4. Raise ValueError if all attempts fail.
    """
    # 1. Markdown code fence
    match = re.search(r"```json\s*(.*?)\s*```", text, re.DOTALL)
    json_str = match.group(1) if match else text.strip()

    # 2. Direct parse
    try:
        return json.loads(json_str)
    except json.JSONDecodeError:
        pass

    # 3. Brace scan
    start = json_str.find("{")
    end = json_str.rfind("}")
    if start != -1 and end != -1:
        try:
            return json.loads(json_str[start : end + 1])
        except json.JSONDecodeError:
            pass

    raise ValueError(f"Failed to extract valid JSON from LLM response: {text[:200]}...")
