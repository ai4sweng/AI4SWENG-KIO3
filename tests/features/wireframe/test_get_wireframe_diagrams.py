import json
import zipfile
from collections.abc import Callable
from io import BytesIO
from typing import Any

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from tests.features.wireframe.factories import (
    FakeWireframeLLM,
    make_requirement_payload,
    make_user_story_payload,
)

pytestmark = pytest.mark.usefixtures("wireframe_repo")


def generate(client: TestClient) -> dict[str, Any]:
    """Generate a run of ``make_skeleton`` and return the response data."""
    body = {
        "payload": {
            "requirements": [make_requirement_payload()],
            "user_stories": [make_user_story_payload()],
            "llm": {"provider": "openai", "model": "gpt-5.4-mini"},
        }
    }
    return client.post("/wireframes/", json=body).json()["data"]


def is_png(content: bytes) -> bool:
    image = Image.open(BytesIO(content))
    return image.format == "PNG" and image.width > 0 and image.height > 0


def test_the_zip_holds_a_manifest_and_one_png_per_diagram(
    make_client: Callable[..., TestClient],
) -> None:
    client = make_client(llm=FakeWireframeLLM())
    data = generate(client)
    run_id = data["run_id"]

    response = client.get(f"/wireframes/{run_id}/diagrams")

    assert response.status_code == 200
    assert response.headers["content-type"] == "application/zip"
    disposition = response.headers["content-disposition"]
    assert disposition == f'attachment; filename="wireframe-{run_id}-diagrams.zip"'
    archive = zipfile.ZipFile(BytesIO(response.content))
    assert archive.namelist() == [
        "manifest.json",
        "site-map.png",
        "journey-jrn-1.png",
    ]
    manifest = json.loads(archive.read("manifest.json"))
    assert manifest["run_id"] == run_id
    assert manifest["diagrams"] == [
        {
            "id": diagram["id"],
            "view": diagram["view"],
            "title": diagram["title"],
            "description": diagram["description"],
            "file": f"{diagram['id']}.png",
        }
        for diagram in data["diagrams"]
    ]
    assert all(is_png(archive.read(entry["file"])) for entry in manifest["diagrams"])


def test_the_zip_is_the_same_on_every_request(
    make_client: Callable[..., TestClient],
) -> None:
    client = make_client(llm=FakeWireframeLLM())
    run_id = generate(client)["run_id"]

    first = client.get(f"/wireframes/{run_id}/diagrams").content
    second = client.get(f"/wireframes/{run_id}/diagrams").content

    assert first == second


def test_the_url_of_each_diagram_serves_the_image_in_the_zip(
    make_client: Callable[..., TestClient],
) -> None:
    client = make_client(llm=FakeWireframeLLM())
    data = generate(client)
    archive = zipfile.ZipFile(
        BytesIO(client.get(f"/wireframes/{data['run_id']}/diagrams").content)
    )

    for diagram in data["diagrams"]:
        response = client.get(diagram["url"])

        assert response.status_code == 200
        assert response.headers["content-type"] == "image/png"
        assert response.headers["content-disposition"].startswith("inline;")
        assert response.content == archive.read(f"{diagram['id']}.png")


def test_an_unknown_diagram_is_not_found_in_json(
    make_client: Callable[..., TestClient],
) -> None:
    client = make_client(llm=FakeWireframeLLM())
    run_id = generate(client)["run_id"]

    response = client.get(f"/wireframes/{run_id}/diagrams/audit")

    assert response.status_code == 404
    assert response.headers["content-type"].startswith("application/json")
    assert response.json()["details"] == {"run_id": run_id, "diagram_id": "audit"}


@pytest.mark.parametrize(
    "path", ["/wireframes/missing/diagrams", "/wireframes/missing/diagrams/site-map"]
)
def test_the_diagrams_of_an_unknown_run_are_not_found_in_json(
    make_client: Callable[..., TestClient], path: str
) -> None:
    client = make_client()

    response = client.get(path)

    assert response.status_code == 404
    assert response.json()["details"] == {"run_id": "missing"}
