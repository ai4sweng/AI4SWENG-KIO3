from collections.abc import Callable

import pytest
from fastapi.testclient import TestClient

from main import app
from src.services.repositories.wireframe_repository import WireframeRepository
from tests.features.wireframe.factories import InMemoryWireframeRepository


@pytest.fixture
def wireframe_repo(
    make_client: Callable[..., TestClient],
) -> InMemoryWireframeRepository:
    """Replace the database repository of the API with an in-memory one."""
    # make_client clears every override when the test ends.
    repo = InMemoryWireframeRepository()
    app.dependency_overrides[WireframeRepository] = lambda: repo
    return repo
