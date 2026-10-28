from pathlib import Path

import pytest

from src.features.wireframe.handlers import generate_wireframes


@pytest.fixture(autouse=True)
def development_output_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Keep the temporary development output of every run out of the repository."""
    target = tmp_path / "wireframes"
    monkeypatch.setattr(generate_wireframes, "DEVELOPMENT_OUTPUT_DIR", target)
    return target
