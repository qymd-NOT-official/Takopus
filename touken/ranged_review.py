"""国服远战实绩与校准样本。按受击对象分组的记录不能等同于发射次数。"""
from collections import Counter

from .combat_review import _rule, damage_band

WEAPONS = ("bow", "gun", "stone")
_GEAR = {"bow": {25, 26, 27}, "gun": {28, 29, 30, 130}, "stone": {1, 2, 3}}


def candidate_band(rule, shooter, target, ours):
    """日服普通昼战假设只用来对照，不用于出阵或推断会心。"""
    if not shooter or rule != "ordinary":
        return None
    band = damage_band(rule, shooter, target, ours, False)
    if band and band[0] > 1:
        base = band[0]
        return [base * 2 // 3, base]


def _side(battle, opening, side, other, rule):
    targets = {str(v["serial_id"]): v for v in battle[other]["party"].values() if v}
    shooters = battle[side]["party"]
    result, remaining = {}, {}
    for weapon in WEAPONS:
        groups = (opening.get(weapon) or {}).get(other)
        if not groups:
            continue
        counts, samples = Counter(battles=1), []
        for key, group in groups.items():
            target = targets[str(key)]
            left = remaining.setdefault(str(key), {"sword": target["init_hp"], **{
                f"soldier{i}": target[f"init_soldier{i}"] for i in range(1, 5)
                if f"init_soldier{i}" in target}})
            if group.get("is_dodge"):
                counts["dodge_groups"] += 1
            pos = str(group.get("party_order"))
            for index, hit in enumerate(group["def"]):
                counts["hits"] += 1
                # 同一目标的后续命中可能来自不同刀，不能套用首发面板。
                shooter = shooters.get(pos) if index == 0 else None
                if shooter and not any(shooter.get(f"equip_id{i}") in _GEAR[weapon]
                                       and (shooter.get(f"init_soldier{i}") or 0) > 0
                                       for i in range(1, 5)):
                    shooter = None
                band = candidate_band(rule, shooter, target, side == "player")
                if band:
                    counts["attributed_groups"] += 1
                    if any(hit.get(k, 0) > band[1] for k in left):
                        counts["above_upper"] += 1
                for slot, amount in hit.items():
                    if not amount or slot != "sword" and not slot.startswith("soldier"):
                        continue
                    before = left[slot]
                    if type(amount) is not int or not 0 < amount <= before:
                        raise ValueError("远战伤害超出剩余值")
                    left[slot] -= amount
                    body = slot == "sword"
                    if amount == before:
                        counts["defeated" if body else "broken"] += 1
                    if amount == before or body and other == "player" and amount == before - 1:
                        counts["capped"] += 1
                    elif amount == 1:
                        counts["floor"] += 1
                    elif not shooter:
                        counts["unassigned"] += 1
                    else:
                        counts["samples"] += 1
                        if band:
                            counts["inside" if band[0] <= amount <= band[1] else "outside"] += 1
                        samples.append(dict(slot=slot, actual=amount, candidate=band,
                            attacker=shooter["sword_id"], defender=target["sword_id"],
                            attack_level=shooter["level"], defense_level=target["level"],
                            kind=shooter["type"], atk=shooter["atk"], guard=target["def"]))
        result[weapon] = dict(counts=dict(counts), samples=samples)
    return result


def review_ranged(battle, location):
    opening = battle.get("first_atk")
    if not isinstance(opening, dict):
        return None
    try:
        result = {}
        for side, other in (("player", "enemy"), ("enemy", "player")):
            review = _side(battle, opening, side, other, _rule(location))
            if review:
                result[side] = review
        return result
    except (KeyError, TypeError, ValueError, AttributeError, OverflowError):
        return None


def accumulate(summary, review):
    for side, weapons in review.items():
        for weapon, data in weapons.items():
            summary.setdefault(side, {}).setdefault(weapon, Counter()).update(data["counts"])
