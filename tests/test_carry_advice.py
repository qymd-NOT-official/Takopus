from copy import deepcopy

import pytest

from touken.battlefield import Battlefield
from touken.carry_advice import carry_advice
from touken.event_briefing import build_briefing, load_guide


def team(**overrides):
    return [dict(dict(name=f"成员{i}", type="短刀", form="normal", level=95, fatigue=80),
                 **overrides) for i in range(6)]


@pytest.mark.parametrize("difficulty,form,limit", [(1, "normal", 3), (4, "normal", 2), (7, "kiwame", 1)])
def test_same_six_at_different_difficulties(difficulty, form, limit):
    field = Battlefield(difficulty, "昼", "屋外")
    rows = team(form=form)
    saved = deepcopy(rows)
    note = carry_advice(field, rows)
    assert f"最多试带{limit}振" in note and "6振符合" in note
    assert rows == saved


def test_one_map_different_reserves():
    field = Battlefield(2, "昼", "屋外")
    rows = team(fatigue=49)
    assert "最多试带1振" in carry_advice(field, rows)
    assert "最多试带1振" in carry_advice(field, team(), fast_spear=True)
    rows[0]["fatigue"] = None
    rows[1]["level"] = 49
    rows[2]["form"] = "unknown"
    rows[3]["injury"] = "重伤"
    note = carry_advice(field, rows)
    assert all(s in note for s in ("2振符合", "气力未知", "练度不足", "形态", "有伤", "先不加"))
    assert "暂不估" in carry_advice(field, rows[:5])
    assert "暂不估" in carry_advice(Battlefield(2), rows)


def test_field_disadvantages_are_not_offset_by_max_level():
    rows = team(type="太刀", level=99, form="kiwame")
    assert "6振夜战削弱" in carry_advice(Battlefield(6, "夜", "屋外"), rows)
    assert "6振屋内打击降低" in carry_advice(Battlefield(6, "昼", "屋内"), rows)
    assert "没有更高一档" in carry_advice(Battlefield(10, "昼", "屋外"), rows)


def test_map_advice_replaces_generic_copy_only_for_known_maps():
    guide = {e["id"]: e for e in load_guide()["entries"]}
    report = build_briefing(guide["map-5-4"], team(type="太刀"))
    assert "检非违使" in report["formation"]["train_note"]
    assert "最多试带2振" in report["formation"]["train_note"]
    assert "检非违使" not in build_briefing(guide["map-1-1"], team(type="太刀"))["formation"]["train_note"]
