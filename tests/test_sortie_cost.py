from types import SimpleNamespace

import pytest

from touken import sortie_cost as cost, sortie_experience as xp


def member(hp=25, equip=12, soldiers=10):
    row = dict(serial_id=30, sword_id=86, level=40, exp=1000, hp=hp, hp_max=50,
               equip_serial_id1=equip, equip_serial_id2=None, equip_serial_id3=None,
               soldier1=soldiers)
    return xp.roster({"1": 30}, {"30": row})


@pytest.mark.parametrize("serial,left,lost", [(12, 9, 0), (12, 1, 0), (12, 0, 1),
                                               (None, 0, 1), (13, 10, None)])
def test_only_destroyed_troops_count(serial, left, lost):
    m = xp.delta(member(), member(25, serial, left))["members"][0]
    assert m["troops_lost"] == lost
    assert m["damage"] == m["repair_seconds"] == 0


def test_old_wounds_not_charged_again():
    m = xp.delta(member(), member(23))["members"][0]
    assert m["damage"] == 2
    assert m["repair_materials"] == [16, 16, 10, 16]
    assert m["repair_seconds"] == 1200
    fresh = xp.delta(member(50), member(48))["members"][0]
    assert fresh["repair_seconds"] == 1230
    assert "新增手入约 21 分" in cost.describe([fresh])


def test_unknown_fields_do_not_hide_experience_or_become_zero():
    new = member(20)
    new["30"].update(max_hp=51, gear=None, exp=1111)
    result = xp.delta(member(), new)
    assert result["effective"] == 111
    assert "战损待核对" in xp.summary(result)
    assert cost.snapshot({"equip_serial_id1": 12}) is None


@pytest.mark.parametrize("kind,rare,name,form,level,expected", [
    ("打刀", 3, "千子村正", "kiwame", 11, ([8, 13, 13, 6], 470)),
    ("太刀", 3, "小狐丸", "normal", 12, ([2, 5, 5, 1], 510)),
    ("太刀", 3, "小狐丸", "kiwame", 100, ([4, 7, 7, 3], None)),
    ("脇差", 2, "脇差", "normal", 12, ([2, 4, 0, 2], 210)),
])
def test_standard_repair(kind, rare, name, form, level, expected):
    found = (1, dict(type=kind, rarity=rare, name_zh=name), form)
    assert cost.estimate(found, level, 1, True) == expected


def test_history_time_and_damage_are_separate():
    data = xp.delta(member(), member(23, 12, 0))
    data["members"][0]["effective"] = 300
    p = dict(data, chapter=5, map_no=4, retreat_before_boss=True, seconds=45)
    store = SimpleNamespace(recent_events=lambda *a, **kw: [
        {"payload": dict(p, prep_seconds=15)}, {"payload": p}])
    line = xp.history(store, ["30"], 5, 4, True, ["30"])
    assert "含整备 15 秒" in line and "18,000" in line and "损失刀装 1 件" in line
    assert "损失生存 2" in line and "新增手入约 20 分" in line
