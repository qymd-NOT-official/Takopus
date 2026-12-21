from copy import deepcopy
from types import SimpleNamespace

import numpy as np
import pytest

from panel import training_records as tr
from touken.device_adapter import Point
from touken.flow_control import FlowAborted
from touken.flows.battle import BattleMixin


def order(*ids):
    return dict(zip("123456", list(ids) + [None] * (6 - len(ids))))


def preset(n, positions):
    return dict(preset_no=n, preset_name=f"记录{n}",
                party={k: dict(serial_id=v) for k, v in positions.items()})


@pytest.fixture
def sample(monkeypatch, tmp_path):
    monkeypatch.setattr(tr, "_FILE", tmp_path / "records.json")
    monkeypatch.setattr(tr.player_control, "held", lambda: False)
    plan = dict(team=4, before=order(*"123456"), after=order("7", "2"), rebuild=True,
                changes={"1": {}, "2": {}})
    body = dict(sword={i: dict(level=10) for i in "12345678"}, equip={},
                party={"4": dict(status=1, slot=preset(1, plan["before"])["party"])},
                preset={str(n): preset(n, order()) for n in range(1, 6)})
    return body, plan


def save(body, n, positions):
    record = preset(n, positions)
    body["preset"][str(n)] = record
    tr.remember("a", n, record, tr._snapshot(body, positions))


def test_permissions_and_ownership(sample):
    b, p = sample
    assert tr.choose(b, "a", [], p) is None
    assert tr.choose(b, "a", [1, False, 6], p) is None
    assert tr.choose(b, None, [4, 5], p) is None
    assert tr.choose(b, "a", [5], p)["backup"] is None
    assert tr.choose(b, "a", [5, 4], p)["backup"] == 4
    b["preset"]["4"] = preset(4, p["before"])
    assert tr.choose(b, "a", [4], p) is None
    save(b, 5, p["after"])
    assert tr.choose(b, "a", [4, 5], p)["via"] == p["after"]
    assert tr.choose(b, "other", [5], p) is None
    b["preset"]["5"]["preset_name"] = "我的队伍"
    assert tr.choose(b, "a", [5], p) is None


def test_exact_partial_and_gear_change(sample):
    b, p = sample
    save(b, 5, order("8", "2"))
    assert tr.choose(b, "a", [3, 4, 5], p)["via"] == order("8", "2")
    b["party"]["2"] = dict(slot={"1": dict(serial_id="8")})
    assert tr.choose(b, "a", [5], p)["via"] is None
    save(b, 4, p["after"])
    assert tr.choose(b, "a", [3, 4, 5], p)["slot"] == 4
    b["sword"]["7"]["level"] += 1
    assert tr.choose(b, "a", [4], p)["via"] == p["after"]
    b["sword"]["7"]["equip_serial_id1"] = "111"
    b["equip"]["111"] = {"equip_id": 12}
    assert tr.choose(b, "a", [4], p)["via"] is None
    b["preset"]["4"]["party"]["1"]["serial_id"] = "5"
    assert tr.choose(b, "a", [4], p) is None


def result(value):
    yield from ()
    return value


def test_fast_load_rechecks_live_gear(sample, monkeypatch):
    b, p = sample
    save(b, 5, p["after"])
    p["quick"] = tr.choose(b, "a", [5], p)
    calls = []
    agent = SimpleNamespace(device=None, _select_team_confirmed=lambda _: result(True),
                            _load_team_record_confirmed=lambda _, n: calls.append(n) or True)
    live = deepcopy(b)
    live["party"]["4"]["slot"] = preset(5, p["after"])["party"]
    monkeypatch.setattr(tr, "_scope", lambda _: "a")
    monkeypatch.setattr(tr, "latest_party", lambda *_: live)
    assert "记录5" in list(tr.load(agent, p, 5, p["after"], b))[-1]
    live["sword"]["2"]["item_id"] = "42"
    with pytest.raises(FlowAborted):
        list(tr.load(agent, p, 5, p["after"], b))
    b["preset"]["5"]["preset_name"] = "玩家新记录"
    assert not list(tr.load(agent, p, 5, p["after"], b))
    assert calls == [5, 5]


@pytest.mark.parametrize("tab,action,ok", [(5, "load", True), (4, "load", False), (5, "save", False)])
def test_modal_waits_for_selected_tab_and_correct_action(sample, monkeypatch, tab, action, ok):
    monkeypatch.setattr("touken.flows.battle.time.sleep", lambda _: None)
    frame = np.zeros((720, 1280, 3), dtype=np.uint8)
    coords = {str(n): [1225, 75 + 106*n] for n in range(1, 6)}
    for n, (x, y) in coords.items():
        frame[y-15:y+15, x-23:x-10] = 95 if int(n) == tab else (4, 58, 106)
    calls = []
    tokens = [("部队记录", None), ("是否编入到「部队四」中？", None), ("是", Point(785, 511))]
    reads = iter([[], tokens])
    host = SimpleNamespace(device=SimpleNamespace(screenshot=lambda **_: frame, click=calls.append,
                                                  ocr_all=lambda _: next(reads, tokens)))
    config = dict(records=coords, confirm_ocr_roi=[330, 130, 950, 590])
    assert BattleMixin._confirm_training_record(host, config, action, 5) is ok
    assert len(calls) == int(ok)


def test_first_save_then_reuse_and_manual_override(sample, monkeypatch):
    b, p = sample
    calls = []
    monkeypatch.setattr(tr, "_scope", lambda _: "a")

    def record(_, n):
        calls.append(n)
        b["preset"][str(n)] = preset(n, tr._ids(b["party"]["4"]["slot"]))
        return True

    agent = SimpleNamespace(_select_team_confirmed=lambda _: result(True), _save_team_record=record)
    monkeypatch.setattr(tr, "record_body", lambda *_: b)
    monkeypatch.setattr(tr, "refresh", lambda *_: result(b))
    list(tr.configure(agent, p, [4, 5], b))
    assert calls == [4]
    b["party"]["4"]["slot"] = preset(5, p["after"])["party"]
    list(tr.save_training(agent, p))
    assert calls == [4, 5]
    b["party"]["4"]["slot"] = preset(4, p["before"])["party"]
    list(tr.configure(agent, p, [4, 5], b))
    assert p["quick"]["via"] == p["after"]
    list(tr.save_training(agent, p))
    assert calls == [4, 5]
    p["quick"]["via"] = None
    b["preset"]["5"]["party"]["2"]["serial_id"] = "8"
    list(tr.save_training(agent, p))
    assert calls == [4, 5]


def test_partial_reuse_only_selects_new_captain(sample, monkeypatch, tmp_path):
    from panel import activity_automation as loan
    b, p = sample
    save(b, 5, order("8", "2"))
    p.update(mode="练级", restore=True, decision_id="test", quick=tr.choose(b, "a", [5], p))
    monkeypatch.setattr(loan, "_PENDING", tmp_path / "pending.json")
    monkeypatch.setattr(tr, "load", lambda *_: result(True))
    monkeypatch.setattr(loan, "_verify", lambda *_: True)
    monkeypatch.setattr(loan, "_return_and_restore", lambda *_: result(True))
    calls = []

    def swap(agent, record, **kwargs):
        calls.append(list(record["slots"]))
        return result(True)

    monkeypatch.setattr(loan.custom_formations, "apply_formation_preset_stream", swap)
    list(loan.execute_lineup(SimpleNamespace(), p, lambda *_: result(None), "sortie", {}, "", record_body=b))
    assert calls == [["1"]]


def test_same_grade_ignores_in_battle_counts(sample):
    body, _ = sample
    body["sword"]["7"].update(equip_serial_id1="91", equip_serial_id2="92")
    body["equip"] = {"91": dict(equip_id=15, soldier=15), "92": dict(equip_id=15, soldier=15),
                     "93": dict(equip_id=15, soldier=9), "94": dict(equip_id=15, soldier=10)}
    after = deepcopy(body)
    after["sword"]["7"].update(equip_serial_id1="93", equip_serial_id2="94")
    snapshot = tr._snapshot(body, order("7"))
    rec = dict(preset_no=5, preset_name="记录五", party=snapshot)
    tr.remember("a", 5, rec, snapshot)
    after["preset"]["5"] = rec
    assert tr._compatible(after, 5, "a", 4, order("7"))
    assert tr._snapshot(body, order("7")) == tr._snapshot(after, order("7"))


@pytest.mark.parametrize("outcome", ["complete", "interrupted", "player", "exact"])
def test_change_pair_guard_and_recover_original(sample, monkeypatch, tmp_path, outcome):
    from panel import activity_automation as loan
    body, plan = sample
    save(body, 4, plan["before"])
    via = plan["after"] if outcome == "exact" else order("7", "3")
    save(body, 5, via)
    plan.update(mode="练级", restore=True, decision_id="test", original=dict(plan["before"]),
                quick=tr.choose(body, "a", [4, 5], plan))
    assert plan["quick"]["via"] == via
    calls = []
    monkeypatch.setattr(loan, "_PENDING", tmp_path / "pending.json")
    monkeypatch.setattr(loan, "fresh_body_stream", lambda *_: result(body))
    monkeypatch.setattr(loan, "_verify", lambda a, t, expected: loan._lineup(body, t) == expected)
    monkeypatch.setattr(tr, "_scope", lambda _: "a")
    monkeypatch.setattr(tr, "latest_party", lambda *_: body)

    def load(_, n):
        calls.append(n)
        body["party"]["4"]["slot"] = deepcopy(body["preset"][str(n)]["party"])
        return True

    def swap(agent, record, **kwargs):
        assert list(record["slots"]) == ["2"]
        calls.append("guard")
        if outcome == "interrupted":
            raise FlowAborted("换护卫中断")
        body["party"]["4"]["slot"]["2"]["serial_id"] = "2"
        return result(True)

    def dispatch(*args):
        assert loan._lineup(body, 4) == plan["after"]
        calls.append("battle")
        if outcome == "player":
            body["party"]["4"]["slot"]["2"]["serial_id"] = "3"
        return result(None)

    monkeypatch.setattr(loan.custom_formations, "apply_formation_preset_stream", swap)
    agent = SimpleNamespace(device=None, _select_team_confirmed=lambda _: result(True),
                            _load_team_record_confirmed=load, current_location="本丸",
                            navigate_to_stream=lambda _: result(None))
    stream = loan.execute_lineup(agent, plan, dispatch, "sortie", {}, "", record_body=body)
    if outcome == "interrupted":
        with pytest.raises(FlowAborted, match="换护卫中断"):
            list(stream)
        list(loan.recover_current(agent))
        assert calls == [5, "guard", 4]
    else:
        list(stream)
        if outcome == "exact":
            assert calls == [5, "battle", 4]
        else:
            assert calls == [5, "guard", "battle"] + ([] if outcome == "player" else [4])
    assert loan._lineup(body, 4) == (order("7", "3") if outcome == "player" else plan["before"])
    assert not loan._pending()


def test_no_partial_reuse_with_unrelated_or_changed_guard(sample):
    body, plan = sample
    for old in [order("7", "8"), order("8", "3"), order("7"), order("7", "7")]:
        save(body, 5, old)
        assert tr.choose(body, "a", [5], plan)["via"] is None
    save(body, 5, order("7", "3"))
    body["sword"]["3"]["item_id"] = "42"
    assert tr.choose(body, "a", [5], plan)["via"] is None
