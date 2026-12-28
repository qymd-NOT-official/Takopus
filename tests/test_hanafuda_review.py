import json

from touken.enemy_archive import sync_cn_encounters
from touken.event_briefing import build_briefing
from touken.hanafuda_review import latest_review
from touken.telemetry import TelemetryStore


def scenario(tmp_path, *, missed=False, defeat=False, incomplete=False):
    store = TelemetryStore(tmp_path / "flower.db")
    with store._conn() as db:
        db.execute("INSERT INTO events(ts,script,event_type,payload) VALUES(1,'test','activity.calendar',?)",
                   (json.dumps({"events": [dict(event_id=15, start_at=1, end_at=100)]}),))
    party = {str(i): dict(serial_id=i, sword_id=i+10, level=lv, equip_serial_id1=i+30,
                          equip_serial_id2=None, equip_serial_id3=None, horse_serial_id=None)
             for i, lv in enumerate([53, 52, 87, 52, 99, 99], 1)}
    teams = {"3": dict(home=True, slots={k: int(k) for k in party})}
    state = dict(formation=dict(teams=teams), swords=party)
    events = [dict(endpoint="/sally/eventsally", direction="C->S", payload=dict(event_id=15, event_field_id=4)),
              dict(endpoint="/sally/eventsally", direction="S->C", status=200, payload={})]
    for i in range(1, 4):
        slots = {k: dict(serial_id=int(k), get_exp=100, hp=1 if i == 3 else 50) for k in party}
        if missed and i == 2:
            del slots["4"]
        if incomplete and i == 2:
            del slots["4"]["get_exp"]
        result = dict(rank=6 if i == 3 and defeat else 3, mvp=5,
                      player=dict(party=dict(slot=slots)), enemy=dict(life=0))
        body = dict(now_time=i+10, player=dict(party=party), koikoi=dict(point=i*50),
                    enemy=dict(party={"1": dict(sword_id=999)}), result=result,
                    finish=dict(is_finish=i == 3, square_category=3 if i == 3 else 2))
        events.extend([dict(endpoint="/sally/eventforward", direction="S->C", status=200,
                            payload=dict(square_id=i)),
                       dict(endpoint="/battle/battle", direction="S->C", status=200, payload=body)])
    assert sync_cn_encounters(store, events) == 3
    assert sync_cn_encounters(store, events) == 0
    return store, state


def preview(state, review, levels=None):
    roster = [dict(name=f"刀{i}", type="短刀", form="kiwame", level=lv, fatigue=59 if i == 2 else 90,
                   lineup=dict(serial_id=i, survival=50, survival_max=50))
              for i, lv in enumerate(levels or [53, 52, 87, 52, 99, 99, 48, 45], 1)]
    return build_briefing(dict(name="秘宝之里", battle="day", damage="virtual"), roster,
                          ultra=(3, state["formation"]["teams"]), flower_review=review)


def test_last_hit_one_hp_counts_but_does_not_promote_underlevel_member(tmp_path):
    store, state = scenario(tmp_path)
    review = latest_review(store, state, 3, 20)
    result = preview(state, review)
    assert "练级 4 振" in result["summary"]
    assert "1,200" in result["formation"]["train_note"]
    names = [r["name"] for r in result["formation"]["candidates"]]
    assert names == ["刀2", "刀1", "刀3", "刀4", "刀5", "刀6"]
    assert "满级护卫刀5、刀6排在队尾" in "".join(result["flower"])
    assert names == [r["name"] for r in result["troops"]]
    assert "补花" in "".join(result["flower"])
    assert "_sid" not in str(result)
    assert latest_review(store, state, 3, 100) is None
    state["swords"]["3"]["equip_serial_id1"] = 777
    assert latest_review(store, state, 3, 20) is None


def test_missing_one_battle_then_returning_costs_experience(tmp_path):
    store, state = scenario(tmp_path, missed=True)
    review = latest_review(store, state, 3, 20)
    assert review["members"]["4"]["missed"] == 1
    assert "练级 4 振" in preview(state, review)["summary"]


def test_restore_only_available_same_equipment_clear_after_loss(tmp_path):
    store, state = scenario(tmp_path, defeat=True)
    levels = [53, 52, 87, 52, 48, 41, 99]
    state["swords"]["7"] = dict(state["swords"]["6"], serial_id=7, sword_id=17, equip_serial_id1=37)
    with store._conn() as db:
        data = json.loads(db.execute(
            "SELECT payload FROM events WHERE event_type='enemy.observed' ORDER BY ts DESC LIMIT 1"
        ).fetchone()[0])
        past = data["hanafuda"]
        past["team"]["6"][:3] = ["7", "17", "37"]
        past["members"]["7"] = past["members"].pop("6")
        past["clear"] = True
        db.execute("INSERT INTO events(ts,script,event_type,payload) VALUES(5,'test','enemy.observed',?)",
                   (json.dumps(data),))
    review = latest_review(store, state, 3, 20)
    assert review["restore"] == ("6", "7")
    result = preview(state, review, levels)
    assert "把刀6换回刀7" in result["formation"]["train_note"]
    assert [r["name"] for r in result["formation"]["candidates"]][-2:] == ["刀5", "刀7"]
    teams = state["formation"]["teams"]
    teams["2"] = dict(home=True, slots=dict.fromkeys("123456"))
    teams["2"]["slots"]["1"] = 7
    assert "刀7" not in str(preview(state, review, levels)["formation"])
    state["swords"]["7"]["equip_serial_id1"] = 777
    assert "restore" not in latest_review(store, state, 3, 20)
    state["swords"]["7"]["equip_serial_id1"] = 37
    past["clear"] = False
    with store._conn() as db:
        db.execute("INSERT INTO events(ts,script,event_type,payload) VALUES(7,'test','enemy.observed',?)",
                   (json.dumps(data),))
    assert "restore" not in latest_review(store, state, 3, 20)


def test_defeat_or_incomplete_records_do_not_promote(tmp_path):
    for key in ("defeat", "incomplete"):
        store, state = scenario(tmp_path / key, **{key: True})
        review = latest_review(store, state, 3, 20)
        if key == "defeat":
            assert not review["clear"]
        else:
            assert review is None
        assert "练级 4 振" in preview(state, review)["summary"]


def test_keep_proven_five_learner_lineup(tmp_path):
    store, state = scenario(tmp_path)
    review = latest_review(store, state, 3, 20)
    state["formation"]["teams"]["3"]["slots"]["6"] = 7
    review["members"]["7"] = dict(review["members"].pop("6"), level=48)
    result = preview(state, review)
    assert "练级 5 振" in result["summary"]
    assert [r["name"] for r in result["formation"]["candidates"][-2:]] == ["刀7", "刀5"]


def test_both_guards_go_last_in_original_order_even_after_captain_swap(tmp_path):
    _, state = scenario(tmp_path)
    state["formation"]["teams"]["3"]["slots"] = dict(zip("123456", [6, 1, 5, 2, 3, 4]))
    rows = preview(state, None)["formation"]["candidates"]
    assert [r["name"] for r in rows] == ["刀2", "刀1", "刀3", "刀4", "刀6", "刀5"]
