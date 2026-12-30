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
