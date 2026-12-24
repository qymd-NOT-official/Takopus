"""国服花札超难的只读试排。往期练度参考 https://www.taptap.cn/moment/334110424666474153 。"""

from . import sword_db
from .client_equipment import troop_capacity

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


def _pool(roster, teams, target):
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
        pool.append(dict(candidate, retained=sid in current, empty_slots=empty))
    return pool, ""


def suggest_ultra(roster, teams, target, field):
    pool, problem = _pool(roster, teams, target)
    reference = field.levels["kiwame"]
    # 达标之后不再追求更高等级，优先少换人、少补装。
    pool.sort(key=lambda r: (r["level"] >= 99, max(0, reference - r["level"]),
                             not r["retained"],
                             r["empty_slots"] if r["empty_slots"] is not None else 4,
                             -r["fatigue"], r["name"]))
    picks = {}
    for row in pool:
        picks.setdefault(row["name"], row)
        if len(picks) == 6:
            break
    rows = list(picks.values())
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
        ranged = r["type"] in ("短刀", "胁差", "打刀", "剑")
        troops.append(dict(name=r["name"], type=r["type"],
                           troop=TROOPS[r["type"]],
                           why="空位优先补远战，开场先削减敌军兵力。" if ranged else "空位补防护，减少后半程掉队。"))
    return formation, troops, head
