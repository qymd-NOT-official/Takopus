"""国服花札超难的只读试排。往期练度参考 https://www.taptap.cn/moment/334110424666474153 。"""

from . import sword_db
from .client_equipment import troop_capacity
from .combat import compare_event

ULTRA_DIFFICULTY = 7
TRAIN_FROM = 40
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
        if row["type"] not in TROOPS or row["level"] < TRAIN_FROM:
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
        power = compare_event(dict(candidate, stats=info.get("stats")), field,
                              base.get("rarity"), server="cn")
        pool.append(dict(candidate, retained=sid in current, empty_slots=empty, combat=power))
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


def suggest_ultra(roster, teams, target, field):
    pool, problem = _pool(roster, teams, target, field)
    reference = field.levels["kiwame"]

    def priority(r):
        return r["level"] >= 99, max(0, reference - r["level"]), not r["retained"]

    groups = {}
    for row in pool:
        groups.setdefault(priority(row), []).append(row)
    pool.sort(key=lambda r: (priority(r), _outclassed(r, groups[priority(r)]),
                             r["empty_slots"] if r["empty_slots"] is not None else 4,
                             -r["fatigue"], r["name"]))
    picks = {}
    for row in pool:
        picks.setdefault(row["name"], row)
        if len(picks) == 6:
            break
    rows = list(picks.values())
    _explain(rows, field)
    retained = sum(r["retained"] for r in rows)
    head = f"秘宝之里 · 超难 · 部队{'一二三四五'[target-1]}　"
    if len(rows) < 6:
        head += problem or f"只选到 {len(rows)} 振，还差 {6-len(rows)} 振，先不套队。"
    else:
        learners = sum(r["level"] < 99 for r in rows)
        head += "全队练级。" if learners == 6 else f"练级 {learners} 振，满级补位 {6-learners} 振。"
        head += f"保留 {retained} 振，调入 {6-retained} 振。"
        if all(r["empty_slots"] is not None for r in rows):
            empty = sum(r["empty_slots"] for r in rows)
            head += f"还需补 {empty} 件刀装。" if empty else "刀装已齐。"
        else:
            head += "刀装数量待核对。"
    formation = {
        "target_team": target, "candidates": rows, "wanted_types": list(dict.fromkeys(r["type"] for r in rows)) or list(TROOPS),
        "template_note": f"强度 {field.difficulty} 格，参考极 {reference} 级。极 {TRAIN_FROM} 级起可练，优先达标或接近参考等级的未满级刀。"
                         "只选满血、气力至少 20 的成员，同等条件优先留原队，不借其他队的刀。",
        "train_note": "按上次同步试排，不改出阵设置。套用预设只换人，空位要另补刀装。",
    }
    troops = []
    for r in rows:
        if (r["combat"] or {}).get("protect"):
            shield = r["type"] in ("胁差", "打刀", "太刀", "大太刀", "剑")
            troops.append(dict(name=r["name"], type=r["type"], troop="盾兵" if shield else "重步兵",
                               why="按当前气力估算，队内统率最低，建议先用一个空位补防护。"))
            continue
        ranged = r["type"] in ("短刀", "胁差", "打刀", "剑")
        troops.append(dict(name=r["name"], type=r["type"],
                           troop=TROOPS[r["type"]],
                           why="空位优先补远战，开场先削减敌军兵力。" if ranged else "空位补防护，减少后半程掉队。"))
    return formation, troops, head
