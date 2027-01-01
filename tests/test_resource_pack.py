import hashlib
import io
import json
import zipfile
from unittest.mock import patch

import pytest

from launcher import app, resource_update as update
from launcher.version import CURRENT_VERSION
from scripts.build_resource_pack import build
from touken import advisor, event_briefing, resource_pack as packs, sword_db

REV = "20270102123000"


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setattr(packs, "ROOT", tmp_path / "packs")
    packs.current.cache_clear()
    yield
    packs.current.cache_clear()


@pytest.fixture
def package(tmp_path):
    return build(REV, tmp_path).read_bytes()


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def change(raw, **changes):
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(raw)) as source, zipfile.ZipFile(out, "w") as z:
        for name in source.namelist():
            if name not in changes:
                z.writestr(name, source.read(name))
        for name, value in changes.items():
            z.writestr(name, value if isinstance(value, bytes) else json.dumps(value))
    return out.getvalue()


def release(raw):
    tag = f"resources-{CURRENT_VERSION}-{REV}"
    name = tag + ".zip"
    asset = dict(name=name, digest="sha256:" + sha(raw), size=len(raw), state="uploaded",
                 browser_download_url=f"https://github.com/{update.REPOSITORY}/releases/download/{tag}/{name}")
    return dict(tag_name=tag, draft=False, prerelease=True, assets=[asset])


def test_launcher_roundtrip(package):
    api = app.Api()
    assert "内置" in api.resource_status()["message"]
    assert "先检查" in api.apply_resources()["message"]
    listing = [dict(tag_name="v9.9.9", draft=False, prerelease=False), release(package)]
    with patch.object(update.urllib.request, "urlopen", side_effect=[
            io.BytesIO(json.dumps(listing).encode()), io.BytesIO(package)]) as get, \
            patch.object(app, "_port_alive", return_value=False):
        assert api.check_resources()["available"]
        assert get.call_count == 1 and not packs.ROOT.exists()
        assert "已更新" in api.apply_resources()["message"]
        assert get.call_count == 2
    packs.current.cache_clear()
    assert packs.current().revision == REV
    assert 3 in packs.current().portraits
    from panel.server import api_journal_avatar
    assert api_journal_avatar(3).body == packs.current().portraits[3]
    assert sword_db.find_by_book_number(0)[1]["book_number"] == 0
    with patch.object(update.urllib.request, "urlopen", return_value=io.BytesIO(json.dumps(listing).encode())):
        assert update.check() is None


def test_display_data_local_overrides_and_rollback(package, tmp_path):
    original = packs.read_pack(package, REV)
    guide = json.loads(original.tables["event_guide.json"])
    guide["entries"][0]["name"] = "测试攻略"
    swords = json.loads(original.tables["swords.json"])
    assert not sword_db.find_by_id(888)
    swords["chars"]["touken_888_new"] = dict(name="新刀", name_zh="新刀", type="太刀", rarity=3, slots=2)
    updated = change(package, **{"event_guide.json": guide, "events_meta.json": {"活动": {"mechanics": "raid", "a": 1, "b": 2}},
                                "swords.json": swords})
    (tmp_path / advisor.EVENTS_META_LOCAL).write_text('{"活动":{"a":5}}', encoding="utf-8")
    packs.install(updated, REV, sha(updated))
    assert event_briefing.load_guide()["entries"][0]["name"] == "测试攻略"
    assert advisor.load_event_cards(tmp_path)["活动"] == {"mechanics": "raid", "a": 5, "b": 2}
    assert sword_db.find_by_id(888)[1]["name"] == "新刀"
    newer = "20270102123001"
    second = change(package, **{"version.txt": f"{CURRENT_VERSION}/{newer}".encode()})
    packs.install(second, newer, sha(second))
    assert packs.current().revision == newer
    (packs.ROOT / f"{newer}-{sha(second)}.zip").write_bytes(b"corrupt")
    packs.current.cache_clear()
    assert packs.current().revision == REV and packs.current().fallback
    (packs.ROOT / f"{REV}-{sha(updated)}.zip").write_bytes(b"corrupt")
    packs.current.cache_clear()
    assert not packs.current().revision and packs.current().fallback
    assert not sword_db.find_by_id(888)


def test_bad_packages_do_not_replace_data(package):
    swords = json.loads(packs.read_pack(package, REV).tables["swords.json"])
    next(iter(swords["chars"].values()))["name"] = "错误身份"
    for raw in (change(package, **{"../bad.exe": b"bad"}), change(package, **{"swords.json": {}}),
                change(package, **{"swords.json": swords}),
                change(package, **{"version.txt": b"old"}), change(package, **{"avatars/0888_普_x.png": b"bad"})):
        with pytest.raises((ValueError, OSError)):
            packs.install(raw, REV, sha(raw))
    with pytest.raises(ValueError):
        packs.install(package, REV, "0" * 64)
    assert not packs.ROOT.exists()


def test_source_size_and_running_panel(package):
    bad = release(package)
    bad["assets"][0]["browser_download_url"] += "?untrusted"
    with patch.object(update.urllib.request, "urlopen", return_value=io.BytesIO(json.dumps([bad]).encode())):
        with pytest.raises(ValueError):
            update.check()
    offer = update.Offer(REV, "https://example.invalid/", len(package), sha(package))
    with patch.object(update.urllib.request, "urlopen", return_value=io.BytesIO(package[:-1])):
        with pytest.raises(ValueError):
            update.download(offer)
    api = app.Api()
    api._resource_offer = offer
    api._panel_ports["jp"] = 18083
    with patch.object(update, "download") as download:
        assert "仍在运行" in api.apply_resources()["message"]
        download.assert_not_called()


def test_version_isolation_and_relocation(package, tmp_path, monkeypatch):
    from touken.data_relocation import relocate_user_data

    source = tmp_path / "old" / "Maamaru"
    folder = source / "resource-packs" / CURRENT_VERSION
    monkeypatch.setattr(packs, "ROOT", folder)
    packs.install(package, REV, sha(package))
    monkeypatch.setenv("MAAMARU_DATA_DIR", "")
    disk = tmp_path / "other"
    relocate_user_data(disk, source_root=source, location_writer=lambda *_: None)
    moved = disk / "Maamaru" / "resource-packs" / CURRENT_VERSION
    assert next(folder.glob("*.zip")).read_bytes() == next(moved.glob("*.zip")).read_bytes() == package
    monkeypatch.setattr(packs, "ROOT", moved)
    packs.current.cache_clear()
    assert packs.current().revision == REV
    monkeypatch.setattr(packs, "ROOT", moved.with_name("9.9.9"))
    packs.current.cache_clear()
    assert not packs.current().revision
