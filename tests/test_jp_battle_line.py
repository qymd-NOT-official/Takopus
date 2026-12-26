import pytest

from touken.jp_battle_line import LineChange, line_advice, review_melee, team_advance


def test_line_advice_keeps_map_and_party_sizes_separate():
    solo = line_advice(4, 3, 1)
    assert "单骑的 12 场" in solo and "4 场满血" in solo and "5 次会心" in solo
    full = line_advice(4, 3, 6)
    assert "暂无" in full and "单骑" not in full and "12 场" not in full
    assert "3 场记录" in line_advice(2, 4, 6)
    assert "最多出手 6 次" in line_advice(2, 4, 5)
    assert "满血" not in line_advice(2, 4, 5)
    assert line_advice(1, 1, 1) is None
    assert line_advice(4, 3, 0) is None


def test_three_wakizashi_criticals_move_the_whole_team_once_each():
    # 2-4，两段各 1 的攻击交替出现。只有会心才改变整队位置。
    position = 0
    for critical, target, end in [
        (False, 3, 0), (True, 3, -2), (True, 1, -4),
        (False, 4, -4), (True, 5, -6), (False, 2, -6),
    ]:
        change = review_melee("胁差", critical, attackers=[(-position, -end), (-10, -10)],
                              defenders=[(position, end)] * 5, target=target, remaining_hp=42)
        assert change == LineChange(2 if critical else 0, 0, False, False)
        position = end


def test_single_retreat_can_stack_with_or_without_critical():
    assert review_melee("胁差", True, attackers=[(2, 4)], defenders=[(-2, -7), (-2, -4)],
                        target=1, remaining_hp=18) == LineChange(2, 3, False, False)
    assert review_melee("太刀", False, attackers=[(-4, -4)], defenders=[(4, 4), (4, 2)],
                        target=2, remaining_hp=27) == LineChange(0, 2, False, False)


@pytest.mark.parametrize("hp,defeated,pushed", [(24, False, True), (0, True, False)])
def test_retirement_needs_hp_to_distinguish_defeat_from_push(hp, defeated, pushed):
    change = review_melee("短刀", True, attackers=[(7, 8), (5, 6)],
                          defenders=[(-9, -10), (-10, -10)], target=1, remaining_hp=hp)
    assert change == LineChange(1, None, defeated, pushed, (1,) if pushed else ())


def test_last_wakizashi_critical_pushes_all_six_out_and_caps_advance():
    change = review_melee("胁差", True, attackers=[(-10, -10)] * 4 + [(9, 10)] * 2,
                          defenders=[(-9, -10)] * 6, target=6, remaining_hp=45)
    assert change == LineChange(2, None, False, True, (1, 2, 3, 4, 5, 6))
    for invalid in [(9, 11), (11, 10), (8, 9)]:
        assert review_melee("胁差", True, attackers=[invalid], defenders=[(-9, -10)],
                            target=1, remaining_hp=45) is None


def test_direct_kill_and_indirect_push_exclude_previous_retirements():
    change = review_melee("胁差", True, attackers=[(9, 10), (6, 8)],
                          defenders=[(-10, -10), (-8, -10), (0, -10), (-7, -9)],
                          target=3, remaining_hp=0)
    assert change == LineChange(2, None, True, False, (2,))


def test_solo_tachi_can_regain_ground_or_retire_with_full_hp():
    for counter, ends in [(False, [-2, -4, -6, -8, -10]), (True, [-2, -4, -3, -5, -7])]:
        pos = 0
        for index, end in enumerate(ends):
            own = [(pos, end)]
            enemy = [(-pos, -end)]
            if counter and index == 2:
                change = review_melee("太刀", True, attackers=own, defenders=enemy + [(4, -10)],
                                      target=2, remaining_hp=0)
            else:
                change = review_melee("胁差", True, attackers=enemy, defenders=own,
                                      target=1, remaining_hp=57)
            assert change.pushed_slots == ((1,) if end == -10 else ())
            pos = end


def test_unknown_or_inconsistent_observations_are_not_normal_hits():
    assert team_advance("打刀", True) == team_advance("太刀", True) == 1
    assert team_advance("枪", True) is None
    assert team_advance("大太刀", False) == 0
    assert team_advance("大太刀", True) is None
    assert team_advance("短刀", None) is None
    for defenders, hp in [([(0, -1), (0, 0)], 10), ([(0, -1)], 0),
                          ([(-10, -10)], 0), ([(0, -10)], None)]:
        assert review_melee("打刀", True, attackers=[(0, 1)], defenders=defenders,
                            target=1, remaining_hp=hp) is None
