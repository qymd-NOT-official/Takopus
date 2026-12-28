"""国服花札超难的只读试排。往期练度参考 https://www.taptap.cn/moment/334110424666474153 。"""

from . import sword_db
from .battlefield import LEVELS
from .client_equipment import troop_capacity
from .combat import compare_event

ULTRA_DIFFICULTY = 7
ENTRY_COST = 10
GUARD_LEVEL = 70  # 花札试排偏好，不是通关门槛。
TROOPS = {
    "短刀": "投石兵 / 弓兵 / 铳兵", "胁差": "弓兵 / 投石兵", "打刀": "投石兵",
    "太刀": "重骑兵 / 重步兵", "大太刀": "重骑兵 / 重步兵",
    "枪": "重步兵", "薙刀": "重步兵", "剑": "弓兵 / 铳兵",
}


def _capacity(row, info):
    base = sword_db.all_swords().get(info.get("sword_catalog_id"), {})
    # 三花打刀极化后比初始刀帐多一格。这里只供简报估算。
    if row["type"] == "打刀" and base.get("rarity") == 3:
        return 3
    return troop_capacity({**base, "type": row["type"]}, row["form"])


def _pool(roster, teams, target, field):
    if str(target) not in teams or any(len(t.get("slots") or {}) != 6 for t in teams.values()):
        return [], "部队记录不完整，回编队页同步后再试。"
    if teams[str(target)].get("home") is not True:
        return [], "上次同步时没能确认这支部队在本丸，换一队试试。"
    current = set(teams[str(target)]["slots"].values())
    busy = {sid for key, team in teams.items() if key != str(target)
            for sid in team["slots"].values()}
    pool = []
    for row in roster:
        info = row.get("lineup") or {}
        sid = info.get("serial_id")
        if not sid or sid in busy or row["form"] != "kiwame":
            continue
        if row["type"] not in TROOPS or row["level"] < LEVELS[ULTRA_DIFFICULTY - 1]["kiwame"]:
            continue
        if not info.get("survival") or info["survival"] != info.get("survival_max"):
            continue
        if row["fatigue"] is None or row["fatigue"] < 20:
            continue
        equipment = info.get("equipment_serials") or {}
        keys = [f"equip_serial_id{i+1}" for i in range(_capacity(row, info))]
        empty = sum(not equipment[k] for k in keys) if keys and all(k in equipment for k in keys) else None
        candidate = row.copy()
        candidate.pop("lineup")
        base = sword_db.all_swords().get(info.get("sword_catalog_id"), {})
        power = compare_event(dict(candidate, stats=info.get("stats"), fatigue=row["fatigue"] - ENTRY_COST), field,
                              base.get("rarity"), server="cn")
        pool.append(dict(candidate, _sid=str(sid), retained=sid in current, empty_slots=empty, combat=power))
    return pool, ""


def _outclassed(row, peers):
    """同等培养优先级下只比较确定优势。群攻、穿透和特殊技能单独看。"""
    power = row["combat"]
    if not power or power["old_strike"] is None:
        return False
    metrics = ("speed", "guard", "old_strike", "new_strike", "damage_pct")
    single = {"短刀", "胁差", "打刀", "太刀"}
    for peer in peers:
        other = peer["combat"]
        if peer["type"] != row["type"] and not {peer["type"], row["type"]} <= single:
            continue
        if (not other or other["old_strike"] is None
                or peer["level"] < row["level"]):
            continue
        if (all(other[k] >= power[k] for k in metrics)
                and any(other[k] > power[k] for k in metrics)):
            return True
    return False


def _explain(rows, field):
    known = [r for r in rows if r["combat"]]
    if not known:
        return
    for row in known:
        p, kind = row["combat"], row["type"]
        tags = []
        if len(known) == len(rows) and len(rows) > 1:
            for key, label in (("speed", "机动最高"), ("guard", "统率最高")):
                if all(p[key] > other["combat"][key] for other in known if other is not row):
                    tags.append(label)
            if all(p["guard"] < other["combat"]["guard"] for other in known if other is not row):
                tags.append("统率最低")
                if row["empty_slots"]:
                    p["protect"] = True
        trait = {"短刀": "有机会避开远战", "胁差": "有机会挡刀", "打刀": "可护邻位",
                 "枪": "可直攻本体", "剑": "技能视具体刀剑而定"}.get(kind)
        if kind == "太刀" and field.horse_factor:
            trait = "骑马有机会先制"
        if kind in ("大太刀", "薙刀") and field.place == "屋外":
            trait = "可横扫多名敌人"
        p["note"] = " · ".join(tags + ([trait] if trait else []))


def _guard(pool):
    ready = [r for r in pool if r["type"] == "短刀" and r["level"] >= GUARD_LEVEL
             and r["fatigue"] >= 50 + ENTRY_COST]
    return min(ready, key=lambda r: (r["level"] >= 99, not r["retained"],
                                     r["empty_slots"] if r["empty_slots"] is not None else 4,
                                     -(r["combat"] or {}).get("speed", 0), -r["level"]), default=None)


def _trial(pool, review, reference):
    if not review:
        return None, ""
    current = [r for r in pool if r["retained"]]
    members = review["members"]
    if len(current) != 6 or {r["_sid"] for r in current} != set(members):
        return None, ""
    missed = sum(m["missed"] for m in members.values())
    note = f"上次同阵容打了 {review['battles']} 战，"
    if not review["clear"] or missed:
        note += "通关" if review["clear"] else "未通关"
        note += f"，少吃经验 {missed} 人次。" if missed else "。"
        if review.get("restore"):
            removed, added = review["restore"]
            old = next(r for r in current if r["_sid"] == removed)
            new = next((r for r in pool if r["_sid"] == added), None)
            if new and _guard([new]) and all(r["name"] != new["name"] for r in current if r is not old):
                new["_replaces"] = removed
                return [new if r is old else r for r in current], (
                    note + f"把{old['name']}换回{new['name']}，这六振用现有装备打通过，全员每战都拿到了经验。")
        return None, note
    gained = sum(m["exp"] for m in members.values() if m["level"] < 99)
    note += f"全员每战都拿到经验并通关，未满级成员合计获得 {gained:,} 经验。"
    if any(r["level"] < reference for r in current):
        return current, note + "先保留原班。"
    return None, note


def suggest_ultra(roster, teams, target, field, *, review=None):
    pool, problem = _pool(roster, teams, target, field)
    reference = field.levels["kiwame"]

    def priority(r):
        return (r["level"] < reference, r["level"] >= 99, max(0, reference - r["level"]),
                not r["retained"], r["level"] == 99 and r["type"] != "短刀")

    groups = {}
    for row in pool:
        groups.setdefault(priority(row), []).append(row)
    pool.sort(key=lambda r: (priority(r), _outclassed(r, groups[priority(r)]),
                             r["empty_slots"] if r["empty_slots"] is not None else 4,
                             -r["fatigue"], r["name"]))
    rows, note = _trial(pool, review, reference)
    if not rows:
        guard = _guard(pool)
        picks = {guard["name"]: guard} if guard else {}
        for row in pool:
            if row["level"] < reference:
                break
            picks.setdefault(row["name"], row)
            if len(picks) == 6:
                break
        rows = list(picks.values())
    guard = _guard(rows)
    # 同伤时靠前者优先拿誉。满级护卫压后，同组保留原站位顺序。
    slots = teams.get(str(target), {}).get("slots") or {}
    positions = {str(sid): i for i in range(1, 7) if (sid := slots.get(str(i)))}
    learners = sum(r["level"] < 99 for r in rows)
    rows.sort(key=lambda row: (row["level"] >= 99, bool(learners) and row is guard and row["level"] >= 99,
                               positions.get(row.get("_replaces", row["_sid"]), 7)))
    for row in rows:
        row.pop("_sid")
        row.pop("_replaces", None)
    _explain(rows, field)
    retained = sum(r["retained"] for r in rows)
    head = f"秘宝之里 · 超难 · 部队{'一二三四五'[target-1]}　"
    if len(rows) < 6:
        head += problem or f"达到参考等级的只有 {len(rows)} 振，还差 {6-len(rows)} 振，先试难度·难。"
    else:
        head += "全队练级。" if learners == 6 else f"练级 {learners} 振，满级补位 {6-learners} 振。"
        if guard:
            note += f"{guard['name']}（极短 {guard['level']} 级）做护卫"
            note += "，也能练级。" if guard["level"] < 99 else "。"
        else:
            note += f"队内没有进场仍带花的极 {GUARD_LEVEL} 级以上短刀，按现有练度试排。"
        head += f"保留 {retained} 振，调入 {6-retained} 振。"
        if all(r["empty_slots"] is not None for r in rows):
            empty = sum(r["empty_slots"] for r in rows)
            head += f"还需补 {empty} 件刀装。" if empty else "刀装已齐。"
        else:
            head += "刀装数量待核对。"
    formation = {
        "target_team": target, "candidates": rows, "wanted_types": list(dict.fromkeys(r["type"] for r in rows)) or list(TROOPS),
        "template_note": f"强度 {field.difficulty} 格，通关参考极 {reference} 级。优先留一振极 {GUARD_LEVEL} 级以上、进场仍带花的短刀做护卫，能兼练优先，只选满血成员，不借其他队的刀。",
        "train_note": note + "套用预设只换人，空位要另补刀装。",
    }
    troops = []
    for r in rows:
        if (r["combat"] or {}).get("protect"):
            shield = r["type"] in ("胁差", "打刀", "太刀", "大太刀", "剑")
            troops.append(dict(name=r["name"], type=r["type"], troop="盾兵" if shield else "重步兵",
                               why="按进场气力估算，队内统率最低，建议先用一个空位补防护。"))
            continue
        ranged = r["type"] in ("短刀", "胁差", "打刀", "剑")
        troops.append(dict(name=r["name"], type=r["type"],
                           troop=TROOPS[r["type"]],
                           why="空位优先补远战，开场先削减敌军兵力。" if ranged else "空位补防护，减少后半程掉队。"))
    return formation, troops, head
