"""国服花札超难的只读试排。往期练度参考 https://www.taptap.cn/moment/334110424666474153 。"""

from .client_equipment import troop_capacity

MIN_LEVEL = {"短刀": 50, "太刀": 60, "大太刀": 60}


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
        if row["type"] not in MIN_LEVEL or row["level"] < MIN_LEVEL[row["type"]]:
            continue
        if not info.get("survival") or info["survival"] != info.get("survival_max"):
            continue
        if row["fatigue"] is None or row["fatigue"] < 20:
            continue
        equipment = info.get("equipment_serials") or {}
        keys = [f"equip_serial_id{i+1}" for i in range(troop_capacity(row, row["form"]))]
        empty = sum(not equipment[k] for k in keys) if all(k in equipment for k in keys) else None
        candidate = row.copy()
        candidate.pop("lineup")
        pool.append(dict(candidate, retained=sid in current, empty_slots=empty))
    return pool, ""


def suggest_ultra(roster, teams, target):
    pool, problem = _pool(roster, teams, target)
    pool.sort(key=lambda r: (not r["retained"], r["type"] != "短刀", -r["level"],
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
        head += f"保留 {retained} 振，调入 {6-retained} 振。"
        if all(r["empty_slots"] is not None for r in rows):
            empty = sum(r["empty_slots"] for r in rows)
            head += f"还需补 {empty} 件刀装。" if empty else "刀装已齐。"
        else:
            head += "刀装数量待核对。"
    formation = {
        "target_team": target, "candidates": rows, "wanted_types": list(MIN_LEVEL),
        "template_note": "按上次同步，先留原队满血、气力至少 20 的极短（50 级起）、极太和极大太（60 级起）。"
                         "再从未编队的刀里优先挑极短打先手。练度参考往期攻略。",
        "train_note": "试排不改出阵设置。套用预设只换人，空位要另补刀装。",
    }
    troops = []
    for r in rows:
        short = r["type"] == "短刀"
        troops.append(dict(name=r["name"], type=r["type"],
                           troop="投石兵 / 弓兵 / 铳兵" if short else "重骑兵 / 重步兵",
                           why="空位优先补远战，开场先削减敌军兵力。" if short else "空位补防护，减少后半程掉队。"))
    return formation, troops, head
