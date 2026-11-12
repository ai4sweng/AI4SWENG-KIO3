from collections.abc import Callable
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from main import app
from src.features.wireframe.handlers import generate_wireframes
from src.services.repositories.wireframe_repository import WireframeRepository
from tests.features.wireframe.factories import InMemoryWireframeRepository


@pytest.fixture(autouse=True)
def development_output_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Keep the temporary development output of every run out of the repository."""
    target = tmp_path / "wireframes"
    monkeypatch.setattr(generate_wireframes, "DEVELOPMENT_OUTPUT_DIR", target)
    return target


@pytest.fixture
def wireframe_repo(
    make_client: Callable[..., TestClient],
) -> InMemoryWireframeRepository:
    """Replace the database repository of the API with an in-memory one."""
    # make_client clears every override when the test ends.
    repo = InMemoryWireframeRepository()
    app.dependency_overrides[WireframeRepository] = lambda: repo
    return repo
