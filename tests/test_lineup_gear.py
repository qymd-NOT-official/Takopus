from copy import deepcopy
from types import SimpleNamespace

import pytest

from panel import activity_automation, lineup_equipment
from touken import sword_db
from touken.battlefield import Battlefield
from touken.flow_control import FlowAborted
from touken.flows import formation_accessory, formation_troops
from touken.lineup_gear import plan_gear


DAY = Battlefield(4, "昼", "屋外", "晴")
ORDER = list("123456")


@pytest.mark.parametrize("fallback", [[], [9, 9]])
def test_bows_go_to_heishi_when_guard_can_still_shoot(monkeypatch, fallback):
    monkeypatch.setattr(sword_db, "find_game_sword", lambda n: (
        n, dict(name_zh="丙子椒林剑" if n == 2 else "骨喰藤四郎",
                type="剑" if n == 2 else "脇差", slots=n+1), "normal"))
    swords = {"1": member(1), "2": member(2)}
    items = [gear(i, code) for i, code in enumerate([27]*3 + [3]*2 + fallback, 1)]
    actions, missing, notes = plan_gear(swords, items, ["1", "2"], [], DAY)
    assert not missing and len(actions) == 5
    assert all(a.name == ("投石兵·特上" if a.slot == 1 else "弓兵·特上") for a in actions)
    assert "让弓" in notes[0]
    # 不拆已经穿好的弓，也不能把护卫的远战换成步兵。
    swords["1"] = member(1, 1)
    items = [gear(i, code) for i, code in enumerate([27]*3 + [9]*2, 1)]
    actions, missing, _ = plan_gear(swords, items, ["1", "2"], [], DAY)
    assert not missing
    assert [(a.position, a.name) for a in actions if a.slot == 1] == [(2, "弓兵·特上")]


def gear(serial, code, soldier=10):
    return dict(serial_id=str(serial), equip_id=str(code), soldier=soldier)


def member(n, *equipped):
    return dict(sword_id=n, horse_serial_id=None, **{
        f"equip_serial_id{i+1}": str(equipped[i]) if i < len(equipped) else None for i in range(3)})


@pytest.fixture
def four(monkeypatch):
    # 5-4 出发前两振空装，四振各两格远战。用合成实例号。
    names = ["日本号", "前田", "信浓", "日向", "静形", "不动", "丙子椒林剑", "七星剑", "加州"]
    kinds = ["槍", "短刀", "短刀", "短刀", "薙刀", "短刀", "剑", "剑", "打刀"]
    monkeypatch.setattr(sword_db, "find_game_sword", lambda n: (
        n, dict(name_zh=names[n-1], type=kinds[n-1], slots=3 if n in (7, 8) else 2),
        "normal" if n >= 7 else "kiwame"))
    swords = {str(n): member(n) if n in (1, 5) else member(n, n*10, n*10+1) for n in range(1, 7)}
    inventory = [gear(n*10+j, 30 if n < 4 else 3) for n in (2, 3, 4, 6) for j in range(2)]
    inventory.extend(gear(n, 12 if n <= 3 else 9) for n in range(1, 7))
    return swords, inventory


def test_team_four_keeps_eight_and_fills_six_then_becomes_noop(four):
    swords, items = four
    original = deepcopy(four)
    actions, missing, notes = plan_gear(swords, items, ORDER, ["1", "6"], DAY)
    assert not missing and len(notes) == 6 and original == four
    assert [(a.slot, a.position, a.name) for a in actions] == [
        (slot, p, name) for slot, name in [(1, "重步兵·特上"), (5, "轻步兵·特上")] for p in (1, 2, 3)]
    for i, action in enumerate(actions, 1):
        swords[str(action.slot)]["equip_serial_id" + str(action.position)] = str(i)
    assert plan_gear(swords, items, ORDER, ["1", "6"], DAY)[:2] == ([], [])


def test_partial_and_scarce_inventory(four):
    swords, items = four
    swords["1"]["equip_serial_id1"] = "90"
    swords["other"] = member(9, 91)
    stock = [gear(90, 109), gear(91, 12), gear(93, 9), gear(93, 9),
             gear(94, 109), gear(95, 130)]
    actions, missing, notes = plan_gear(swords, stock, ["1"], ["1"], DAY)
    assert len(actions) == 1 and actions[0].position == 2
    assert "不足" in actions[0].reason and "保留轻步兵·新春" in notes[0]
    assert len(missing) == 1


def test_roles_weather_and_horses(four):
    stock = [gear(n, 27) for n in range(1, 7)] + [gear(8, 30), gear(9, 10008, 0), gear(10, 10007, 0)]
    swords = {"7": member(7), "8": member(8), "other": member(1)}
    swords["other"]["horse_serial_id"] = "9"
    actions, _, notes = plan_gear(swords, stock, ["7", "8"], ["8"], DAY, horses=True)
    assert [a.name for a in actions if not a.position] == ["07青海波"]
    assert sum(a.name == "弓兵·特上" for a in actions) == 6
    assert "争誉" in notes[0]
    indoor = Battlefield(5, "夜", "屋内", "雨")
    assert not plan_gear(swords, stock, ["7", "8"], [], indoor, horses=True)[0]
    assert not any(not a.position for a in plan_gear(swords, stock, ["7"], [], DAY)[0])


def test_shortage_does_not_steal_from_another_team(four):
    swords, items = four
    swords["other"] = member(1, 1, 2, 3)
    actions, missing, _ = plan_gear(swords, items, ORDER, ["1"], DAY)
    assert len(missing) == 3 and all(a.name == "轻步兵·特上" for a in actions)


def test_execute_fresh_then_keep_new_player_equipment(four, monkeypatch):
    swords, items = four
    after = dict(zip(ORDER, ORDER))
    body = dict(sword=swords, equip={r["serial_id"]: r for r in items})
    plan = dict(team=4, after=after, changes={"1": "1"})
    calls = []

    def fresh(agent, team):
        yield from ()
        updated = deepcopy(body)
        updated["party"] = {"4": dict(status=1, slot={k: dict(serial_id=k) for k in ORDER})}
        updated["sword"]["1"]["equip_serial_id1"] = "1"
        return updated

    def equip(agent, slot, pos, name, team, *, empty_only):
        assert empty_only and team == 4
        calls.append((slot, pos))
        yield from ()
        return True

    def select(team):
        yield from ()
        return team == 4

    agent = SimpleNamespace(current_location="本丸", navigate_to_stream=lambda _: iter(()), _select_team_confirmed=select)
    monkeypatch.setattr(lineup_equipment, "fresh_body_stream", fresh)
    monkeypatch.setattr(activity_automation, "_verify", lambda *a: True)
    monkeypatch.setattr(formation_troops, "equip_preset_troop_stream", equip)
    entry = {"battlefield": dict(time="昼", place="屋外", weather="晴")}
    list(lineup_equipment.prepare(agent, plan, body, entry, ["1", "6"]))
    assert calls == [(1, 2), (1, 3), (5, 1), (5, 2), (5, 3)]
    calls.clear()
    body["equip"] = {}
    with pytest.raises(FlowAborted):
        list(lineup_equipment.prepare(agent, plan, body, entry, ["1", "6"]))
    assert not calls


def test_occupied_unique_horse_is_not_transferred(monkeypatch):
    clicks = []
    device = SimpleNamespace(click=clicks.append)
    monkeypatch.setattr(formation_accessory, "_has_text", lambda *a: True)
    monkeypatch.setattr(formation_accessory, "_tokens", lambda *a: [])
    monkeypatch.setattr(formation_accessory, "find_horse_in_list", lambda *a: ("occupied", True))
    monkeypatch.setattr(formation_accessory.time, "sleep", lambda *a: None)
    messages = list(formation_accessory.equip_preset_accessory_stream(
        SimpleNamespace(device=device), 1, "horse", "08望月", free_only=True))
    assert "不转交" in messages[-1] and "occupied" not in clicks


def test_archive_preview_and_optional_horse_use_same_assignment(four, monkeypatch):
    from panel import delegation, server, training_plan
    swords, items = four
    for sid, row in swords.items():
        row.update(level=40 if sid in ("1", "6") else 99, hp=42, hp_max=42, fatigue=90)
    items.append(gear(80, 10008, 0))
    state = dict(swords=swords, formation={"teams": {"4": dict(home=True, slots=dict(zip(ORDER, ORDER)))}})
    monkeypatch.setattr(training_plan.game_sword_archive, "read_archive", lambda _: state)
    monkeypatch.setattr(training_plan.scheduler, "managed_teams", lambda: set())
    monkeypatch.setattr(lineup_equipment, "archived_equipment", lambda _: items)
    monkeypatch.setattr(delegation, "current_event", lambda: None)
    settings = {"auto_equip": True}
    monkeypatch.setattr(server, "_load_panel_settings", lambda: {"params": {"sortie": settings}})
    opts = dict(goals=["training"], trainIds=["1", "6"], trainHorses=True)
    plan, summary = delegation.build(opts)
    assert "补 6 件刀装，配 1 匹空闲马" in "".join(summary["details"]["training"])
    assert len(summary["details"]["equipment"]) == 6
    assert "08望月" in summary["details"]["equipment"][4]
    assert plan["nodes"][-2]["params"]["training_party"]["horses"]
    settings["auto_equip"] = False
    plan, summary = delegation.build(opts)
    assert not summary["details"]["equipment"]
    assert not plan["nodes"][-2]["params"]["training_party"]["horses"]


def test_archive_ignores_partial_party_snapshot(four, tmp_path):
    import sqlite3
    import json
    path = tmp_path / "assets.db"
    db = sqlite3.connect(path)
    db.execute("CREATE TABLE events(id INTEGER PRIMARY KEY, ts, script, event_type, payload)")
    for slots in (ORDER, ORDER[:2]):
        payload = dict(sword=[dict(serial_id=s) for s in slots], equip=[gear(1, len(slots))])
        db.execute("INSERT INTO events VALUES (NULL, 20, 'youzu_log', 'game_assets.captured', ?)",
                   (json.dumps(payload),))
    db.commit()
    db.close()
    assert lineup_equipment.archived_equipment(dict(complete_at=20, swords=four[0]), path) == [gear(1, 6)]
    assert lineup_equipment.archived_equipment(dict(complete_at=30, swords=four[0]), path) is None


@pytest.mark.parametrize("soldier", [0, 1, 10, 12, None])
def test_available_inventory_does_not_depend_on_battle_count(four, soldier):
    swords, _ = four
    actions, missing, _ = plan_gear(swords, [gear(91, 12, soldier)], ["1"], ["1"], DAY)
    assert [a.name for a in actions] == ["重步兵·特上"]
    assert len(missing) == 2
