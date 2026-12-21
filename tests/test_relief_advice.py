from copy import deepcopy

import pytest

from panel import delegation, formation_preview, relief_advice, server
from touken import game_sword_archive
from touken.battlefield import Battlefield


@pytest.fixture
def roster(monkeypatch):
    slots = {str(i): i for i in range(1, 7)}
    swords, gear = {}, []
    for i, number in enumerate([46, 48, 50, 52, 62, 70, 44], 1):
        swords[str(i)] = dict(serial_id=i, sword_id=number, protect=1, level=90,
                             fatigue=92, hp=30 if i == 1 else 50, hp_max=50, mobile=135,
                             atk=80, equip_serial_id1=i*10, equip_serial_id2=i*10+1,
                             horse_serial_id=None)
        gear.extend(dict(serial_id=s, equip_id=30, soldier=0) for s in (i*10, i*10+1))
    state = dict(swords=swords, formation={"teams": {"3": dict(slots=slots, home=True)}})
    monkeypatch.setattr(relief_advice, "archived_equipment", lambda _: gear)
    monkeypatch.setattr(game_sword_archive, "read_archive", lambda _: state)
    return state, gear


def note(roster, **kwargs):
    return "".join(relief_advice.relief_notes(
        roster[0], dict(team_no=3, repair_threshold="light"), Battlefield(place="屋外"), **kwargs))


def test_protect_roles_and_training_instances(roster):
    state, _ = roster
    state["swords"]["1"]["sword_id"] = 44
    state["swords"]["2"].update(sword_id=208, fatigue=19)
    state["swords"]["3"].update(hp=1)
    text = note(roster, osaka=True, targets=["3"])
    for token in ("小判加成", "封枪", "点名培养"):
        assert token in text
    assert "替班" not in text


@pytest.mark.parametrize("change,reason", [
    (dict(mobile=134), "机动不足"), (dict(atk=79), "打击不足"),
    (dict(fatigue=49), "气力不足"), (dict(level=89), "等级不足"),
    (dict(hp=1), "无空闲"), (dict(protect=0), "无空闲"),
    (dict(sword_id=48), "无空闲"), (dict(artifact_serial_id1=17), "装备待确认"),
])
def test_bench_must_match_role_and_strength(roster, change, reason):
    roster[0]["swords"]["7"].update(change)
    text = note(roster)
    assert reason in text and "替班" not in text


def test_original_team_and_inventory_are_not_modified(roster):
    original = deepcopy(roster)
    assert "博多藤四郎·极 90级替班" in note(roster)
    assert "替班" not in note(roster, osaka=True)
    assert "替班" not in note(roster, targets=["7"])
    params = dict(team_no=3, repair_threshold="medium", chapter=5, map_no=4)
    assert "替补试排" in "".join(formation_preview.training_advice(params))
    assert "替补试排" not in "".join(formation_preview.training_advice(dict(params, repair_threshold="heavy")))
    assert roster == original


def test_do_not_borrow_from_another_team_or_reuse_occupied_gear(roster):
    state, gear = roster
    team = dict(slots=dict.fromkeys("123456"), home=False)
    state["formation"]["teams"]["4"] = team
    team["slots"]["1"] = 7
    assert "替班" not in note(roster)
    team["slots"]["1"] = None
    state["swords"]["7"]["equip_serial_id2"] = None
    gear.pop()
    assert "同款刀装不足" in note(roster)
    gear.append(dict(serial_id=81, equip_id=30, soldier=1))
    assert "需从库存补铳兵·特上×1" in note(roster)


def test_horses_follow_field_and_stock_is_spent_once(roster):
    state, gear = roster
    swords = state["swords"]
    swords["1"]["horse_serial_id"] = 901
    gear.append(dict(serial_id=901, equip_id=10008))
    assert "马匹加成不足" in note(roster)
    assert "替班" in "".join(relief_advice.relief_notes(state, {}, Battlefield(place="屋内")))
    swords["1"]["horse_serial_id"] = None
    swords["2"]["hp"] = 30
    swords["7"]["equip_serial_id2"] = None
    swords["8"] = dict(swords["7"], serial_id=8, sword_id=84, equip_serial_id1=81)
    gear.append(dict(serial_id=81, equip_id=30))
    assert note(roster).count("替班") == 1
    gear.append(dict(serial_id=82, equip_id=30))
    assert note(roster).count("替班") == 2


def test_osaka_delegation_shows_roles_but_never_writes_replacements(roster, monkeypatch):
    monkeypatch.setattr(delegation, "current_event", lambda: ("osaka", "week1"))
    monkeypatch.setattr(server, "_load_panel_settings", lambda: {"params": {"osaka": {
        "team_no": 3, "repair_threshold": "light"}}})
    roster[0]["swords"]["1"]["sword_id"] = 44
    saved = deepcopy(roster)
    plan, report = delegation.build({"goals": ["event"], "floor": 91})
    assert "小判加成" in "".join(report["details"]["event"])
    assert not any(n["type"] == "apply_formation_preset" for n in plan["nodes"])
    assert saved == roster


def test_ambiguous_same_level_and_copy_stays_unknown(roster):
    swords = roster[0]["swords"]
    swords["8"] = dict(swords["7"], serial_id=8, equip_serial_id1=None, equip_serial_id2=None)
    assert "同名同级待确认" in note(roster)
    assert "替班" not in note(roster)


def test_osaka_floor_hints_do_not_override_selection(roster, monkeypatch):
    state, _ = roster
    state["swords"]["1"].update(sword_id=44, hp=50)
    state["swords"]["2"].update(sword_id=208, equip_serial_id3=22)
    bows = {i: "弓兵·特上" for i in (20, 21, 22)}
    monkeypatch.setattr(formation_preview, "recent_troops", lambda _: bows)
    monkeypatch.setattr(delegation, "current_event", lambda: ("osaka", "season"))
    saved = dict(team_no=3, rotate_captain=False)
    monkeypatch.setattr(server, "_load_panel_settings", lambda: {"params": {"osaka": saved}})
    choices = dict(goals=["event"], floor=88)
    _, preview = delegation.build(choices)
    assert preview["floorAdvice"]["floor"] == 99
    assert "博多在队" in preview["floorAdvice"]["reason"]
    assert "地下88层" in preview["review"][0]["lines"][0]
    request = dict(choices=choices, signature=preview["signature"], limits=preview["limits"])
    assert delegation.verified(request)["nodes"][-2]["params"]["target_floor"] == 88
    choices["floor"] = 99
    with pytest.raises(ValueError, match="变化"):
        delegation.verified(request)
    assert "控花建议" in "".join(delegation.build(choices)[1]["advice"]["event"])
    assert "target_floor" not in saved


def test_osaka_floor_comparison_depends_on_team_not_bench(roster):
    state, _ = roster
    params = dict(team_no=3)
    def advice():
        return relief_advice.osaka_floor_advice(state, params, {})
    assert advice()["floor"] is None
    state["swords"]["1"]["hp"] = 50
    assert advice()["floor"] == 88 and "博多不在队" in advice()["reason"]
    state["swords"]["2"].update(sword_id=208, fatigue=49)
    assert advice()["floor"] == 88 and "没花" in advice()["reason"]
    state["swords"]["2"]["fatigue"] = 50
    assert advice()["floor"] == 91
    params["rotate_captain"] = True
    assert advice()["floor"] == 88
    params["team_no"] = "preset:one"
    assert advice()["floor"] is None
    params["team_no"] = 3
    state["formation"]["teams"]["3"]["slots"]["3"] = 2
    assert advice()["floor"] is None
