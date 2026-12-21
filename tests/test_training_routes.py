import pytest

from panel import training_routes as routes


def squad(level=80, kind="短刀", form="kiwame"):
    return [dict(kind=kind, form=form, level=level, injury=None, mood=70, scout=85) for _ in range(6)]


def advice(members, retreat=True, inventory=None):
    return routes.assess(members, dict(team_no=2, chapter=7, map_no=4, repair_threshold="heavy",
                                        retreat_before_boss=retreat), inventory=inventory)


def row(plan, stage, title=""):
    return next(r for r in plan["rows"] if r["stage"] == stage and title in r["title"])


@pytest.mark.parametrize("total,line", [(319, "长线"), (320, "中线"), (499, "中线"), (500, "短线")])
def test_scout_thresholds(total, line):
    members = squad(form="normal" if total < 320 else "kiwame")
    for m in members:
        m["scout"] = total // 6
    members[0]["scout"] += total % 6
    result = advice(members)
    assert result["line"] == line and result["rows"][0]["fits"]
    members[0]["scout"] = 0
    assert not advice(members)["rows"][0]["fits"]


def test_short_route_and_protection():
    members = squad(55)
    assert row(advice(members), "7-4")["fits"]
    assert not row(advice(members, False), "7-4")["fits"]
    members[1]["mood"] = 49
    assert not any(r["fits"] for r in advice(members)["rows"])
    members[1].update(mood=100, injury="重伤")
    assert "伤停" in advice(members)["caution"]


def test_bridge_drops_and_album():
    inventory = (set(), True, {"千子村正": [3]}, 6)
    plan = advice(squad(), False, inventory)
    assert row(plan, "8-2", "不过桥")["drops"] == ""
    assert "日向正宗（刀帐未见）" in row(plan, "8-2", "进王")["drops"]
    assert "千子村正（乱舞）" in row(plan, "7-4")["drops"]
    retreat = advice(squad(), True, inventory)
    assert "日向正宗" not in str(retreat) and "数珠丸恒次" not in str(retreat)
    assert "刀帐未见" not in str(advice(squad(), False, (set(), False, {}, 0)))


def test_counter_and_mixed():
    members = squad(kind="太刀")
    assert not row(advice(members), "8-1")["fits"]
    for member in members:
        member["injury"] = "中伤"
    assert row(advice(members), "8-1")["fits"]
    members[0]["kind"] = "打刀"
    assert row(advice(members), "8-2", "不过桥")["fits"]
    members[0]["kind"] = "枪"
    assert not row(advice(members), "8-2", "不过桥")["fits"]
