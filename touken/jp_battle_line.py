"""日服普通昼战的战线复核。双方各自以向前为正，按一次出手结算，不逐段累加。"""
from dataclasses import dataclass


RETIRE = -10
FRONT = 10


def team_advance(kind, critical):
    """仅覆盖已观察到的普通刀种。未知时不按平击处理。"""
    if type(critical) is not bool:
        return None
    if kind == "大太刀" and not critical:
        return 0  # 目前仅观察到单目标平击
    if kind not in ("短刀", "胁差", "打刀", "太刀"):
        return None
    if not critical:
        return 0
    return 2 if kind == "胁差" else 1


@dataclass(frozen=True)
class LineChange:
    """advance 为触边前的推进量。两个布尔值只描述直接目标，pushed_slots 含本击推离的所有站位。"""

    advance: int
    extra_retreat: int | None
    defeated: bool
    pushed_out: bool
    pushed_slots: tuple[int, ...] = ()


def review_melee(kind, critical, *, attackers, defenders, target, remaining_hp):
    """核对单目标的一次出手。两侧各传入按站位排列的 (前, 后) 坐标对，target 从 1 起算。

    remaining_hp 取直接目标受击后的本体生存，不能用结算的全队生存。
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
            if (type(before) is not int or type(after) is not int
                    or not RETIRE <= before <= FRONT or not RETIRE <= after <= FRONT):
                return None
            if slot == direct:
                continue
            expected = RETIRE if before == RETIRE else min(FRONT, max(RETIRE, before + shift))
            if after != expected:
                return None

    before, after = defenders[target - 1]
    if before == RETIRE or after > max(RETIRE, before - advance):
        return None
    if not remaining_hp and after != RETIRE:
        return None
    # 单目标攻击只有直接目标可能被击破，其余本次退场者均由战线位移推出。
    pushed = tuple(slot for slot, (start, end) in enumerate(defenders, 1)
                   if start != RETIRE and end == RETIRE and (slot != target or remaining_hp > 0))
    extra = None if after == RETIRE else before - advance - after
    return LineChange(advance, extra, remaining_hp == 0, target in pushed, pushed)
