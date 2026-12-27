from panel import combat_preview
from touken.combat_forecast import forecast, member, panel


def sword(**changes):
    row = {"sword_id": "171", "level": "99", "atk": "80", "def": "79", "mobile": "133",
           "fatigue": "82", "equip_serial_id1": "41", "equip_serial_id2": "42",
           "equip_serial_id3": "0", "horse_serial_id": "0"}
    return dict(row, **changes)


STOCK = {"41": "12", "42": "9"}


def lineup(speed, n=1):
    foe = dict(type_id=1, level=99, observed_stats={"atk": 28, "def": 93, "mobile": speed},
               equipment=[dict(capacity=9)])
    return dict(members=[foe], player_formation=1, formation_id=2, battles=n, last_seen=1798000000)


def test_prebattle_82_and_ordinary_compare_to_observed_stats():
    unit = member(sword(), STOCK)
    assert panel(unit, "8-2", 1, 2) == {
        "type": 1, "sword_id": 171, "level": 99, "atk": 225, "def": 319, "mobile": 493}
    assert panel(unit, "8-2", 4, 2)["def"] == 252
    short = sword(sword_id=121, level=41, atk=87, mobile=138, fatigue=39)
    power = panel(member(short, {"41": 12, "42": 12}), "ordinary", 3, 5)
    assert (power["atk"], power["def"], power["mobile"]) == (181, 287, 327)
    assert panel(unit, "ordinary", None, 2) is None
    assert member(sword(), {}) is None
    assert member(sword(fatigue=1), STOCK) is None
    assert member(sword(artifact_serial_id1=17), STOCK) is None


def test_weight_by_encounters_not_enemy_count_or_distinct_lineups():
    slow = lineup(214, 3)
    slow["members"] *= 3
    tie = lineup(493)
    tie["members"][0]["equipment"] = []
    fast = lineup(600)
    fast["members"][0]["equipment"][0]["capacity"] = 100
    nodes = [dict(battles=6, lineups=[slow, tie, fast, dict(slow, player_formation=None, battles=1)])]
    data = forecast([sword(), sword(fatigue=2)], STOCK, nodes, "8-2")
    assert data["slots"] == 2 and data["battles"] == 6
    result, = data["members"]
    assert (result["battles"], result["faster"], result["tied"]) == (5, 3, 1)
    assert (result["armored"], result["clears_slot"]) == (4, 3)
    assert result["deal_troop"] == (62, 68)
    assert result["take_body"] == (1, 1)


def test_planned_roster_and_route_are_used_only_in_preview(monkeypatch, tmp_path):
    from touken.telemetry import TelemetryStore
    store = TelemetryStore(tmp_path / "preview.db")
    state = dict(swords={"1": sword(fatigue=1), "2": sword()},
                 formation={"teams": {"3": dict(home=True, slots={"1": 1})}})
    monkeypatch.setattr(combat_preview.game_sword_archive, "read_archive", lambda _: state)
    monkeypatch.setattr(combat_preview, "archived_equipment", lambda *_: [
        dict(serial_id=k, equip_id=v) for k, v in STOCK.items()])
    def archive(store, *, server, location_filter, limit):
        assert server == "cn" and limit == 100
        assert location_filter == dict(mode="sortie", chapter=8, field=2, powerful=None)
        return {"nodes": [dict(battles=1, lineups=[lineup(214)])]}
    monkeypatch.setattr(combat_preview, "build_enemy_archive", archive)
    monkeypatch.setattr(combat_preview, "get_telemetry_store", lambda: store)
    params = dict(chapter=8, map_no=2, team_no=3)
    assert combat_preview.describe(params) is None
    params["training_party"] = dict(after=[2])
    assert "北谷菜切" in combat_preview.describe(params)
    assert state["formation"]["teams"]["3"]["slots"] == {"1": 1}
    assert combat_preview.describe(dict(params, map_no=3)) is None


def test_saved_formation_and_powerful_exclusion(tmp_path):
    from touken.enemy_archive import sync_cn_encounters, build_enemy_archive
    from touken.telemetry import TelemetryStore
    store = TelemetryStore(tmp_path / "forecast.db")
    events = [dict(endpoint="/sally/sally", direction="C->S", payload=dict(episode_id=8, field_id=2)),
              dict(endpoint="/sally/sally", direction="S->C", status=200, payload={})]
    for ts, special in enumerate((False, True), 1):
        events.append(dict(endpoint="/sally/forward", direction="S->C", status=200,
                           payload=dict(square_id=7, powerful=dict(is_appear=special))))
        events.append(dict(endpoint="/battle/battle", direction="S->C", status=200,
                           payload=dict(now_time=ts, player=dict(formation_id="3"),
                                        enemy=dict(formation_id=5, party={"1": dict(sword_id=140137)}))))
    assert sync_cn_encounters(store, events) == 2
    data = build_enemy_archive(store, server="cn", location_filter={"field": 2, "powerful": None})
    assert data["battles"] == 1
    assert data["nodes"][0]["lineups"][0]["player_formation"] == 3


def test_single_slot_trials_only_use_free_compatible_stock():
    from copy import deepcopy
    from touken.combat_equipment import compare_slots, comparison_note
    rows = [sword(equip_serial_id2=0)]
    swords = {"1": rows[0], "2": sword(equip_serial_id1="43")}
    stock = [dict(serial_id=str(i), equip_id=e, soldier=1) for i, e in
             enumerate((12, 9, 27, 30, 15), 41)]
    before = deepcopy((swords, stock))
    nodes = [dict(battles=3, lineups=[lineup(200, 3)])]
    data = forecast(rows, STOCK, nodes, "8-2")
    compare_slots(data, rows, swords, stock, nodes, "8-2")
    base, = data["members"]
    # 轻步、弓兵已被占用，短刀不能穿盾。两项是同一件铳兵的两个独立假设。
    swap, fill = base["alternatives"]
    assert swap["after"] == fill["after"] == "铳兵·特上"
    assert swap["before"] == "重步兵·特上" and fill["before"] == "空格"
    assert swap["stats_delta"] == (0, -5, 0)
    assert swap["deal_troop"] == base["deal_troop"]
    assert swap["capacity_delta"] == -6 and fill["capacity_delta"] == 6
    assert swap["ranged_delta"] == 1
    assert "未计远战伤害" in comparison_note(data)
    assert (swords, stock) == before


def test_opening_caps_damage_and_prefers_member_needing_honor():
    from touken.combat_equipment import compare_slots, comparison_note
    rows = [sword(equip_serial_id1=0, equip_serial_id2=0, fatigue=55),
            sword(equip_serial_id1=0, equip_serial_id2=0, fatigue=56)]
    stock = [dict(serial_id=str(i), equip_id=i) for i in (27, 3)]
    group = lineup(100, 3)
    group["members"][0]["equipment"] = [dict(capacity=7), dict(capacity=9)]
    nodes = [dict(battles=3, lineups=[group])]
    data = forecast(rows, {}, nodes, "ordinary")
    compare_slots(data, rows, dict(enumerate(rows)), stock, nodes, "ordinary", opening=True)
    for m in data["members"]:
        for trial in m["alternatives"]:
            shot = trial["opening"]
            assert shot["low"] == shot["high"] == 16
            assert shot["cleared"] == shot["targets"] == 3
    note = comparison_note(data)
    assert "投石兵" in note and "气力 56" in note and "3/3" in note
