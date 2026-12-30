from types import SimpleNamespace

import numpy as np
import pytest
from PIL import Image

from touken import first_get as first
from touken.telemetry import TelemetryStore
from touken.log_rewards import log_rewards


@pytest.fixture
def store(tmp_path, monkeypatch):
    monkeypatch.setattr(first.runtime_paths, "DATA_ROOT", tmp_path)
    monkeypatch.setattr(first.runtime_paths, "JP_DATA_DIR", tmp_path / "jp")
    monkeypatch.setattr(first, "_announced", set())
    ledger = TelemetryStore(tmp_path / "telemetry.db")
    yield ledger
    ledger.close()


def test_one_page_for_visual_and_receipt(store, monkeypatch):
    monkeypatch.setenv("MAAMARU_RUN_ID", "a")
    photo = Image.new("RGB", (16, 9), "red")
    assert first.remember("jp", "祢々切丸", photo, "冬季联队战 · 易")
    assert not first.remember("jp", "祢祢切丸", Image.new("RGB", (2, 2)))
    for flag in [True, False, True]:
        store.record_event("sword.obtained", dict(
            source="raid.drop", name="祢祢切丸", is_first_get_sword=flag))
    row, = first.album(store, "jp")
    assert row["name"] == "祢祢切丸" and row["source"] == "冬季联队战 · 易"
    with Image.open(first.photo_path("jp", row["photo"])) as saved:
        assert saved.size == (16, 9)
    assert first.photo_path("cn", row["photo"]) is None
    assert first.photo_path("jp", "../other") is None
    assert len([item for item in log_rewards(store, ["a"])["a"] if item.get("first")]) == 1


def test_multiple_forge_and_unconfirmed_not_first(store, monkeypatch):
    monkeypatch.setenv("MAAMARU_RUN_ID", "b")
    store.record_event("forge.collected", {"swords": [
        {"name": "五虎退", "is_first_get_sword": True},
        {"name": "博多藤四郎", "is_first_get_sword": False}]})
    store.record_event("training.newcomers", {"swords": [{"name": "三日月宗近"}]})
    store.record_event("sword.obtained", {"name": "五虎退", "is_first_get_sword": "False"})
    row, = first.album(store, "cn")
    assert row["name"] == "五虎退" and row["source"] == "锻刀" and row["photo"] is None
    assert log_rewards(store, ["b"])["b"][0]["label"] == "图鉴 +1 · 五虎退"
    assert not any(first.confirmed(v) for v in ("0", "false", "False", 0, None, {}))


@pytest.mark.parametrize("server", ["cn", "jp"])
def test_observe_keeps_colors_and_does_not_repeat(store, server, monkeypatch, capsys):
    device = SimpleNamespace(raid_first_get=[])
    pixels = np.zeros((720, 1280, 3), dtype=np.uint8)
    pixels[270:400, 50:279, 2] = 255
    pixels[400:483, 50:279] = 255
    frame = pixels
    if server == "jp":
        frame = Image.new("RGB", (1508, 1003))
        frame.paste(Image.fromarray(pixels[:, :, ::-1]).resize((1420, 800)), (35, 80))
    monkeypatch.setattr(first, "_recognize", lambda image, jp: "五虎退")
    for _ in range(2):
        first.observe(device, frame, server)
    assert device.raid_first_get == (["五虎退"] if server == "jp" else [])
    assert capsys.readouterr().out.count("图鉴 +1") == 1
    row, = first.album(store, server)
    with Image.open(first.photo_path(server, row["photo"])) as photo:
        assert photo.getpixel((150, 390 if server == "jp" else 310)) == (255, 0, 0)


def test_stamp_and_exact_name_required(monkeypatch):
    from touken import jp_ocr
    for stamp, name, expected in [("初", "祢々切丸", "祢祢切丸"), ("初", "祢々", None), ("", "祢々切丸", None)]:
        results = iter([[(stamp, .99)], [("大太刀", .99), (name, .99)]])
        monkeypatch.setattr(jp_ocr, "read_tokens", lambda crop: next(results))
        assert first._recognize(Image.new("RGB", (1508, 1003))) == expected


@pytest.mark.parametrize("label,expected", [
    ([("大太刀 祢祢切丸", 180, 660, .99)], "祢祢切丸"),
    ([("大太刀", 100, 502, .99), ("祢祢切丸", 250, 507, .99)], "祢祢切丸"),
    ([("大太刀", 100, 502, .99), ("祢祢切丸", 250, 637, .99)], None),
    ([("短刀 祢祢切丸", 180, 660, .99)], None),
])
def test_cn_nameplate_only_joins_same_line(monkeypatch, label, expected):
    from touken import cn_ocr
    results = iter([[("初", 158, 390, .99)], label])
    monkeypatch.setattr(cn_ocr, "read_region", lambda *_: next(results))
    assert first._recognize(None, False) == expected


def test_old_sync_does_not_reannounce(store, capsys):
    first.announce("jp", ["五虎退"], first.time.time() - 3600)
    assert not capsys.readouterr().out
    first.announce("jp", ["五虎退"], first.time.time())
    first.announce("jp", ["五虎退"], first.time.time(), photo=True)
    assert capsys.readouterr().out.count("图鉴 +1") == 1
