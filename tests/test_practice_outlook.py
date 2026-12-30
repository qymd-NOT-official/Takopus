import pytest

from touken.jp_practice import PracticeWatch
from touken.practice_outlook import compare, lineups


def panels(ours=49, theirs=49):
    sword = dict(sword_id=43, level=50, hp=32, atk=50, mobile=60, fatigue=ours,
                 equip_serial_id1=7, equip_serial_id2=None, equip_serial_id3=None,
                 horse_serial_id=None)
    sword["def"] = 50
    party = {"slot": {k: {"serial_id": 1 if k == "1" else None} for k in "123456"}}
    equip = {"7": {"equip_id": 7, "soldier": 8}}
    summary = {"status": 0, "summary": {k: {"sword_id": 43, "rank": 0} for k in "12345"},
               "party": {"2": party}, "equip": equip}
    offer = {"status": 0, "sword": {"1": sword}, "enemy_sword": {"1": dict(sword, fatigue=theirs)},
             "enemy_party": {"1": party}, "enemy_equip": equip}
    return summary, offer


@pytest.mark.parametrize("server", ["cn", "jp"])
def test_only_player_gets_sakura(server):
    summary, offer = panels(49, 100)
    plain = compare(lineups(summary, offer), 2, server)
    assert offer["enemy_sword"]["1"]["fatigue"] == 100
    assert plain == compare(lineups(*panels(49, 49)), 2, server)
    assert len(plain.cases) == 36
    assert plain.cases[0][:2] == plain.cases[0][2:]
    assert plain.cases[0][0] == 0
    bloom = compare(lineups(*panels(50, 100)), "2", server)
    assert bloom.cases[0][0] == 1
    assert bloom.cases[0][2] == 0
    assert bloom == compare(lineups(*panels(50, 49)), 2, server)


def test_jp_panel_refresh_and_fixed_formation():
    watch = PracticeWatch()
    summary, offer = panels(81, 100)
    watch._accept_update(summary)
    watch.begin_offer()
    watch._accept_update(offer)
    assert watch.members(0)
    assert watch.lineup[0][2][0]["stats"]["机动"] == 62
    assert watch.lineup[1][0]["fatigue"] == 49
    fixed = compare(watch.lineup, 2, "jp", "逆行阵")
    assert len(fixed.cases) == 6
    assert all(x == 1 and y == 0 for x, _, y, _ in fixed.cases)
    watch.begin_offer()
    assert watch.lineup is None


def test_missing_panel_does_not_predict():
    summary, offer = panels()
    assert compare(lineups(summary, offer), 1, "jp") is None
    offer["enemy_equip"] = {}
    assert lineups(summary, offer) is None
    summary, offer = panels()
    del offer["sword"]["1"]["fatigue"]
    assert compare(lineups(summary, offer), 2, "cn") is None


def test_unarmored_target_checks_hp():
    summary, offer = panels()
    target = offer["enemy_sword"]["1"]
    target.update(equip_serial_id1=None, hp=1)
    assert compare(lineups(summary, offer), 2, "cn").cases[0][1] == 1
    target["hp"] = 9999
    assert compare(lineups(summary, offer), 2, "cn").cases[0][1] == 0


def treasure(ref, **changes):
    return {"serial_id": ref, "equip_sword_serial_id": 1,
            "atk": 2, "def": 3, "mobile": "2", **changes}


def test_watch_applies_each_sides_own_treasures_once():
    summary, offer = panels()
    summary["artifact"] = {"7": treasure(7, atk=0, comment="private")}
    offer["sword"]["1"]["artifact_serial_id2"] = 7
    offer["enemy_sword"]["1"].update(artifact_serial_id1=7, artifact_serial_id2=8)
    offer["enemy_artifact"] = {"7": treasure(7), "8": treasure(8, mobile=0)}
    watch = PracticeWatch()
    watch._accept_update(summary)
    assert "comment" not in watch._panel[1]["artifact"]["7"]
    watch.begin_offer()
    watch._accept_update(offer)
    assert watch.members(0)
    ours, enemy = watch.lineup
    assert ours[2][0]["stats"] == {"打击": 50, "统率": 53, "机动": 64}
    assert enemy[0]["stats"] == {"打击": 54, "统率": 56, "机动": 64}
    assert offer["enemy_sword"]["1"]["atk"] == 50
    assert len(compare(watch.lineup, 2, "jp").cases) == 36


def test_newer_own_treasure_table_supersedes_summary():
    summary, offer = panels()
    offer["sword"]["1"]["artifact_serial_id1"] = "8"
    summary["artifact"] = {"8": treasure(8)}
    offer["artifact"] = {"8": treasure(8, atk=4)}
    assert lineups(summary, offer)[0][2][0]["stats"]["打击"] == 54
    offer["artifact"] = {}
    assert compare(lineups(summary, offer), 2, "cn") is None


@pytest.mark.parametrize("items", [
    None, {}, {"7": treasure(8)}, {"7": treasure(7, equip_sword_serial_id=2)},
    {"7": treasure(7, mobile=None)}, {"7": treasure(7, atk="unknown")},
    {"7": {"atk": 0, "def": 0, "equip_sword_serial_id": 1}},
])
def test_incomplete_or_mismatched_treasure_blocks_prediction(items):
    summary, offer = panels()
    offer["enemy_sword"]["1"]["artifact_serial_id1"] = 7
    offer["enemy_artifact"] = items
    assert lineups(summary, offer) is None


def test_duplicate_treasure_cannot_be_counted_twice():
    summary, offer = panels()
    offer["enemy_sword"]["1"].update(artifact_serial_id1=7, artifact_serial_id2="7")
    offer["enemy_artifact"] = {"7": treasure(7)}
    assert lineups(summary, offer) is None
