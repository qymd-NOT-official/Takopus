"""日服普通昼战的战线复核。双方各自以向前为正，按一次出手结算，不逐段累加。"""
from dataclasses import dataclass


RETIRE = -10
FRONT = 10

# 日服普通昼战中实际推走过整队的敌阵。按地图、敌阵、我方人数分开看。
# 各人数记录 (交手场数, 全队被推出场数, 敌胁差单场最多出手次数)。
PUSH_ENCOUNTERS = {
    (2, 4): ("大阪冬之阵丁队", 4, {5: (1, 0, 6), 6: (3, 1, 5)}),
    (4, 3): ("桶狭间乙队", 6, {1: (12, 4, 9)}),
}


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


def line_advice(chapter, map_no, size):
    """按当前人数对照历史敌阵，不将小样本频次当成本队败率。"""
    encounter = PUSH_ENCOUNTERS.get((chapter, map_no))
    if not encounter or type(size) is not int or not 1 <= size <= 6:
        return None
    name, count, records = encounter
    sample = records.get(size)
    prefix = f"战线提醒 · {chapter}-{map_no} 曾遇到{name}（{count} 振胁差）。"
    if sample:
        battles, exits, attacks = sample
        label = "单骑" if size == 1 else f"{size} 振出阵"
        evidence = f"{label}的 {battles} 场记录中，敌胁差一场最多出手 {attacks} 次"
        if exits:
            evidence += f"，有 {exits} 场满血被推出战线"
        evidence += "。"
    else:
        evidence = f"暂无同为 {size} 振的对阵记录。"
    steps = -(RETIRE // team_advance("胁差", True))
    tactic = "可带上能先手清敌的队友。" if size == 1 else "尽量抢先击破敌胁差，减少它们出手的机会。"
    return (prefix + evidence + f"从中线算，我方不推进时，敌胁差 {steps} 次会心就能推走全队。"
            + tactic)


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
