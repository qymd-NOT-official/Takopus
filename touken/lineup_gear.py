"""国服编队整备。按实例扣除全本丸已占用库存，保留原有装备。"""
from collections import Counter
from dataclasses import dataclass

from . import sword_db
from .client_equipment import EQUIPMENT_NAMES, troop_capacity

# 同一轮先分配首选，再分配替代品。未校准品级和活动刀装不自动动用。
_RANGED = {"短刀": ("铳兵", "投石兵", "弓兵"), "胁差": ("弓兵", "投石兵"),
           "打刀": ("投石兵",), "剑": ("弓兵", "铳兵")}
_SHIELD = {"胁差", "打刀", "太刀", "大太刀", "剑"}
_RIDERS = {"打刀", "太刀", "大太刀"}
_FAST = ("08望月", "04小云雀", "06花柑子", "07青海波", "03松风", "05高楯黑")
_EMPTY = (None, "", 0, "0")


@dataclass(frozen=True)
class Fitting:
    slot: int
    position: int  # 马匹为 0
    name: str
    reason: str


def _preferences(kind, name, learner, field):
    ranged = [t for t in _RANGED.get(kind, ()) if field.ranged(t) is True]
    mobility = (["轻骑兵"] if kind in _RIDERS else []) + ["轻步兵"]
    defense = (["盾兵"] if kind in _SHIELD else []) + ["重步兵"]
    if name in ("丙子椒林剑", "七星剑") and ranged:
        return ranged + mobility + defense, "远战争誉保花"
    if learner:
        return defense + ranged + mobility, "优先保护练级刀"
    if ranged:
        return ranged + mobility + defense, "护卫先打远战"
    return mobility + defense, "护卫补机动"


def _assets(swords, equipment):
    used = {str(row[key]) for row in swords.values()
            for key in ("equip_serial_id1", "equip_serial_id2", "equip_serial_id3", "horse_serial_id")
            if row.get(key) not in _EMPTY}
    names, stock = {}, Counter()
    for item in equipment:
        sid = str(item.get("serial_id") or "")
        number = str(item.get("equip_id"))
        if not sid.isdecimal() or sid == "0" or sid in names or not number.isdecimal():
            continue
        _, name = EQUIPMENT_NAMES.get(int(number), (None, None))
        if not name:
            continue
        names[sid] = name
        if sid in used or item.get("sword_serial_id") not in _EMPTY:
            continue
        # 局外以库存中仍存在的空闲实例为准，soldier 可能残留上次战斗的兵力。
        stock[name] += 1
    return names, stock


def _reserve_bows(jobs, rows, actions, pending, stock, field):
    """只重排本次准备填的空格。护卫能改用其他有效远战时，才把弓让给丙子。"""
    bow = "弓兵·特上"
    if not field.ranged(bow):
        return
    choices = {(slot, pos): options for slot, pos, options, _ in jobs}
    assigned = {(a.slot, a.position): i for i, a in enumerate(actions)}
    # 先处理仍然空着的格子，再考虑把已有候选替换成弓。
    for job in sorted(jobs, key=lambda j: (j[0], j[1]) in assigned):
        slot, pos, options, _ = job
        if rows[slot][0] != "丙子椒林剑" or bow not in options:
            continue
        i = assigned.get((slot, pos))
        previous = actions[i].name if i is not None else None
        if previous == bow:
            continue
        for j, donor in enumerate(actions):
            if donor.name != bow or rows[donor.slot][0] in ("丙子椒林剑", "七星剑"):
                continue
            alternate = next((item for item in choices[donor.slot, donor.position]
                              if item != bow and field.ranged(item)
                              and (stock[item] or item == previous)), None)
            if alternate:
                keeper = Fitting(slot, pos, bow, "优先给丙子配弓争誉保花")
                if i is None:
                    actions.append(keeper)
                    pending.remove(job)
                else:
                    stock[previous] += 1
                    actions[i] = keeper
                stock[alternate] -= 1
                actions[j] = Fitting(donor.slot, donor.position, alternate, "让弓给丙子，保留远战")
                break


def plan_gear(swords, equipment, order, targets, field, *, horses=False):
    """返回具体空格、缺口、每振说明。order 是换人后的序列号列表。"""
    names, stock = _assets(swords, equipment)
    jobs, riders, rows, missing, actions = [], [], {}, [], []
    for slot, sid in enumerate(order, 1):
        row = swords[sid]
        number = str(row.get("sword_id"))
        found = sword_db.find_game_sword(int(number)) if number.isdecimal() else None
        if not found:
            missing.append(f"{slot}位刀种待确认")
            continue
        _, info, form = found
        kind = {"槍": "枪", "剣": "剑", "脇差": "胁差"}.get(info["type"], info["type"])
        label = info.get("name_zh") or info["name"]
        capacity = troop_capacity(info, form)
        preferred, why = _preferences(kind, label, sid in targets, field)
        choices = [t + "·特上" for t in preferred]
        kept = Counter()
        rows[slot] = (label, kept)
        if not capacity:
            missing.append(f"{label}刀装格数待确认")
        for pos in range(1, capacity + 1):
            key = f"equip_serial_id{pos}"
            if key not in row:
                missing.append(f"{label}第{pos}格待确认")
            elif row[key] in _EMPTY:
                jobs.append((slot, pos, choices, why))
            else:
                kept[names.get(str(row[key]), "原刀装")] += 1
        if row.get("horse_serial_id") not in _EMPTY:
            kept[names.get(str(row["horse_serial_id"]), "原马匹")] += 1
        elif horses and field.horse_factor and sid not in targets and "horse_serial_id" in row:
            riders.append((kind != "薙刀", slot))

    # 从选择最少的空格开始。短刀可用其他远战，不能先抢走打刀唯一的投石。
    pending = sorted(jobs, key=lambda j: (len(j[2]), j[0], j[1]))
    for rank in range(max((len(j[2]) for j in jobs), default=0)):
        for job in pending.copy():
            slot, pos, choices, why = job
            if rank >= len(choices) or not stock[choices[rank]]:
                continue
            name = choices[rank]
            stock[name] -= 1
            actions.append(Fitting(slot, pos, name, why if not rank else f"{choices[0]}不足，改用库存"))
            pending.remove(job)
    _reserve_bows(jobs, rows, actions, pending, stock, field)
    for slot, pos, _, _ in pending:
        missing.append(f"{rows[slot][0]}第{pos}格缺适配刀装")
    for _, slot in sorted(riders):
        horse = next((h for h in _FAST if stock[h]), None)
        if horse:
            stock[horse] -= 1
            actions.append(Fitting(slot, 0, horse, "护卫补机动"))

    def describe(counts):
        return "、".join(f"{name}×{n}" if n > 1 else name for name, n in counts.items())

    notes = []
    for slot, (label, kept) in rows.items():
        added = Counter(a.name for a in actions if a.slot == slot)
        parts = ["保留" + describe(kept)] if kept else []
        if added:
            parts.append("配" + describe(added))
            parts.extend(dict.fromkeys(a.reason for a in actions if a.slot == slot))
        if parts:
            notes.append(f"{slot}位{label} · " + "，".join(parts))
    return actions, missing, notes
