from panel.honor_advice import advice
from touken.enemy_archive import sync_cn_encounters
from touken.honor_review import margins, review_honor
from touken.telemetry import TelemetryStore


def party():
    return {str(i): dict(sword_id=sid, serial_id=str(100+i), fatigue=90-i,
                         equip_serial_id1=i, equip_serial_id2=None, equip_serial_id3=0,
                         horse_serial_id=None, equip_id1=12, init_soldier1=12)
            for i, sid in enumerate([3, 4, 208], 1)}


def hit(n, damage):
    return {"atk": str(100+n), "def": [{"damage": [{"sword": damage, "soldier1": 3}]}]}


def battle():
    return dict(now_time=1798000000, player=dict(party=party()),
                enemy=dict(party={"1": dict(sword_id=999)}),
                result=dict(mvp="102"), first_atk={}, preemptive_attack=[hit(2, 7)],
                battle=[dict(attacks=[hit(1, 4), hit(3, 7)])])


def test_preemptive_tie_and_captain_priority():
    b = battle()
    h = review_honor(b)
    assert h["damage"] == {"1": 7, "2": 10, "3": 10}
    assert list(margins([h], "3")) == [(1, 0)]
    b["result"]["mvp"] = 101
    assert "damage" not in review_honor(b)
    b["battle"][0]["attacks"][0] = hit(1, 7)
    assert list(margins([review_honor(b)], "3")) == [(1, 1)]
    b["battle"][0]["attacks"][0]["double"] = 102
    assert "damage" not in review_honor(b)


def test_only_attribute_unambiguous_ranged_damage():
    b = battle()
    b["first_atk"] = {"bow": {"enemy": {"99": {"def": [{"soldier1": 5}]}}}}
    b["player"]["party"]["2"]["equip_id1"] = 27
    assert review_honor(b)["damage"]["2"] == 15
    b["player"]["party"]["1"]["equip_id1"] = 27
    h = review_honor(b)
    assert h["winner"] == "2" and "damage" not in h
    b["result"]["mvp"] = 0
    assert review_honor(b) is None


def test_enrich_old_event_once_and_match_exact_formation(tmp_path):
    store = TelemetryStore(tmp_path / "book.db")
    b = battle()
    events = [dict(endpoint="/sally/sally", direction="C->S", payload=dict(episode_id=5, field_id=4)),
              dict(endpoint="/sally/sally", direction="S->C", status=200, payload={}),
              dict(endpoint="/battle/battle", direction="S->C", status=200, payload=dict(b, result={}))]
    assert sync_cn_encounters(store, events) == 1
    params = dict(chapter=5, map_no=4, team_no=1)
    state = dict(formation={"teams": {"1": {"slots": {"1": 101, "2": 102, "3": 103}}}},
                 swords={r["serial_id"]: r for r in party().values()})
    def note():
        return advice(params, state=state, store=store)
    assert note() is None
    events[-1]["payload"] = b
    assert sync_cn_encounters(store, events) == sync_cn_encounters(store, events) == 0
    assert "调到二号位能多拿 1 次" in note()
    assert len(store.recent_events(event_type="enemy.observed")) == 1
    params["map_no"] = 3
    assert note() is None
    params["map_no"] = 4
    state["swords"]["103"]["equip_serial_id1"] = 51
    assert note() is None
