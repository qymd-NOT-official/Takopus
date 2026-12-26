from fractions import Fraction

from touken.battlefield import Battlefield
from touken.combat import compare_event, effective_guard, event_power, jp_ranged_band
from touken.hanafuda_lineup import suggest_ultra

DAY = Battlefield(time="昼", place="屋外", difficulty=7)


def member(kind="短刀", level=42, fatigue=49, stats=(112, 86, 81)):
    return dict(type=kind, level=level, fatigue=fatigue, form="kiwame",
                stats=dict(zip(("机动", "打击", "统率"), stats)))


def test_same_level_different_roles():
    fast = compare_event(member(), DAY)
    middle = compare_event(member("胁差", fatigue=100, stats=(83, 103, 94)), DAY)
    heavy = compare_event(member("太刀", fatigue=65, stats=(68, 127, 129)), DAY)
    assert [p["speed"] for p in (fast, middle, heavy)] == [300, 289, 218]
    assert [p["guard"] for p in (fast, middle, heavy)] == [36.2, 54.5, 69]
    assert heavy["old_strike"] == 99.3 and heavy["new_strike"] == 149.7
    assert compare_event(member("打刀"), DAY, 3)["old_strike"] > compare_event(member("打刀"), DAY, 2)["old_strike"]


def test_gear_and_horse_only_added_once_and_before_rounding():
    row = member("太刀", 50, 50, (51, 100, 100))
    def power(place):
        return event_power(row, Battlefield(time="昼", place=place), version="new",
                           gear={"机动": 3}, horse={"机动": 5}, formation="逆行")
    assert [power(p).speed for p in ("屋外", "市街", "屋内")] == [254, 244, 233]
    assert power("屋内").strike == Fraction(356, 3)
    assert power("屋外").guard == 57
    assert power(None) is None


def test_normal_single_hit_requires_target_and_applies_level_gap():
    row = member(level=50, stats=(100, 100, 100))
    p = event_power(row, DAY, version="new")
    assert p.body_hit(enemy_level=50, enemy_guard=None) is None
    assert p.body_hit(enemy_level=50, enemy_guard=50) == 99 * 6
    assert p.body_hit(enemy_level=50, enemy_guard=50, enemy_kiwame=True) == 50 * 6
    assert p.body_hit(enemy_level=50, enemy_guard=200) == 6
    assert event_power(dict(row, form="normal"), DAY, version="old").strike == 100


def test_incomplete_or_unsupported_is_not_zero_strength():
    assert compare_event(dict(member(), stats={}), DAY) is None
    assert compare_event(member(), Battlefield(time="夜")) is None
    assert compare_event(member("打刀"), DAY)["old_strike"] is None
    assert compare_event(member("剑"), DAY)["old_strike"] is None
    assert compare_event(member(fatigue=19), DAY) is None
    assert compare_event(member(fatigue=80), DAY)["speed"] == 360
    assert compare_event(member(fatigue=81), DAY)["speed"] == 390


def test_cn_mood_stops_at_blossom_even_with_new_strike_formula():
    assert compare_event(member(fatigue=100), DAY, server="cn") == compare_event(
        member(fatigue=50), DAY, server="cn")
    assert compare_event(member(fatigue=100), DAY, server="cn")["speed"] == 360


def test_defense_cycle_wrap_and_round_before_dividing():
    cycle = ["鱼鳞", "鹤翼", "横队", "方阵", "雁行", "逆行"]
    for i, name in enumerate(cycle):
        following = cycle[(i+1) % 6]
        assert effective_guard(30, 5, formation=name, opposing=following) == effective_guard(
            40, 5, formation=name)
        assert effective_guard(30, 5, formation=following, opposing=name) == effective_guard(
            24, 5, formation=following)
    assert effective_guard(30, 5, formation="鱼鳞", opposing="方阵") == Fraction(34, 6)
    assert effective_guard(30, 5, formation="鱼鳞", opposing="逆行") == Fraction(27, 6)


def test_day_melee_normal_uchigatana():
    row = dict(member("打刀", 5, 94, (30, 42, 55)), form="normal")
    power = event_power(row, DAY, version="new", formation="逆行", opposing="鱼鳞")
    guard = effective_guard(30, 5, formation="鱼鳞", opposing="逆行")
    assert power.strike == Fraction(85, 3)
    assert power.body_hit(enemy_level=5, enemy_guard=guard) == 15


def test_ranged_band_uses_exact_fraction_and_only_observed_conditions():
    row = dict(member("胁差", 5, 30, (30, 27, 30)), form="normal")
    def shot(unit=row, field=DAY, weapon="弓兵·特上"):
        return jp_ranged_band(unit, field, weapon, formation="方阵", opposing="雁行",
                              enemy_level=5, enemy_defense=30)
    # 29/3 - 28/6 = 5，浮点相减会向下错取成 4。
    assert shot() == (3, 5)
    assert shot(dict(row, form="kiwame")) is None
    assert shot(dict(row, type="打刀")) is None
    assert shot(dict(row, stats={"机动": 30, "打击": 16, "统率": 30})) is None
    assert shot(field=Battlefield(time="夜", place="屋外")) is None
    assert shot(field=Battlefield(time="昼", place="屋外", no_ranged=True)) is None
    short = dict(row, type="短刀")
    assert shot(short, DAY, "铳兵") is None
    for weather in ("晴", "雨", "雾雨"):
        field = Battlefield(time="昼", place="屋外", weather=weather)
        assert shot(short, field, "铳兵") == ((3, 5) if weather == "晴" else None)


def test_training_and_retention_first_then_single_target_comparison():
    teams = {"3": dict(home=True, slots=dict.fromkeys("123456"))}
    rows = []
    for n in range(8):
        row = member("太刀" if n == 0 else "短刀", level=99 if n == 7 else 42,
                     stats=(50, 50, 50) if n == 0 else (100, 120, 90))
        row.update(name=str(n), lineup=dict(serial_id=n+1, survival=50, survival_max=50,
                                            stats=row.pop("stats"), equipment_serials={}))
        rows.append(row)

    def picks():
        return {r["name"] for r in suggest_ultra(rows, teams, 3, DAY)[0]["candidates"]}

    assert picks() == set("123456")
    rows[0]["lineup"]["stats"]["机动"] = 150
    assert picks() == set("012345")
    rows[0]["lineup"]["stats"]["机动"] = 50
    teams["3"]["slots"]["1"] = 1
    assert picks() == set("012345")
