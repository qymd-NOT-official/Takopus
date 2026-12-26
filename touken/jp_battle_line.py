"""日服普通昼战的战线复核。双方各自以向前为正，按一次出手结算，不逐段累加。"""
from dataclasses import dataclass


RETIRE = -10


def team_advance(kind, critical):
    """仅覆盖已观察到的普通刀种。未知时不按平击处理。"""
    if type(critical) is not bool or kind not in ("短刀", "胁差", "打刀", "太刀"):
        return None
    if not critical:
        return 0
    return 2 if kind == "胁差" else 1


@dataclass(frozen=True)
class LineChange:
    advance: int
    extra_retreat: int | None
    defeated: bool
    pushed_out: bool


def review_melee(kind, critical, *, attackers, defenders, target, remaining_hp):
    """核对单目标的一次出手。两侧各传入按站位排列的 (前, 后) 坐标对，target 从 1 起算。

    远战已退场者起算位置为 -10。直接目标到达边界时无法还原额外击退量。
    返回 None 表示资料不足或观测不符合已知规则，不能用来判定出阵安全。
    """
    advance = team_advance(kind, critical)
    if (advance is None or not attackers or type(target) is not int
            or not 1 <= target <= len(defenders)
            or type(remaining_hp) is not int or remaining_hp < 0):
        return None
    for group, shift, direct in ((attackers, advance, None), (defenders, -advance, target)):
        for slot, (before, after) in enumerate(group, 1):
            if type(before) is not int or type(after) is not int or min(before, after) < RETIRE:
                return None
            if slot == direct:
                continue
            expected = RETIRE if before == RETIRE else max(RETIRE, before + shift)
            if after != expected:
                return None

    before, after = defenders[target - 1]
    if before == RETIRE or after > max(RETIRE, before - advance):
        return None
    if after == RETIRE:
        return LineChange(advance, None, remaining_hp == 0, remaining_hp > 0)
    if not remaining_hp:
        return None
    return LineChange(advance, before - advance - after, False, False)
