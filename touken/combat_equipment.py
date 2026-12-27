"""独立比较换一格刀装的收益，不分配库存，不改队伍。"""
from .battlefield import Battlefield
from .client_equipment import EQUIPMENT_NAMES, troop_capacity
from .combat_forecast import BONUS, forecast, member, panel
from .ranged_review import candidate_band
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


def _opening(unit, shots, nodes):
    """5-4 普通昼战假设。每发独立对照满装目标，单格伤害封顶，不模拟集火。"""
    total = covered = lower = upper = 0
    for node in nodes:
        for lineup in node["lineups"]:
            own = panel(unit, "ordinary", lineup.get("player_formation"), lineup["formation_id"])
            if not own:
                continue
            for foe in lineup["members"]:
                if not foe.get("equipment") or not foe.get("level"):
                    continue
                slots = [slot.get("capacity") for slot in foe["equipment"]]
                if not all(slots):
                    continue
                enemy = dict(foe["observed_stats"], level=foe["level"])
                n = lineup["battles"]
                total += n
                if shots:
                    band = candidate_band("ordinary", own, enemy, True)
                    if not band:
                        return None
                    lo, hi = band
                    covered += n * (lo >= max(slots))
                    lower += n * sum(min(lo, cap) for cap in slots)
                    upper += n * sum(min(hi, cap) for cap in slots)
    if total:
        return dict(shots=shots, targets=total, cleared=covered, total_low=lower,
                    low=round(lower / total, 1), high=round(upper / total, 1))


def compare_slots(data, rows, swords, stock, nodes, rule, *, opening=False):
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
        if opening and rule == "ordinary" and unit["type"] in ("短刀", "胁差", "打刀"):
            baseline["fatigue"] = unit["fatigue"]
            shots = sum(equipment.get(str(row.get(f"equip_serial_id{i}"))) in (3, 27, 30, 130)
                        for i in range(1, 4))
            baseline["opening"] = _opening(unit, shots, nodes)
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
                if baseline.get("opening"):
                    trial_unit = member({**row, key: "trial"}, {**equipment, "trial": number})
                    changes[-1]["opening"] = _opening(trial_unit, shots + changes[-1]["ranged_delta"], nodes)


def comparison_note(result):
    """先比较白刃破装与先手，再按同一组满装目标比较远战。"""
    options = []
    for m in result["members"]:
        for alt in m.get("alternatives", ()):
            speed = alt["faster"] - m["faster"]
            breach = (alt["clears_slot"] or 0) - m.get("clears_slot", 0)
            ranged = alt["ranged_delta"]
            old, new = m.get("opening"), alt.get("opening")
            gain = need = capacity = 0
            if old and new and old["targets"] == new["targets"]:
                gain = new["total_low"] * new["shots"] - old["total_low"] * old["shots"]
                if gain > 0:
                    # 同等收益时，先照顾 A 胜后气力较低者。队长已有胜利回复。
                    need = max(0, 100 - m["fatigue"] - (3 if m["position"] == 1 else 0))
                    capacity = alt["capacity_delta"]
            if speed >= 0 and breach >= 0 and max(speed, breach, ranged, gain) > 0:
                options.append(((breach, speed, ranged, gain, need, capacity, alt["stats_delta"][0],
                                 -m.get("clears_slot", 0), alt["capacity_delta"]), m, alt))
    if not options:
        return None
    score, m, alt = max(options, key=lambda item: item[0])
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
    old, new = m.get("opening"), alt.get("opening")
    if old and new and new["shots"] and old["targets"] == new["targets"]:
        facts.append(f"远战 {old['shots']}→{new['shots']} 件")
        if any(other[:4] == score[:4] and other[4] < score[4] for other, _, _ in options):
            facts.append(f"同收益下优先让气力 {m['fatigue']} 的{m['name']}争誉")
        facts.append(f"按日服平击假设，命中满装敌刀时单发可打空全部刀装 "
                     f"{new['cleared']}/{new['targets']} 振次（按下限，未计集火）")
    elif alt["ranged_delta"]:
        facts.append(f"远战刀装 {alt['ranged_delta']:+d} 件，未计远战伤害")
    return (f"仅试算 · {m['name']} 第{alt['slot']}格 {alt['before']}→{alt['after']}，"
            + "，".join(facts) + "。")
