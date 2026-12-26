"""日服普通昼战单发对照。只用同一时点的编队和装备，不参与出阵。"""
import json

from .battlefield import Battlefield
from .combat import FORMATIONS, jp_ranged_band
from .sword_db import find_game_sword

# 日服实见的无甲普通敌军。编号对应刀种、基础生存、基础统率。
# 同统率的甲乙丙不能合并，也不能据此反推生存。
ENEMIES = {
    100000: ("短刀丙", 10, 8),
    100001: ("短刀丙", 16, 13), 100002: ("短刀乙", 18, 13),
    100101: ("胁差丙", 25, 22), 100102: ("胁差乙", 27, 22),
    100201: ("打刀丙", 34, 30), 100202: ("打刀乙", 36, 30),
    100301: ("太刀丙", 42, 42),
}
# 保留旧查询的前六项次序。等级来自战斗，基础面板来自同编号资料。
ENCOUNTERS = ((7, 100101), (7, 100002), (5, 100201), (5, 100301),
              (10, 100002), (10, 100102), (5, 100202), (7, 100102),
              (4, 100101), (4, 100001), (7, 100201),
              (1, 100000), (1, 100001), (1, 100101))
TARGETS = tuple((lv, ENEMIES[sid][2]) for lv, sid in ENCOUNTERS)


def target_info(index):
    level, sid = ENCOUNTERS[index]
    name, hp, defense = ENEMIES[sid]
    return dict(sword_id=sid, name=name, level=level, hp=hp, defense=defense)


DAY = Battlefield(time="昼", place="屋外", weather="晴")
WEAPONS = {i: name for first, name in ((1, "投石兵"), (25, "弓兵"), (28, "铳兵"))
           for i in range(first, first + 3)}
# 仅用于打击计算。其它两项面板不参与远战伤害。
ATTACK = (0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 1, 2, 3, 0, 0, 0,
          1, 2, 3, 1, 2, 3, 0, 0, 0, 0, 1, 3, 0, 1, 3)


def snapshot(payload):
    parties, swords, stock = (payload.get(k) for k in ("party", "sword", "equip"))
    if not isinstance(parties, dict) or not isinstance(swords, dict):
        return None
    swords = swords.get("sword", swords)
    if not isinstance(swords, dict):
        return None
    teams = {}
    for team, party in parties.items():
        slots = party.get("slot") if isinstance(party, dict) else None
        if not isinstance(slots, dict):
            continue
        rows = teams[str(team)] = []
        for pos in "123456":
            slot = slots.get(pos)
            if not isinstance(slot, dict) or not slot.get("serial_id"):
                continue
            raw = swords.get(str(slot["serial_id"]))
            if not isinstance(raw, dict):
                rows.append(dict(position=int(pos), incomplete=True))
                continue
            row = {k: raw.get(k) for k in ("sword_id", "level", "fatigue", "atk", "def", "mobile")}
            gear, gear_slots = [], [0, 0, 0]
            incomplete = "horse_serial_id" not in raw or any(raw.get(k) for k in (
                "horse_serial_id", "artifact_serial_id1", "artifact_serial_id2", "equip_serial_id4"))
            for i in range(1, 4):
                key = f"equip_serial_id{i}"
                if key not in raw:
                    incomplete = True
                if not raw.get(key):
                    continue
                item = stock.get(str(raw[key])) if isinstance(stock, dict) else None
                if not isinstance(item, dict) or type(item.get("soldier")) is not int:
                    incomplete = True
                elif item["soldier"] > 0:
                    gear.append(item.get("equip_id"))
                    gear_slots[i - 1] = item.get("equip_id")
                else:
                    incomplete = True
            rows.append(dict(row, position=int(pos), gear=gear, slots=gear_slots, incomplete=incomplete))
    return teams or None


def _estimate(row, level, defense, opposing, formations=FORMATIONS):
    sid = row.get("sword_id")
    found = find_game_sword(sid) if type(sid) is int else None
    info = found[1] if found else {}
    result = dict(position=row["position"], name=info.get("name_zh") or info.get("name") or "未知",
                  level=row.get("level"), shots=[], estimates=[])
    gear = row.get("gear", [])
    if (not found or row["incomplete"] or
            any(type(i) is not int or not 0 < i < len(ATTACK) for i in gear)):
        return dict(result, reason="面板不全或装备未校准")
    result["shots"] = [WEAPONS[i] for i in gear if i in WEAPONS]
    if not result["shots"]:
        return dict(result, reason="没有可用的远战刀装")
    kind = info["type"].replace("脇差", "胁差")
    if found[2] != "normal" or kind not in ("短刀", "胁差", "打刀"):
        return dict(result, reason="该刀种或形态尚未验证")
    unit = dict(type=kind, form="normal", level=row["level"], fatigue=row["fatigue"],
                stats={"机动": row["mobile"], "打击": row["atk"], "统率": row["def"]})
    for formation in formations:
        if not formation:
            continue
        band = jp_ranged_band(unit, DAY, result["shots"][0], formation=formation,
                              opposing=opposing, enemy_level=level, enemy_defense=defense,
                              gear={"打击": sum(ATTACK[i] for i in gear)})
        if band:
            result["estimates"].append(dict(formation=formation, normal=band,
                                            double_ceiling=2 * band[1]))
    if not result["estimates"]:
        result["reason"] = "面板或气力不适用，或基础伤害过低"
    return result


def latest_party(store):
    latest = store._conn().execute(
        "SELECT ts, payload FROM events WHERE event_type='jp.combat_party' "
        "ORDER BY ts DESC, id DESC LIMIT 1").fetchone()
    return (latest[0], json.loads(latest[1])) if latest else (None, {})


def preview(store, team, target, opposing):
    ts, teams = latest_party(store)
    rows = teams.get(str(team), [])
    return dict(observed_at=ts, targets=TARGETS,
                enemies=[target_info(i) for i in range(len(TARGETS))],
                formations=[f for f in FORMATIONS if f],
                members=[_estimate(row, *TARGETS[target], opposing) for row in rows])
