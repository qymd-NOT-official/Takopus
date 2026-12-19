from copy import deepcopy

import pytest
from fastapi.testclient import TestClient

from panel import delegation, formation_preview, server
from touken import event_briefing, game_sword_archive, sword_archive


def guide():
    return next(e for e in event_briefing.load_guide()["entries"] if e["id"] == "osaka-99-flower")


def roster(**changes):
    rows = [dict(name=f"护卫{i}", type="短刀", form="kiwame", level=99, fatigue=90)
            for i in range(6)]
    rows.append(dict(name="丙子椒林剑", type="剑", form="normal", level=99,
                     fatigue=100, slots=3))
    rows[-1].update(changes)
    return rows


def test_full_flower_is_a_maintenance_goal_and_beats_generic_gun(monkeypatch):
    entries = [dict(name_zh=s["name"], sword_type=s["type"], form_status=s["form"],
                    level=s["level"], fatigue=s["fatigue"]) for s in roster()]
    monkeypatch.setattr(sword_archive, "get_sword_archive", lambda: dict(entries=entries, done=True))
    result = TestClient(server.app).post("/api/event-briefing", json=dict(
        name=guide()["name"], battle="day", damage="real", enemy_fast_spear=True))
    assert result.status_code == 200
    report = result.json()
    assert len(report["formation"]["candidates"]) == 6
    assert report["formation"]["candidates"][1]["name"] == "丙子椒林剑"
    assert report["troops"][1]["troop"] == "弓兵 × 3"
    assert "同伤害" in report["troops"][1]["why"]
    assert "100→97" in "".join(report["flower"])
    assert "已有花" in "".join(report["flower"])
    assert "轮换" in "".join(report["flower"])


@pytest.mark.parametrize("changes", [dict(injury="重伤"), dict(injury="中伤"),
                                     dict(fatigue=10), dict(slots=2)])
def test_unavailable_keeper_never_forced(changes):
    report = event_briefing.build_briefing(guide(), roster(**changes))
    assert all(m["type"] == "短刀" for m in report["formation"]["candidates"])
    assert any("无法安排" in w for w in report["warnings"])


def test_no_archery_no_forced_mvp_and_low_fatigue_needs_recovery():
    entry = guide()
    report = event_briefing.build_briefing(entry, roster(fatigue=49))
    assert "先刷花" in "".join(report["flower"])
    entry["battlefield"]["no_ranged"] = True
    report = event_briefing.build_briefing(entry, roster())
    assert not report["troops"]
    assert "神技发动后" not in "".join(report["flower"])
    assert "未采用" in "".join(report["warnings"])


def test_plan_reports_actual_slot_and_unknown_gear_without_changing_settings(monkeypatch):
    state = dict(complete_at=1, formation={"teams": {"3": {"slots": {"4": 21}}}},
                 swords={"21": dict(sword_id=208, fatigue=57, equip_serial_id1=1,
                                    equip_serial_id2=None, equip_serial_id3=2)})
    monkeypatch.setattr(game_sword_archive, "read_archive", lambda _: state)
    monkeypatch.setattr(formation_preview, "recent_troops", lambda _: {1: "弓兵·特上"})
    monkeypatch.setattr(delegation, "current_event", lambda: ("osaka", "week1"))
    saved = dict(team_no=3, rotate_captain=True)
    monkeypatch.setattr(server, "_load_panel_settings", lambda: {"params": {"osaka": saved}})
    original = deepcopy(state)
    plan, summary = delegation.build(dict(goals=["event"], floor=99))
    lines = "".join(summary["details"]["event"])
    for token in ("第4位", "建议调到2号位", "气力 57", "57→54", "拿誉 64", "第 3 战", "弓兵 1/3", "1 格空着", "1 格未读清", "换队长"):
        assert token in lines
    assert state == original and saved["rotate_captain"]
    assert plan["nodes"][-2]["params"]["target_floor"] == 99
    assert not formation_preview.flower_advice(dict(target_floor=98))
