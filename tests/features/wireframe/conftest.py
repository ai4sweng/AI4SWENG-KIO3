from typing import Any

import pytest

from src.features.wireframe import generate_wireframes
from src.features.wireframe.schemas import GenerateWireframesIn
from tests.features.wireframe.factories import ARTIFACTS


@pytest.fixture
def pipeline_calls(monkeypatch: pytest.MonkeyPatch) -> list[GenerateWireframesIn]:
    """Replace the engine pipeline with a stub that records its requests."""
    calls: list[GenerateWireframesIn] = []

    def _execute_pipeline(req: GenerateWireframesIn) -> dict[str, Any]:
        calls.append(req)
        return ARTIFACTS

    monkeypatch.setattr(generate_wireframes, "execute_pipeline", _execute_pipeline)
    return calls
