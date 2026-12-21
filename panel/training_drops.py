"""点名带练的王点参考。仅对攻略有明确掉落、且路线允许进王的地图排序。"""
from collections import defaultdict
from contextlib import closing
import sqlite3

from touken import sword_db
from touken.runtime_paths import LOG_DIR
from .activity_automation import _number


def album(path=None):
    """图鉴缺格时只信已扫到的名字。"""
    path = path or LOG_DIR / "telemetry.db"
    try:
        with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=.05)) as db:
            head = db.execute("SELECT id, completeness, owned, sword_count FROM sword_snapshots "
                              "WHERE source='album' ORDER BY captured_at DESC, id DESC LIMIT 1").fetchone()
            if head:
                rows = db.execute("SELECT name_zh FROM sword_snapshot_rows WHERE snapshot_id=?",
                                  (head[0],)).fetchall()
                names = {r[0] for r in rows if r[0]}
                complete = bool(rows and all(r[0] for r in rows) and head[1] == "complete"
                                and head[2] == head[3] == len(rows))
                return names, complete
    except sqlite3.Error:
        pass
    return set(), False


def _name(row):
    found = sword_db.find_game_sword(_number(row.get("sword_id")))
    if found:
        return found[1].get("name_zh") or found[1]["name"]
    return None


def collection(state):
    seen, complete = album()
    seen = set(seen)
    held = defaultdict(list)
    for row in state["swords"].values():
        name = _name(row)
        if name:
            held[name].append(_number(row.get("ranbu_level")))
    for gone in (state.get("departures") or {}).values():
        if gone.get("sword"):
            seen.add(_name(gone["sword"]))
    # 用本丸已经达到的等级证明仍有提升空间，不猜国服上限。
    reached = max((n for levels in held.values() for n in levels if 1 <= n <= 10), default=0)
    return seen, complete, held, reached


def priorities(names, inventory):
    seen, complete, held, reached = inventory
    missing, copies, unknown = [], [], []
    for name in names:
        if name in held:
            if any(0 < n < reached for n in held[name]):
                copies.append(name)
        elif name not in seen:
            (missing if complete else unknown).append(name)
    return missing, copies, unknown


def compare(state, maps, retreat):
    if retreat:
        return {m["chapter"]: (0, "王点前撤退，不把王点掉落算进选图理由。") for m in maps}
    inventory = collection(state)
    result = {}
    for entry in maps:
        names = []
        for number in entry.get("boss_sword_ids", []):
            found = sword_db.find_by_id(number)
            name = found and (found[1].get("name_zh") or found[1]["name"])
            if name:
                names.append(name)
        missing, copies, unknown = priorities(names, inventory)
        if not entry.get("boss_sword_ids"):
            rank, note = 0, "国服王点掉落待核对，本图按练度评估。"
        elif missing:
            rank, note = 2, "上次完整刀帐未见" + "、".join(missing) + "，可顺带补图鉴。"
        elif copies:
            rank, note = 1, "可顺带捞" + "、".join(copies) + "补乱舞。"
        else:
            rank, note = 0, "暂无明确补缺目标，按练度和整备情况选图。"
        if unknown:
            note += "刀帐不全，" + "、".join(unknown) + "是否已收集待确认。"
        if rank:
            note += "王点掉落参考往期攻略，以国服当期为准。"
        result[entry["chapter"]] = rank, note
    return result
