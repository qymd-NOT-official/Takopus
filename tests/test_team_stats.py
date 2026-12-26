import pytest

from touken.team_stats import FIELDS, SLOTS, team_stats


def test_team_stats_include_horses_and_troops_once_and_use_max_hp():
    row = dict(zip(FIELDS, ("57", "90", "80", "140", "40", "115", "110", "52")))
    row.update(hp=22, scout_up=20, **dict.fromkeys(SLOTS))
    rows = [row.copy() for _ in range(6)]
    stock = []
    for n, member in enumerate(rows):
        for slot, equip in zip((SLOTS[0], SLOTS[1], SLOTS[3]), (30, 130, 10001 + n)):
            serial = len(stock) + 1
            member[slot] = str(serial)
            stock.append(dict(serial_id=serial, equip_id=str(equip), soldier=1))
    assert team_stats(rows, stock) == dict(hp_max=342, atk=581, **{"def": 490}, mobile=915,
                                          back=282, scout=752, hide=662, loyalties=312)


@pytest.mark.parametrize("field", ["horse_serial_id", "equip_serial_id2", "artifact_serial_id1"])
def test_unresolved_gear_is_not_an_empty_slot(field):
    row = dict.fromkeys(SLOTS)
    row[field] = 9
    assert team_stats([row], []) is None
    assert team_stats([row], [dict(serial_id=9, equip_id=99999)]) is None


def test_missing_value_is_local_and_duplicate_item_is_not_counted_twice():
    row = dict.fromkeys(SLOTS)
    row.update(scout=50, equip_serial_id1=7)
    stock = [dict(serial_id=7, equip_id=3)]
    result = team_stats([row], stock)
    assert result["scout"] == 53 and result["loyalties"] is None
    assert team_stats([row, row.copy()], stock) is None
