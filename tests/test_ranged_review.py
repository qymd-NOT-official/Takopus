import json

from touken.enemy_archive import build_enemy_archive, sync_cn_encounters
from touken.ranged_review import review_ranged
from touken.telemetry import TelemetryStore

FIELD = {"mode": "sortie", "chapter": 1, "field": 1}


def battle(*hits):
    archer = dict(serial_id="1111", sword_id=3, level=50, type=4, atk=60,
                  equip_id1=30, init_soldier1=6, init_hp=40)
    enemy = {"serial_id": "2222", "sword_id": 10001, "level": 50, "def": 60,
             "init_soldier1": 10, "init_soldier2": 8, "init_hp": 30}
    group = {"party_order": 1, "def": list(hits)}
    return dict(now_time=12345, player={"party": {"1": archer}}, enemy={"party": {"1": enemy}},
                first_atk={"gun": {"enemy": {"2222": group}}})


def test_split_damage_is_one_hit_and_later_shooter_unknown():
    b = battle(dict(soldier1=7, soldier2=8), dict(soldier1=3), dict(sword=9))
    group = review_ranged(b, FIELD)["player"]["gun"]
    assert group["counts"] == dict(battles=1, hits=3, broken=2, capped=2, samples=1,
                                    inside=1, attributed_groups=1, unassigned=1)
    sample, = group["samples"]
    assert sample["candidate"] == [5, 8] and sample["actual"] == 7
    assert "1111" not in json.dumps(group) and "2222" not in json.dumps(group)
    assert review_ranged(b, dict(FIELD, chapter=8, field=2))["player"]["gun"]["samples"][0]["candidate"] is None


def test_dodge_and_floor_are_not_formula_evidence():
    b = battle(dict(soldier1=1))
    b["first_atk"]["bow"] = {"enemy": {"2222": {"is_dodge": True, "def": []}}}
    r = review_ranged(b, FIELD)["player"]
    assert r["bow"]["counts"] == {"battles": 1, "dodge_groups": 1}
    assert r["gun"]["counts"]["floor"] == 1 and not r["gun"]["samples"]
    b["player"]["party"]["1"]["equip_id1"] = 9
    b["first_atk"]["gun"]["enemy"]["2222"]["def"] = [dict(soldier1=5)]
    assert review_ranged(b, FIELD)["player"]["gun"]["counts"]["unassigned"] == 1


def test_cross_weapon_depletion_and_invalid_record():
    b = battle(dict(soldier1=5), dict(sword=30))
    b["first_atk"]["bow"] = {"enemy": {"2222": {"def": [dict(soldier1=5)]}}}
    r = review_ranged(b, FIELD)["player"]["gun"]
    assert r["counts"]["broken"] == r["counts"]["defeated"] == 1
    assert r["counts"]["capped"] == 2 and not r["samples"]
    assert review_ranged(battle(dict(sword=31)), FIELD) is None


def test_backfill_once_and_preserve_melee(tmp_path):
    store = TelemetryStore(tmp_path / "enemy.db")
    body = battle(dict(sword=10))
    events = [dict(endpoint="/sally/sally", direction="C->S", payload=dict(episode_id=1, field_id=1)),
              dict(endpoint="/sally/sally", direction="S->C", status=200, payload={}),
              dict(endpoint="/battle/battle", direction="S->C", status=200, payload=body)]
    assert sync_cn_encounters(store, events) == 1
    assert sync_cn_encounters(store, events) == 0
    book = build_enemy_archive(store, server="cn")
    assert book["battles"] == 1 and book["damage_review"]["reviewed_battles"] == 0
    summary = book["ranged_review"]
    assert summary["counts"] == book["nodes"][0]["ranged"]
    assert summary["counts"]["player"]["gun"]["outside"] == 1
    assert summary["samples"][0]["actual"] == 10
