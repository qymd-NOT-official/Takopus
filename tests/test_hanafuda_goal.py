from datetime import datetime

import pytest

from panel import delegation, hanafuda_goal, scheduled_gameplay, server
from touken import advisor, telemetry


@pytest.fixture
def season(tmp_path, monkeypatch):
    card = advisor.load_event_cards(tmp_path)["秘宝之里"]
    store = telemetry.TelemetryStore(tmp_path / "telemetry.db")
    monkeypatch.setattr(telemetry, "get_telemetry_store", lambda: store)
    monkeypatch.setattr(advisor, "load_event_cards", lambda _: {"秘宝之里": card})
    monkeypatch.setattr(delegation, "_event_sources", lambda: ({"秘宝之里": card}, []))
    monkeypatch.setattr(server, "_load_panel_settings", lambda: {"params": {}})
    return store, card


def test_cross_year_goal_boundaries(season, monkeypatch):
    store, card = season
    start, end = (d.timestamp() for d in hanafuda_goal.window(card))
    assert end == datetime.fromisoformat("2027-01-07T05:00:00+08:00").timestamp()
    for at, opened in ((start-1, False), (start, True), (end-1, True), (end, False)):
        assert bool(scheduled_gameplay.event_window("hanafuda", {"秘宝之里": card}, [], at)) == opened
    monkeypatch.setattr(delegation.time, "time", lambda: start-1)
    args = dict(goals=["event"], eventRuns=27)
    assert not delegation.build(args)[1]["ready"]
    monkeypatch.setattr(delegation.time, "time", lambda: start+1)
    assert not delegation.build(args)[0]["nodes"][2]["params"]["use_koban_refill"]
    with pytest.raises(ValueError):
        delegation.build(dict(args, flowerTickets=28))
    args["flowerTickets"] = 21
    preset, review = delegation.build(args)
    assert "6,300" in str(review["review"])
    assert preset["nodes"][2]["params"]["flower_goal"]["target"] == 300000
    assert delegation.verified(dict(choices=args, limits=review["limits"], signature=review["signature"])) == preset
    with pytest.raises(ValueError):
        delegation.verified(dict(choices=dict(args, flowerTickets=22), limits=review["limits"],
                                 signature=review["signature"]))


def test_one_off_captain_rotation_uses_reviewed_threshold(season, monkeypatch):
    _, card = season
    monkeypatch.setattr(delegation.time, "time", lambda: hanafuda_goal.window(card)[0].timestamp()+1)
    saved = {"rotate_captain": True, "rotate_captain_margin": "20"}
    monkeypatch.setattr(server, "_load_panel_settings", lambda: {"params": {"hanafuda": saved}})
    for override, expected in ((None, 20), (0, 0), (5, 5), (10, 10), (20, 20)):
        args = dict(goals=["event"], eventRuns=3, flowerRotation=override)
        preset, review = delegation.build(args)
        assert review["savedFlowerRotation"] == 20
        params = next(n["params"] for n in preset["nodes"] if n["type"] == "hanafuda")
        assert params["rotate_captain"] is bool(expected)
        if expected:
            assert int(params["rotate_captain_margin"]) == expected
            assert f"至少 {expected} 点" in str(review["review"])
        else:
            assert "固定队长" in str(review["review"])
        assert not params["use_koban_refill"]
        assert delegation.verified(dict(choices=args, limits=review["limits"], signature=review["signature"])) == preset
        with pytest.raises(ValueError):
            delegation.verified(dict(choices=dict(args, flowerRotation=10 if expected != 10 else 0),
                                     limits=review["limits"], signature=review["signature"]))
    assert saved == {"rotate_captain": True, "rotate_captain_margin": "20"}
    for bad in (False, "5", 15, -1):
        with pytest.raises(ValueError, match="队长"):
            delegation.build(dict(args, flowerRotation=bad))
    with pytest.raises(ValueError, match="队长"):
        delegation.build(dict(args, goals=["daily"]))


def test_samples_reset_and_manual_progress(season, monkeypatch):
    store, card = season
    card.update(tama_target=20, tama_target_period="秘宝之里@2026-09-10")
    start = datetime.fromisoformat(card["start_at"]).timestamp()
    old = datetime.fromisoformat(card["previous_start"]).timestamp()
    def record(at, amount, total, difficulty=4):
        monkeypatch.setattr(delegation.time, "time", lambda: at)
        store.record_event("hanafuda.run_completed", dict(tama=amount, tama_total=total, difficulty=difficulty))
    for n in range(3):
        record(old+n*300, 1000, 300000)
    report = hanafuda_goal.preview(store, card, start-10, 4)
    assert report["dailyRuns"] == 22 and report["target"] == 300000
    assert report["sample"] == dict(average=1000, runs=3, prior=True)
    assert report["current"] is None and "上期" in str(report) and "84 张" in str(report)
    for n in range(3):
        record(start+n*300, 500, 150000)
    record(start+900, 2000, 152000, difficulty=1)
    report = hanafuda_goal.preview(store, card, start+1000, 4)
    assert "场均 500 玉" in str(report) and report["current"] == 152000
    assert report["sample"] == dict(average=500, runs=3, prior=False)
    monkeypatch.setattr(delegation.time, "time", lambda: start+1200)
    store.record_event("hanafuda.total_observed", dict(tama_total=300100))
    report = hanafuda_goal.preview(store, card, start+1201, 4)
    assert report["dailyRuns"] == 0 and report["current"] == 300100
