import pytest

from touken.event_briefing import load_rules
from touken.flower_control import battle_morale, flower_forecast


RULES = load_rules()["fatigue"]
HEISHI = "丙子椒林剑"


@pytest.mark.parametrize("rank,expected", [
    ("S", 71), ("A", 70), ("B", 69), ("C", 68), ("败北", 54),
])
def test_captain_no_skill_no_map_charge(rank, expected):
    assert battle_morale(57, RULES, captain=True, rank=rank, honor=True) == (57, expected)


@pytest.mark.parametrize("name,captain,start,during,after", [
    (HEISHI, False, 52, 49, 59),
    (HEISHI, True, 55, 49, 62),
    ("七星剑", True, 54, 49, 62),
    ("七星剑", False, 51, 49, 59),
    (HEISHI, False, 100, 97, 100),
])
def test_flower_loss_before_honor(name, captain, start, during, after):
    assert battle_morale(start, RULES, skill=name, captain=captain, honor=True) == (during, after)


def test_first_loss_is_during_skill_not_settlement():
    def predict(value, captain=False):
        return flower_forecast(HEISHI, value, RULES, captain=captain)
    assert "掉花" not in predict(49)
    assert "发动时就会掉花" in predict(50)
    assert "发动时就会掉花" in predict(52)
    assert "第 2 战" in predict(53)
    assert "发动时就会掉花" in predict(55, True)
    assert "第 2 战" in predict(56, True)
    assert "第 3 战" in predict(57)
    assert "无法发动" in predict(19)
    assert not predict(None)
    assert not predict(-1)
    assert not flower_forecast("短刀", 50, RULES)
