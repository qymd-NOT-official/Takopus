import pytest

from touken.jp_battle_line import LineChange, review_melee, team_advance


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
    assert change == LineChange(1, None, defeated, pushed)


def test_unknown_or_inconsistent_observations_are_not_normal_hits():
    assert team_advance("打刀", True) == team_advance("太刀", True) == 1
    assert team_advance("枪", True) is None
    assert team_advance("短刀", None) is None
    for defenders, hp in [([(0, -1), (0, 0)], 10), ([(0, -1)], 0),
                          ([(-10, -10)], 0), ([(0, -10)], None)]:
        assert review_melee("打刀", True, attackers=[(0, 1)], defenders=defenders,
                            target=1, remaining_hp=hp) is None
