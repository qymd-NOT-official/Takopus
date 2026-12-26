"""独立比较换一格刀装的收益，不分配库存，不改队伍。"""
from .battlefield import Battlefield
from .client_equipment import EQUIPMENT_NAMES, troop_capacity
from .combat_forecast import BONUS, forecast, member
from .lineup_gear import _assets
from .sword_db import find_game_sword


# 普通特上，兵力上限和适用刀种。空元组表示通用。
# https://wikiwiki.jp/toulove/装備一覧
TROOPS = {
    3: (10, ("短刀", "胁差", "打刀")),
    6: (8, ("枪", "薙刀")),
    9: (10, ()),
    12: (12, ()),
    15: (15, ("胁差", "打刀", "太刀", "大太刀", "剑")),
    18: (12, ("打刀", "太刀", "大太刀")),
    21: (13, ("太刀", "大太刀")),
    24: (13, ("大太刀", "剑")),
    27: (8, ("短刀", "胁差", "剑")),
    30: (6, ("短刀", "剑")),
}


def compare_slots(data, rows, swords, stock, nodes, rule):
    """每个备选都从原装备出发，同款的重复格只算一次。"""
    _, free = _assets(swords, stock)
    equipment = {str(item["serial_id"]): int(item["equip_id"]) for item in stock
                 if str(item.get("equip_id")).isdecimal()}
    field = Battlefield(time="昼", place="屋外", weather="晴")
    for baseline in data["members"]:
        row = rows[baseline["position"] - 1]
        unit = member(row, equipment)
        if not unit:
            continue
        _, info, form = find_game_sword(unit["sword_id"])
        seen = set()
        changes = baseline["alternatives"] = []
        for pos in range(1, troop_capacity(info, form) + 1):
            key = f"equip_serial_id{pos}"
            current = equipment.get(str(row.get(key)))
            if current in seen or current and current not in TROOPS:
                continue
            seen.add(current)
            old = EQUIPMENT_NAMES[current][1] if current else "空格"
            for number, (capacity, allowed) in TROOPS.items():
                name = EQUIPMENT_NAMES[number][1]
                if number == current or not free[name] or (allowed and unit["type"] not in allowed):
                    continue
                trial = forecast([{**row, key: "trial"}], {**equipment, "trial": number}, nodes, rule)
                if not trial["members"]:
                    continue
                after = trial["members"][0]
                old_stats = BONUS[current] if current else (0, 0, 0)
                changes.append(dict(slot=pos, before=old, after=name,
                                    stats_delta=tuple(a - b for a, b in zip(BONUS[number], old_stats)),
                                    capacity_delta=capacity - (TROOPS[current][0] if current else 0),
                                    ranged_delta=int(field.ranged(name)) - int(field.ranged(old)),
                                    faster=after["faster"], clears_slot=after.get("clears_slot"),
                                    take_troop=after["take_troop"], deal_troop=after["deal_troop"],
                                    take_body=after["take_body"], deal_body=after["deal_body"]))


def comparison_note(result):
    """只选一个可理解的取舍。尚未估算远战伤害，不把白刃数值当作总收益。"""
    options = []
    for m in result["members"]:
        for alt in m.get("alternatives", ()):
            speed = alt["faster"] - m["faster"]
            breach = (alt["clears_slot"] or 0) - m.get("clears_slot", 0)
            ranged = alt["ranged_delta"]
            if speed >= 0 and breach >= 0 and max(speed, breach, ranged) > 0:
                options.append(((breach, speed, ranged, alt["stats_delta"][0],
                                 -m.get("clears_slot", 0), alt["capacity_delta"]), m, alt))
    if not options:
        return None
    _, m, alt = max(options, key=lambda item: item[0])
    facts = []
    if alt["faster"] != m["faster"]:
        facts.append(f"机动领先 {m['faster']}→{alt['faster']} 场")
    if alt["clears_slot"] != m.get("clears_slot"):
        facts.append(f"一击能打空任一格刀装 {m['clears_slot']}→{alt['clears_slot']} 场")
    if not facts:
        facts.append("白刃领先和破装场次不变")
    for label, change in zip(("打击", "统率", "机动"), alt["stats_delta"]):
        if change:
            facts.append(f"{label} {change:+d}")
    if alt["capacity_delta"]:
        facts.append(f"这格兵力 {alt['capacity_delta']:+d}")
    if alt["ranged_delta"]:
        facts.append(f"远战刀装 {alt['ranged_delta']:+d} 件，未计远战伤害")
    return (f"仅试算 · {m['name']} 第{alt['slot']}格 {alt['before']}→{alt['after']}，"
            + "，".join(facts) + "。")
