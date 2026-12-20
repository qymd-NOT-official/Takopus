from copy import deepcopy
from types import SimpleNamespace
import time

import numpy as np
import pytest

from panel import bench_troops as bench
from touken.flow_control import FlowAborted
from touken.flows import bench_troops as ui


@pytest.mark.parametrize("extra", [None, "御守", "全部", "部队五", "马匹", "宝物", "disabled", "unknown"])
def test_exact_scope(monkeypatch, extra):
    frame = np.zeros((720, 1280, 3), dtype=np.uint8)
    labels = [(name, x, y, .99) for name, (x, y) in ui._BUTTONS.items()]
    if extra == "unknown":
        labels.pop()
    labels.extend([("装备解除", 640, 90, .99), ("确定", 640, 605, .99)])
    monkeypatch.setattr(ui.cn_ocr, "read_region", lambda *_: labels)
    clicks = []
    monkeypatch.setattr(ui, "_click", lambda _, x, y: clicks.append((x, y)))
    for name, (x, y) in {**ui._BUTTONS, "确定": (640, 605)}.items():
        if name in ("刀装", "部队以外", "确定", extra):
            frame[y-12:y+12, x-74:x+74] = (21, 170, 130)
    if extra == "disabled":
        frame[590:620] = 180
    device = SimpleNamespace(screenshot=lambda **_: frame)
    if extra:
        with pytest.raises(FlowAborted):
            ui.submit_scope(device)
        assert not clicks
    else:
        ui.submit_scope(device)
        assert clicks == [(640, 605)]


@pytest.mark.parametrize("case", ["ok", "changed", "horse", "timeout", "enough"])
def test_recover_once(monkeypatch, case):
    teams = {n: dict.fromkeys("123456") for n in "12345"}
    teams["1"]["1"] = "1"
    row = dict.fromkeys(bench._KEYS)
    body = dict(sword={"1": row, "2": dict(row, equip_serial_id1="7", horse_serial_id=20)},
                party=teams, equip={"7": dict(serial_id="7", equip_id=30)})
    after = deepcopy(body)
    after["sword"]["2"]["equip_serial_id1"] = None
    if case == "horse":
        after["sword"]["2"]["horse_serial_id"] = None
    event = dict(endpoint="/equip/removetype", direction="S->C", status=200, payload=dict(after, status=0))
    sent = dict(event, direction="C->S")
    responses = iter([[sent], [sent, event]])
    monkeypatch.setattr(bench, "available_events", lambda _: [sent] if case == "timeout" else next(responses))
    monkeypatch.setattr(bench.youzu_log, "_event_epoch", lambda _: time.time())
    monkeypatch.setattr(bench.time, "sleep", lambda _: None)
    monkeypatch.setattr(bench, "plan_gear", lambda swords, *_a, **_k:
                        ([], ["缺"] if case != "enough" and swords["2"]["equip_serial_id1"] else [], []))
    calls = []
    monkeypatch.setattr(ui, "choose_scope", lambda _: calls.append("select"))
    monkeypatch.setattr(ui, "submit_scope", lambda _: calls.append("submit"))
    key = bench._released(body["sword"], teams, body["equip"].values(), ["1"])[1]["key"]
    request = dict(targets=["1"], horses=False, release="old" if case == "changed" else key)
    stream = bench.recover(SimpleNamespace(device=None), body, teams, ["1"], request, {})
    if case in ("changed", "horse", "timeout"):
        with pytest.raises(FlowAborted):
            list(stream)
    elif case == "enough":
        assert list(stream) == []
    else:
        assert "收回 1 件" in list(stream)[-1]
    assert calls == ([] if case in ("changed", "enough") else ["select", "submit"])
