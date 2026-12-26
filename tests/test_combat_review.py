import json

from touken.combat_review import review_battle
from touken.enemy_archive import build_enemy_archive, encounters, record_encounters, sync_cn_encounters
from touken.telemetry import TelemetryStore


CASTLE = dict(mode="event", event_id=12034)
FIELD = dict(mode="sortie", chapter=8, field=2)


def fight(*damage):
    player = dict(serial_id="11", sword_id=102, level=48, type=3, atk=146,
                  init_hp=60, init_soldier1=12)
    enemy = dict(serial_id="22", sword_id=140005, level=63, type=3,
                 init_hp=50, init_soldier1=12, **{"def": 262})
    target = dict(serial_id="22", critical=0, damage=list(damage))
    attack = {"atk": "11", "def": [target]}
    return dict(player={"party": {"1": player}}, enemy={"party": {"1": enemy}},
                first_atk={}, battle=[dict(attacks=[attack])], now_time=1800000000)


def test_ordinary_body_and_troop_are_distinct():
    battle = fight(dict(soldier1=5), dict(sword=25))
    assert review_battle(battle, CASTLE)["counts"] == {"player_exact": 2}
    battle["player"]["party"]["1"]["sword_id"] = 3
    assert review_battle(battle, CASTLE)["counts"]["player_exact_miss"] == 2


def test_opening_critical_and_followup_use_remaining_capacity():
    battle = fight(dict(soldier1=5))
    battle["first_atk"] = {"bow": {"enemy": {"22": {"def": [dict(soldier1=4)]}}}}
    hit = battle["battle"][0]["attacks"][0]["def"]
    hit.insert(0, dict(serial_id="22", critical=1, damage=[dict(soldier1=3)]))
    assert review_battle(battle, CASTLE)["counts"] == {"critical": 1, "player_capped": 1}
    hit[1]["damage"][0]["soldier1"] = 6
    assert review_battle(battle, CASTLE) is None


def test_82_random_interval_and_floor():
    battle = fight(dict(sword=39), dict(sword=1))
    battle["player"]["party"]["1"].update(atk=204, type=1)
    result = review_battle(battle, FIELD)
    assert result["counts"] == {"player_range": 1, "player_floor": 1, "player_floor_miss": 1}
    assert result["examples"][0]["expected"] == [39, 43]
    assert review_battle(battle, dict(FIELD, field=3)) is None
    assert review_battle(battle, {}) is None


def test_incoming_uses_defender_form():
    battle = fight(dict(soldier1=2))
    battle["player"]["party"]["1"].update(level=40, **{"def": 308})
    battle["enemy"]["party"]["1"].update(level=68, atk=182, type=5)
    attack = battle["battle"][0]["attacks"][0]
    attack["atk"] = "22"
    attack["def"][0]["serial_id"] = "11"
    assert review_battle(battle, CASTLE)["counts"] == {"enemy_exact": 1}


def test_old_record_enrichment_is_idempotent_and_keeps_only_summary(tmp_path):
    store = TelemetryStore(tmp_path / "db")
    events = [dict(endpoint="/sally/eventsally", direction="C->S", payload={"event_id": 12034}),
              dict(endpoint="/sally/eventsally", direction="S->C", payload={}, status=200),
              dict(endpoint="/battle/battle", direction="S->C", status=200,
                   payload=fight(dict(soldier1=6)))]
    assert record_encounters(store, encounters(events), server="cn") == 1
    for _ in range(2):
        assert sync_cn_encounters(store, events) == 0
    book = build_enemy_archive(store, server="cn")
    summary = book["damage_review"]
    assert summary["reviewed_battles"] == book["battles"] == 1
    assert summary["counts"] == {"player_exact": 1, "player_exact_miss": 1}
    assert summary["examples"][0]["expected"] == [5, 5]
    assert "serial_id" not in json.dumps(store.recent_events())
    assert book["nodes"][0]["damage_checks"] == summary["counts"]
