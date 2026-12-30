"""国服战前试算。换入当前成员，保留历史敌军与双方阵形。只比较单击。"""
from collections import Counter
from fractions import Fraction

from .battlefield import Battlefield
from .combat import FORMATIONS, effective_guard, event_power
from .combat_review import damage_band
from .sword_db import find_game_sword
from .team_stats import BONUSES

FORM = dict(enumerate(("鱼鳞", "鹤翼", "方阵", "横队", "雁行", "逆行"), 1))
KINDS = {"短刀": 1, "胁差": 2, "打刀": 3, "太刀": 4, "大太刀": 5, "枪": 6, "薙刀": 7, "剑": 8}
# 战斗试算仍限已复核的装备，只取打击、统率、机动。
BONUS = {n: BONUSES[n][:3] for n in (*range(3, 31, 3), 130, *range(10001, 10009), 11011, 11045)}


def _number(v):
    return int(v) if str(v).isdecimal() and len(str(v)) <= 12 else 0


def member(row, stock, *, bonuses=BONUS, artifacts=None):
    sid = _number(row.get("sword_id"))
    found = find_game_sword(sid)
    level, mood = _number(row.get("level")), _number(row.get("fatigue"))
    if not found or not 1 <= level <= 99 or not 20 <= mood <= 100:
        return None
    _, info, form = found
    kind = {"脇差": "胁差", "槍": "枪", "剣": "剑"}.get(info["type"], info["type"])
    stats = [_number(row.get(k)) for k in ("atk", "def", "mobile")]
    if kind not in KINDS or not all(stats):
        return None
    # 宝物按实例的实际加成计算。未提供宝物资料的调用方仍跳过带宝物的刀。
    seen = set()
    for key in ("artifact_serial_id1", "artifact_serial_id2"):
        if row.get(key) in (None, "", 0, "0"):
            continue
        ref = str(row[key])
        item = artifacts.get(ref) if isinstance(artifacts, dict) else None
        if (not _number(ref) or ref in seen or not isinstance(item, dict)
                or str(item.get("serial_id", ref)) != ref
                or not _number(row.get("serial_id"))
                or str(item.get("equip_sword_serial_id")) != str(row["serial_id"])):
            return None
        seen.add(ref)
        for i, field in enumerate(("atk", "def", "mobile")):
            value = str(item.get(field))
            if not value.isdecimal() or len(value) > 12:
                return None
            stats[i] += int(value)
    for key in ("equip_serial_id1", "equip_serial_id2", "equip_serial_id3", "horse_serial_id"):
        if key not in row:
            return None
        if row[key] in (0, "0", "", None):
            continue
        bonus = bonuses.get(_number(stock.get(str(row[key]))))
        if not bonus:
            return None
        stats = [a + b for a, b in zip(stats, bonus)]
    return dict(sword_id=sid, type=kind, form=form, level=level, fatigue=mood,
                name=(info.get("name_zh") or info["name"]) + ("·极" if form == "kiwame" else ""),
                rarity=info.get("rarity"), stats=dict(zip(("打击", "统率", "机动"), stats)))


def panel(unit, rule, mine, theirs):
    """输出与战后核对相同口径的整数面板。8-2 的等级系数与普通图不同。"""
    if mine not in FORM or theirs not in FORM:
        return None
    f, g = FORM[mine], FORM[theirs]
    kind, lv = unit["type"], unit["level"]
    if rule == "ordinary":
        p = event_power(unit, Battlefield(time="昼", place="屋外"), version="old", server="cn",
                        formation=f, opposing=g, rarity=unit["rarity"])
        if not p:
            return None
        atk, guard, speed = int(p.strike * 3), int(p.guard * 6), p.speed
    elif rule == "8-2":
        stats = unit["stats"]
        morale = 120 if unit["fatigue"] >= 50 else 100
        move, attack, _ = FORMATIONS[f]
        special = 100
        if unit["form"] == "kiwame":
            special = {"短刀": 69, "胁差": 83, "打刀": 90, "太刀": 86,
                       "大太刀": 81, "枪": 83, "薙刀": 83}.get(kind)
            if special is None:
                return None
        factor = Fraction((100 + 2 * lv) * morale, 10000)
        atk = stats["打击"] * factor * attack * special // 10000
        speed = stats["机动"] * factor * move // 100
        guard = int(effective_guard(stats["统率"], lv, formation=f, opposing=g,
                                    morale_pct=morale, level_pct=2) * 6)
    else:
        return None
    return {"sword_id": unit["sword_id"], "type": KINDS[kind], "level": lv,
            "atk": atk, "def": guard, "mobile": speed}


def simulate(unit, rule, lineup):
    own = panel(unit, rule, lineup.get("player_formation"), lineup["formation_id"])
    if not own or not lineup["members"]:
        return None
    hits, checks = [], []
    for foe in lineup["members"]:
        enemy = dict(foe["observed_stats"], level=foe["level"], type=foe["type_id"])
        if not all(enemy.values()):
            return None
        bands = [damage_band(rule, a, d, ours, body) for a, d, ours in
                 ((own, enemy, True), (enemy, own, False)) for body in (False, True)]
        if not all(bands):
            return None
        equipment = foe.get("equipment")
        if equipment is None:
            checks.append(None)
        for item in equipment or ():
            capacity = item.get("capacity")
            checks.append(bands[0][0] >= capacity if capacity else None)
        hits.append((enemy["mobile"], *bands))
    speed = max(h[0] for h in hits)
    return dict(faster=own["mobile"] > speed, tied=own["mobile"] == speed,
                clears_slot=all(checks) if checks and None not in checks else None,
                bands=[(min(h[i][0] for h in hits), max(h[i][1] for h in hits)) for i in range(1, 5)])


def forecast(rows, stock, nodes, rule):
    """按实见场次加权。双方逐振配对，不假定目标选择、远战减员或实际出手次数。"""
    results = []
    for pos, row in enumerate(rows, 1):
        unit = member(row, stock)
        if not unit:
            continue
        counts, bounds = Counter(), []
        for node in nodes:
            for lineup in node["lineups"]:
                sample = simulate(unit, rule, lineup)
                if sample:
                    n = lineup["battles"]
                    counts.update(battles=n, faster=n * sample["faster"], tied=n * sample["tied"])
                    if sample["clears_slot"] is not None:
                        counts.update(armored=n, clears_slot=n * sample["clears_slot"])
                    bounds.append(sample["bands"])
        if bounds:
            ranges = [(min(lo for lo, _ in column), max(hi for _, hi in column))
                      for column in zip(*bounds)]
            results.append(dict(position=pos, name=unit["name"], **counts,
                                **dict(zip(("deal_troop", "deal_body", "take_troop", "take_body"), ranges))))
    return dict(members=results, slots=len(rows), battles=sum(n["battles"] for n in nodes),
                last_seen=max((p["last_seen"] for n in nodes for p in n["lineups"]), default=None))
