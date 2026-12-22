"""普通合战场的战损和常规手入估值。只读，不改变伤停或手入策略。"""
from math import ceil, isqrt

# 资料与适用范围见 docs/strategy/training-routes.md。木炭、玉钢、冷却材、砥石。
_RATES = {
    "短刀": (1, (1, 2, 0, 1), (5, 5, 5, 5)),
    "脇差": (1.5, (2, 4, 0, 2), (6, 7, 5, 6)),
    "打刀": (2, (4, 4, 1, 4), (8, 8, 5, 8)),
    "太刀": (4, (4, 10, 10, 2), (8, 13, 13, 6)),
    "小狐丸": (4, (2, 5, 5, 1), (4, 7, 7, 3)),
    "大太刀": (6, (4, 12, 12, 2), (8, 15, 15, 6)),
    "槍": (2.5, (12, 12, 4, 12), (16, 16, 8, 16)),
    "薙刀": (3, (12, 12, 4, 12), (16, 16, 8, 16)),
    "剣": (5, (12, 8, 10, 16), (16, 12, 14, 19)),
}


def snapshot(row):
    """兵力只区分存续与消失。缺字段的槽位保持未知。"""
    gear = []
    for i in range(1, 4):
        key = f"equip_serial_id{i}"
        serial = row.get(key)
        if key not in row:
            return None
        if serial not in (None, "", "0", 0) and str(row.get(f"soldier{i}")) != "0":
            gear.append(str(serial))
    return sorted(gear)


def estimate(found, level, damage, fresh):
    if not damage:
        return [0] * 4, 0
    if not found or found[2] not in ("normal", "kiwame"):
        return None, None
    _, info, form = found
    kind = info.get("type")
    if kind == "打刀" and info.get("rarity") == 3:
        kind = "太刀"
    if info.get("name_zh") == "小狐丸":
        kind = "小狐丸"
    if kind not in _RATES:
        return None, None
    factor, normal, extreme = _RATES[kind]
    costs = [amount * damage for amount in (extreme if form == "kiwame" else normal)]
    if not 1 <= level <= 99:
        return costs, None
    base = level * 10 if level <= 11 else level * 5 + 50 + isqrt(level - 11) * 10
    return costs, ceil(base * factor * damage) + (30 if fresh else 0)


def losses(old, new, found):
    a, b = old.get("gear"), new.get("gear")
    lost = None
    if a is not None and b is not None and set(b) <= set(a):
        lost = len(set(a) - set(b))
    damage = costs = seconds = None
    if (old.get("max_hp") and old["max_hp"] == new.get("max_hp")
            and 0 <= new["hp"] <= old["hp"] <= old["max_hp"]):
        damage = old["hp"] - new["hp"]
        costs, seconds = estimate(found, new["level"], damage, old["hp"] == old["max_hp"])
    return dict(damage=damage, troops_lost=lost, repair_materials=costs, repair_seconds=seconds)


def describe(members):
    def total(key):
        values = [m.get(key) for m in members]
        return None if None in values else sum(values)

    damage = total("damage")
    lost = total("troops_lost")
    parts = []
    if damage is not None:
        parts.append(f"损失生存 {damage}")
    if lost is not None:
        parts.append(f"损失刀装 {lost} 件")
    if not parts:
        return "战损待核对"
    if lost is None:
        parts.append("刀装损失未知")
    if damage is None:
        parts.append("生存变化未知")
    elif damage:
        materials = [m.get("repair_materials") for m in members]
        if None not in materials:
            amounts = " / ".join(str(sum(col)) for col in zip(*materials))
            parts.append("按常规手入估算，木炭 / 玉钢 / 冷却材 / 砥石约 " + amounts)
        seconds = total("repair_seconds")
        if seconds is not None:
            minutes = ceil(seconds / 60)
            parts.append(f"新增手入约 {minutes // 60} 小时 {minutes % 60} 分" if minutes >= 60
                         else f"新增手入约 {minutes} 分")
    return "，".join(parts)
