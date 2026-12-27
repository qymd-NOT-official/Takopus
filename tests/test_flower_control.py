import pytest

from touken.event_briefing import load_rules
from touken.flower_control import battle_morale, flower_forecast, honor_schedule, lineup_forecasts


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


def test_captain_refund_arrives_too_late():
    assert honor_schedule([(HEISHI, 53, True)], RULES) is None
    assert "补到 56" in flower_forecast(HEISHI, 53, RULES, captain=True)
    assert honor_schedule([(HEISHI, 53, False)], RULES) == ((1, 0), (4, 0), (7, 0))
    assert "至少要拿 3 次誉" in flower_forecast(HEISHI, 100, RULES)


def test_one_honor_cannot_go_to_both_swords():
    def forecasts(mood):
        return lineup_forecasts([dict(name=name, fatigue=mood)
                                 for name in ("老板", HEISHI, "七星剑")], RULES)
    # 两振都需要第一战的誉。满气力时则都要最后一战的誉才能回满。
    assert "无法全程保花" in forecasts(53)[-1]
    assert "不拿誉也能全程保花。每战只有一个誉，无法同时" in forecasts(100)[-1]
    assert "合拿 5 次誉" in forecasts(57)[-1]
    members = [(HEISHI, 57, False), ("七星剑", 57, False)]
    turns = honor_schedule(members, RULES)
    assert len(dict(turns)) == len(turns) == 5
    for i, (name, start, captain) in enumerate(members):
        mood = start
        for turn in range(1, 11):
            during, mood = battle_morale(mood, RULES, skill=name, captain=captain,
                                         honor=dict(turns).get(turn) == i)
            assert during >= 50
        assert mood >= start
