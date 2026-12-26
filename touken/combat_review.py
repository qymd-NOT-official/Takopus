"""国服战后核对。使用当场修正后的面板，不推断出阵前胜率。"""
from collections import Counter
from fractions import Fraction

from .combat import Power
from .sword_db import find_game_sword


def _rule(location):
    if location.get("powerful"):
        return None
    mode = location.get("mode")
    chapter = location.get("chapter")
    if mode == "sortie" and chapter == 8 and location.get("field") == 2:
        return "8-2"
    if (mode == "sortie" and chapter in range(1, 7)
            or mode == "yosari" and chapter == 1 and location.get("field") == 4
            or mode == "event" and location.get("event_id") == 12034):
        return "ordinary"
    return None


def damage_band(rule, attacker, defender, ours, body):
    atk, guard, kind = attacker["atk"], defender["def"], attacker["type"]
    if not all(type(n) is int and n > 0 for n in (atk, guard, kind)) or kind > 8:
        return None
    if rule == "8-2":
        pct = {4: 120, 5: 90, 6: 60, 7: 20}.get(kind, 100)
        # 8-2 没有本体十位倍率，约 ±5%。先乘乱数，最后取整。
        value = (10 * atk - 3 * guard) * pct
        return tuple(max(1, value * roll // 300000) for roll in (95, 105))
    friend = attacker if ours else defender
    found = find_game_sword(int(friend["sword_id"]))
    if not found or found[2] not in ("kiwame", "normal"):
        return None
    extreme = found[2] == "kiwame"
    pct = {3: 65, 4: 85, 6: 60, 7: 35}.get(kind, 100)
    power = Power(0, Fraction(atk, 3), 0, pct, attacker["level"], ours and extreme)
    predict = power.body_hit if body else power.base_hit
    hit = predict(enemy_level=defender["level"], enemy_guard=Fraction(guard, 6),
                  enemy_kiwame=not ours and extreme)
    return hit, hit


def _review(battle, rule):
    units, remaining = {}, {}
    for side in ("player", "enemy"):
        for row in battle[side]["party"].values():
            if not row:
                continue
            key = str(row["serial_id"])
            if key in units:
                return None
            units[key] = side, row
            remaining[key] = {"sword": row["init_hp"], **{
                f"soldier{i}": row[f"init_soldier{i}"] for i in range(1, 5)
                if f"init_soldier{i}" in row}}

    def subtract(key, hit):
        changes = []
        for slot, amount in hit.items():
            if not amount or slot != "sword" and not slot.startswith("soldier"):
                continue
            left = remaining[key][slot]
            if type(amount) is not int or not 0 < amount <= left:
                raise ValueError("伤害超出剩余值")
            remaining[key][slot] -= amount
            changes.append((slot, amount, left))
        return changes

    opening = battle["first_atk"] or {}
    serious = set(map(str, opening.get("serious") or []))
    for weapon in ("bow", "gun", "stone", "bean"):
        for side in ("player", "enemy"):
            targets = (opening.get(weapon) or {}).get(side) or {}
            for key, target in targets.items():
                for hit in target["def"]:
                    # 远战只扣掉已消耗的生存和刀装兵力。
                    subtract(str(key), hit)

    counts, examples = Counter(), []
    for turn in battle["battle"]:
        for attack in turn["attacks"]:
            source = str(attack["atk"])
            side, attacker = units[source]
            special = (source in serious or attack.get("double") not in (None, 0, "0")
                       or any(attack.get(k) for k in ("one_on_one", "is_skill",
                                                      "is_magnification_damage", "is_companion")))
            for target in attack["def"]:
                key = str(target["serial_id"])
                other, defender = units[key]
                serious.update(map(str, target.get("serious") or []))
                for hit in target["damage"]:
                    for slot, actual, left in subtract(key, hit):
                        if target.get("critical"):
                            counts["critical"] += 1
                            continue
                        if special or other == side or target.get("is_parry") or target.get("defense"):
                            counts["excluded"] += 1
                            continue
                        body = slot == "sword"
                        band = damage_band(rule, attacker, defender, side == "player", body)
                        if not band:
                            counts["excluded"] += 1
                            continue
                        low, high = band
                        if actual == left or body and other == "player" and actual == left - 1:
                            category, ok = "capped", high >= actual
                        else:
                            minimum = 1 + attacker["level"] // 10 if body and rule == "ordinary" else 1
                            category = "floor" if actual == minimum else (
                                "range" if rule == "8-2" else "exact")
                            ok = low <= actual <= high
                        counts[f"{side}_{category}"] += 1
                        if not ok:
                            counts[f"{side}_{category}_miss"] += 1
                            if len(examples) < 3:
                                examples.append(dict(side=side, category=category, slot=slot,
                                    attacker=attacker["sword_id"], defender=defender["sword_id"],
                                    atk=attacker["atk"], guard=defender["def"],
                                    expected=[low, high], actual=actual, left=left))
    if counts:
        return dict(rule=rule, counts=dict(counts), examples=examples)


def review_battle(battle, location):
    rule = _rule(location)
    if rule:
        try:
            return _review(battle, rule)
        except (KeyError, TypeError, ValueError, AttributeError, OverflowError):
            # 缺少完整的伤害顺序时，保留敌军图鉴，不把半场算成核对通过。
            return None
