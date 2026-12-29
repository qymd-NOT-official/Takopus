from io import BytesIO

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from PIL import Image

from panel.sword_portraits import create_portrait_router
from touken.sword_archive import _portrait_no
from touken.sword_db import find_game_sword


@pytest.fixture
def client(tmp_path):
    app = FastAPI()
    originals = tmp_path / "builtin"
    originals.mkdir()
    (originals / "0003_普_三日月宗近.png").touch()
    app.include_router(create_portrait_router(tmp_path / "portraits", originals))
    return TestClient(app, base_url="http://testserver/api/sword-portraits/")


def test_local_override_is_shared_and_versioned(client):
    buf = BytesIO()
    Image.new("RGB", (600, 300), "blue").save(buf, "JPEG")
    assert client.get("").json() == {"builtin": [3], "local": {}}
    headers = {"x-portrait-version": "", "origin": "http://testserver"}
    result = client.post("3", content=buf.getvalue(), headers=headers)
    revision = result.json()["version"]
    assert client.get("?server=jp").json()["local"] == {"3": revision}
    saved = client.get("3").content
    with Image.open(BytesIO(saved)) as image:
        assert image.format == "PNG"
        assert image.size == (160, 80)
    assert client.post("3", content=buf.getvalue(), headers=headers).status_code == 409
    headers["x-portrait-version"] = revision
    assert client.post("3", content=b"not an image", headers=headers).status_code == 400
    assert client.get("3").content == saved
    assert client.post("3", content=buf.getvalue(), headers=headers).status_code == 200
    assert client.get("4").status_code == 404


def test_reject_wrong_origin_number_and_size(client):
    assert client.get("", headers={"origin": "https://other.example"}).status_code == 403
    assert client.get("3", headers={"sec-fetch-site": "cross-site"}).status_code == 403
    headers = {"x-portrait-version": ""}
    assert client.post("0", headers=headers).status_code == 400
    assert client.post("10000", headers=headers).status_code == 400
    assert client.post("3", content=b"x" * 5242881, headers=headers).status_code == 413
    assert not client.get("").json()["local"]


@pytest.mark.parametrize("no", [3, 4, 107, 108, 109, 110, 111, 112, 113, 114, 115])
def test_form_and_stage(no):
    catalog, _, form = find_game_sword(no)
    entry = {"sword_catalog_id": catalog, "portrait_no": no}
    assert _portrait_no(entry, form) == no
    assert _portrait_no(entry, "unknown") is None
    assert _portrait_no(entry, "ambiguous") is None


def test_override_and_uncertain_stage():
    entry = {"sword_catalog_id": find_game_sword(3)[0], "portrait_no": 3}
    assert _portrait_no(entry, "kiwame") is None
    assert _portrait_no(dict(entry, form_overridden=True), "kiwame") == 4
    assert _portrait_no({"sword_catalog_id": find_game_sword(107)[0]}, "normal") is None
    assert _portrait_no({"sword_catalog_id": None}, "normal") is None
