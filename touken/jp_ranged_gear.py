"""日服整队远战配装推演。只用同次结成记录里的空闲特上，不下发操作。"""
from collections import Counter
from itertools import product

from .jp_combat_preview import TARGETS, WEAPONS, _estimate, latest_party
from .sword_db import find_game_sword

# 同伤时偏向兵力多的刀装。参照目标的生存来自同组实战。
ITEMS = (3, 27, 30)
ALLOWED = {"短刀": ITEMS, "脇差": (3, 27), "胁差": (3, 27), "打刀": (3,)}
HP_BY_DEFENSE = {13: 18, 22: 25, 30: 34, 42: 42}


def free_stock(payload):
    swords, stock = payload["sword"], payload.get("equip")
    swords = swords.get("sword", swords)
    if not isinstance(stock, dict) or not swords:
        return None
    used = set()
    for row in swords.values():
        if not isinstance(row, dict) or not all(f"equip_serial_id{i}" in row for i in range(1, 4)):
            return None
        used.update(str(row.get(f"equip_serial_id{i}")) for i in range(1, 5))
    counts = Counter()
    for key, item in stock.items():
        if not isinstance(item, dict) or str(item.get("serial_id")) != str(key):
            continue
        if (str(key) not in used and not item.get("sword_serial_id")
                and type(item.get("soldier")) is int and item["soldier"] > 0
                and type(item.get("equip_id")) is int and item["equip_id"] in ITEMS):
            counts[item["equip_id"]] += 1
    return [counts[i] for i in ITEMS]


def _name(item):
    if not item:
        return "空格"
    return WEAPONS[item] + "·" + ("中", "上", "特上")[(item - 1) % 3]


def _options(row, stock, level, defense, formation, opposing):
    """重算整振的打击。所有可用远战格共享面板，每件各算一发。"""
    sid = row.get("sword_id")
    found = find_game_sword(sid) if type(sid) is int else None
    if not found or found[2] != "normal" or row["incomplete"]:
        return []
    info = found[1]
    allowed, size = ALLOWED.get(info["type"]), info.get("slots")
    if not allowed or size not in (1, 2, 3) or any(row["slots"][size:]):
        return []
    slots = row["slots"][:size]
    if any(type(i) is not int or i < 0 or i > 30 for i in slots):
        return []
    candidates = [n for n, count in zip(ITEMS, stock) if count and n in allowed]
    choices = [[old] + [n for n in candidates if n != old]
               if not old or old in WEAPONS else [old] for old in slots]
    options = []
    for trial in product(*choices):
        changes = [(i, old, new) for i, (old, new) in enumerate(zip(slots, trial), 1) if old != new]
        cost = tuple(sum(new == n for _, _, new in changes) for n in ITEMS)
        if any(c > s for c, s in zip(cost, stock)):
            continue
        result = _estimate(dict(row, gear=[n for n in trial if n]), level, defense,
                           opposing, (formation,))
        shots = len(result["shots"])
        if shots and not result["estimates"]:
            if not changes:
                return []  # 无法估算现装时，不将它当成零伤害。
            continue
        band = result["estimates"][0]["normal"] if shots else (0, 0)
        total = tuple(shots * min(x, HP_BY_DEFENSE[defense]) for x in band)
        if not changes:
            baseline = total
        elif total <= baseline:
            continue
        detail = dict(position=row["position"], name=result["name"], before=baseline, after=total,
                      changes=[dict(slot=i, before=_name(a), after=_name(b)) for i, a, b in changes])
        options.append((cost, (*total, -len(changes)), detail))
    return options


def plan(store, team, target, formation, opposing):
    ts, teams = latest_party(store)
    rows, stock = teams.get(str(team)), teams.get("free_ranged")
    result = dict(observed_at=ts, team=team, target=TARGETS[target],
                  target_hp=HP_BY_DEFENSE[TARGETS[target][1]], formation=formation,
                  opposing=opposing, members=[])
    if not rows or stock is None:
        return dict(result, reason="缺少同次结成的队伍和库存")
    # 相同剩余库存只保留最优前缀。按总下限、总上限、少换装依次比较。
    states = {tuple(stock): ((0, 0, 0), [])}
    skipped = []
    for row in rows:
        options = _options(row, stock, *TARGETS[target], formation, opposing)
        if not options:
            skipped.append(row["position"])
            continue
        next_states = {}
        for left, (score, picks) in states.items():
            for cost, gain, detail in options:
                remaining = tuple(a - b for a, b in zip(left, cost))
                if min(remaining) < 0:
                    continue
                value = tuple(a + b for a, b in zip(score, gain))
                if remaining not in next_states or value > next_states[remaining][0]:
                    next_states[remaining] = value, picks + [detail]
        states = next_states
    # 总收益相同时优先保留更多特上铳、再保留弓。
    best = max(states, key=lambda left: (states[left][0], left[::-1]))
    result["members"] = states[best][1]
    result["skipped"] = skipped
    return result
