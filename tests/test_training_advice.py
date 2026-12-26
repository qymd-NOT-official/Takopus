from copy import deepcopy

import pytest

from panel import delegation, formation_preview, server
from touken import game_sword_archive, runtime_paths, sword_db


@pytest.fixture
def archive(monkeypatch, tmp_path):
    team = {"slots": {str(i): i for i in range(1, 7)}, "home": True}
    swords = {str(i): dict(sword_id=i, hp="33", hp_max="33", level="99", fatigue="90")
              for i in range(1, 7)}
    state = {"formation": {"teams": {"3": team}}, "swords": swords}
    monkeypatch.setattr(game_sword_archive, "read_archive", lambda _: state)
    monkeypatch.setattr(sword_db, "find_game_sword",
                        lambda n: (n, {"name": f"刀{n}", "type": "短刀"}, "kiwame"))
    config = tmp_path / "game.json"
    config.write_text('{"repair":{"blacklist":["刀1"]}}', encoding="utf-8")
    monkeypatch.setattr(runtime_paths, "CONFIG_PATH", config)
    monkeypatch.setattr(delegation, "current_event", lambda: None)
    monkeypatch.setattr(server, "_load_panel_settings", lambda: {"params": {"sortie": {
        "repair_threshold": "medium", "repair_on_injury": "repair_stop"}}})
    return state


def preview(**settings):
    return " ".join(formation_preview.training_advice(
        dict(team_no=3, chapter=1, map_no=4, repair_threshold="heavy", **settings)))


def test_advice_follows_live_team_without_affecting_approval(archive):
    archive["swords"]["1"].update(hp="15", level="52")
    saved = deepcopy(archive)
    choices = dict(goals=["training"], team=3, loops=4)
    plan, summary = delegation.build(choices)
    text = "".join(summary["details"]["training"])
    assert "刀1·极（中伤）" in text and "手入黑名单" in text and "已达到伤停条件" in text
    assert "带练试算" not in text and summary["ready"] and archive == saved
    assert "未到重伤停止线" in preview()
    archive["swords"]["1"]["hp"] = "31"
    refreshed = delegation.build(choices)[1]
    text = "".join(refreshed["details"]["training"])
    assert "伤" not in text and "6 振可当护卫" in text and "1位刀1·极 52级" in text
    assert summary["signature"] == refreshed["signature"]
    assert delegation.verified(dict(choices=choices, signature=summary["signature"],
                                    limits=summary["limits"])) == plan


def test_hurt_members_already_use_up_training_capacity(archive):
    archive["swords"]["1"]["level"] = 35
    for n in ("2", "3", "4"):
        archive["swords"][n]["hp"] = 20
    assert "3 振可当护卫，刚好够用" in preview()
    archive["swords"]["2"]["hp"] = 33
    assert "还可腾出 1 个位置" in preview()


def test_occupied_empty_and_unknown(archive):
    assert "都已满级" in preview()
    team = archive["formation"]["teams"]["3"]
    team["home"] = False
    assert "不在本丸" in preview()
    team["home"] = True
    team["slots"]["2"] = 1
    assert "未确认完整" in preview()
    archive["formation"]["teams"].clear()
    assert "暂无" in preview()


def test_distinct_copies_keep_slots_and_tired_is_not_a_stop(archive):
    archive["swords"]["1"].update(level=41, fatigue=19)
    archive["swords"]["2"].update(sword_id=1, level=41)
    text = preview()
    assert "1位刀1·极" in text and "2位刀1·极" in text and "气力不足" in text
    assert "停止" not in text and "带练试算" not in text


@pytest.mark.parametrize("injury", ["0", "9"])
def test_heavy_injury_is_visible_even_for_a_maxed_team(archive, injury):
    archive["swords"]["1"]["hp"] = injury
    assert "重伤" in preview() and "已达到伤停条件" in preview()


@pytest.mark.parametrize("base,line", [(317, "中线"), (497, "短线")])
def test_route_includes_worn_troop_and_requires_known_gear(archive, monkeypatch, base, line):
    from panel import training_routes
    monkeypatch.setattr(training_routes.training_drops, "album", lambda: (set(), False))
    for member in archive["swords"].values():
        member.update(scout=base // 6, equip_serial_id1=None, equip_serial_id2=None,
                      equip_serial_id3=None, horse_serial_id=None)
    archive["swords"]["1"].update(scout=base // 6 + base % 6, equip_serial_id1="98")
    params = dict(team_no=3, chapter=7, map_no=4)
    monkeypatch.setattr(training_routes, "archived_equipment", lambda _: [dict(serial_id=98, equip_id=3)])
    result = training_routes.compare(params)
    assert result["line"] == line and result["stats"]["scout"] == result["scout"] == base + 3
    monkeypatch.setattr(training_routes, "archived_equipment", lambda _: None)
    assert training_routes.compare(params)["line"] is None


def test_routes_use_proposed_members_and_do_not_change_execution(archive, monkeypatch):
    from panel import training_routes
    monkeypatch.setattr(training_routes.training_drops, "album", lambda: (set(), False))
    for member in archive["swords"].values():
        member.update(scout=80, scout_up=20, equip_serial_id1=None, equip_serial_id2=None,
                      equip_serial_id3=None, horse_serial_id=None)
    archive["swords"]["7"] = dict(archive["swords"]["1"], scout=100, sword_id=7)
    options = dict(goals=["training"], team=3, chapter=8, map=2)
    preset, report = delegation.build(options)
    assert report["routeAdvice"]["line"] == "中线"
    assert any("桥前" in w for w in report["warnings"])
    params = dict(team_no=3, chapter=8, map_no=2, training_party=dict(after=list("123457")))
    assert training_routes.compare(params)["line"] == "短线"
    params["training_party"]["pair"] = True
    assert training_routes.compare(params) is None
    monkeypatch.setattr(training_routes, "compare", lambda _: None)
    other, revised = delegation.build(options)
    assert other == preset and revised["signature"] == report["signature"]
