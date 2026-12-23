from types import SimpleNamespace
import time

import pytest

from touken import sortie_experience as xp, telemetry


def body(exp=144, level=2):
    return {"party": {"3": {"slot": {"1": {"serial_id": 5}, "2": {"serial_id": 9}}}},
            "sword": {"5": dict(sword_id=86, serial_id=5, level=level, exp=exp),
                      "9": dict(sword_id=86, serial_id=9, level=99, exp=23000)}}


def event(at, path, **data):
    return dict(direction="S->C", status=200, endpoint=path, payload=dict(status=0, now_time=at, **data))


def battle(at, exp, level):
    pool = body(exp, level)["sword"]
    pool["9"]["exp"] += 200
    return event(at, "/battle/battle", result={"player": {"party": {"slot": {
        "1": pool["5"], "2": pool["9"]}}}})


def test_cn_multi_battle_same_sword_and_level_up():
    data = body()
    events = [event(90, "/sally", party=data["party"], sword_all=data["sword"]),
              battle(120, 300, 3), battle(150, "2304", 6)]
    result = xp.cn_delta(events, 3, 100, 160)
    assert result["effective"] == 2160
    assert [m["gain"] for m in result["members"]] == [2160, 200]
    assert "升到6级" in xp.summary(result)
    assert xp.cn_delta(events, 3, 130, 160) is None
    assert xp.cn_delta(events, 3, 160, 200) is None
    assert xp.cn_delta(events, 4, 100, 160) is None
    events.append(battle(159, None, 6))
    assert xp.cn_delta(events, 3, 100, 160) is None


@pytest.mark.parametrize("change", [dict(serial_id=6), dict(sword_id=88), dict(exp=None),
                                    dict(exp=130), dict(level=1), dict(exp=144, level=3)])
def test_no_guess(change):
    new = body(155)
    new["sword"]["5"].update(change)
    assert xp.delta(xp.jp_roster(body(), 3), xp.jp_roster(new, 3)) is None


def test_jp_next_sync(tmp_path, monkeypatch):
    store = telemetry.TelemetryStore(tmp_path / "test.db")
    monkeypatch.setattr(telemetry, "get_jp_telemetry_store", lambda: store)
    messages = []
    nav = SimpleNamespace(log=messages.append, _last_departure_at=time.time()-60,
                          record_event=lambda k, **p: store.record_event(k, p))
    xp.jp_finish(nav, body(), 3, 5, 4, True)
    new = body(2304, 6)
    new["sword"] = {"sword": new["sword"]}
    now = time.time()
    xp.settle_jp(store, now-3, new)
    assert not store.recent_events(1, event_type="sortie.experience")
    xp.settle_jp(store, now+3, new)
    xp.jp_refresh(nav, (now+4, new))
    assert "2,160" in messages[-1]
    assert len(store.recent_events(5, event_type="sortie.experience")) == 1
    assert "2,160" in xp.history(store, [9, 5], 5, 4, True, ["5"])
    assert "+0" in xp.history(store, [9, 5], 5, 4, True, ["9"])
    assert xp.history(store, [9, 5], 5, 4, False, []) is None
    assert xp.history(store, [8, 5], 5, 4, True, []) is None
    assert xp.history(store, [9, 5], 5, 3, True, []) is None


def test_jp_no_backfill_after_change_or_expiry(tmp_path):
    store = telemetry.TelemetryStore(tmp_path / "test.db")
    for elapsed in (181, 4):
        store.record_event("sortie.experience_pending", dict(team_no=3, before=xp.jp_roster(body(), 3)))
        changed = body(300)
        if elapsed == 4:
            changed["party"]["3"]["slot"].pop("2")
        xp.settle_jp(store, time.time()+elapsed, changed)
        xp.settle_jp(store, time.time()+elapsed+5, body(320))
    assert not store.recent_events(1, event_type="sortie.experience")


def test_live_recorder_and_preview_share_identity(tmp_path, monkeypatch):
    from touken import selection_identity
    store = telemetry.TelemetryStore(tmp_path / "local.db")
    monkeypatch.setattr(telemetry, "get_telemetry_store", lambda: store)
    host = SimpleNamespace(device=SimpleNamespace(adb_path="fake"),
                           record_event=lambda k, **p: store.record_event(k, p))
    now = int(time.time())
    events = [event(now-100, "/sally", **body()), battle(now-15, 2304, 6)]
    row = events[-1]["payload"]["result"]["player"]["party"]["slot"]["1"]
    row["get_exp"] = 2160
    monkeypatch.setattr(selection_identity, "client_events", lambda _: events)
    assert "2,160" in xp.record_cn(host, 3, 5, 4, now-90, True)
    params = dict(chapter=5, map_no=4, training_party=dict(after=["5", "9"], targets=["5"]))
    assert "点名刀有效经验 +2,160" in xp.preview(params, True)
    row["get_exp"] = 99
    assert "未同步" in xp.record_cn(host, 3, 5, 4, now-90, True)
    assert len(store.recent_events(3, event_type="sortie.experience")) == 1


def test_fatigue_tracked_when_present():
    before = body()
    before["sword"]["5"]["fatigue"] = "80"
    before["sword"]["9"]["fatigue"] = "50"
    after = body(155)
    after["sword"]["5"]["fatigue"] = "68"
    after["sword"]["9"]["fatigue"] = "44"
    result = xp.delta(xp.jp_roster(before, 3), xp.jp_roster(after, 3))
    members = {m["serial_id"]: m for m in result["members"]}
    assert members["5"]["fatigue_from"] == 80
    assert members["5"]["fatigue_to"] == 68
    assert members["5"]["fatigue_delta"] == -12
    assert members["9"]["fatigue_delta"] == -6


def test_fatigue_absent_is_null_not_zero():
    result = xp.delta(xp.jp_roster(body(), 3), xp.jp_roster(body(155), 3))
    for m in result["members"]:
        assert m["fatigue_from"] is None
        assert m["fatigue_to"] is None
        assert m["fatigue_delta"] is None


def test_fatigue_partial_missing_gives_null_delta():
    before = body()
    before["sword"]["5"]["fatigue"] = "80"
    result = xp.delta(xp.jp_roster(before, 3), xp.jp_roster(body(155), 3))
    members = {m["serial_id"]: m for m in result["members"]}
    assert members["5"]["fatigue_from"] == 80
    assert members["5"]["fatigue_delta"] is None
