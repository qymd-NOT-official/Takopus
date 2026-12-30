"""冬季联队战单圈记录。只在本圈内按同一振核对，账本不保存实例编号。"""
from . import jp_party, sortie_experience


def _gear(row, stock):
    slots = []
    for i in range(1, 4):
        key = f"equip_serial_id{i}"
        ref = row.get(key)
        if key not in row:
            slots.append(None)
        elif ref in (None, "", 0, "0"):
            slots.append(0)
        else:
            item = stock.get(str(ref)) if isinstance(stock, dict) else None
            number = item.get("equip_id") if isinstance(item, dict) else None
            slots.append(int(number) if str(number).isdecimal() and int(number) > 0 else None)
    return slots


def training(before, after, team):
    """缺归来资料时仍保留出发阵容。虚拟伤害不记手入和刀装损耗。"""
    pool = jp_party._sword_map(before)
    slots = before["party"][str(team)]["slot"]
    members = []
    for pos in "123456":
        slot = slots.get(pos)
        if not isinstance(slot, dict) or slot.get("serial_id") in (None, "", 0, "0"):
            continue
        row = pool.get(str(slot["serial_id"]), {})
        sid = row.get("sword_id")
        members.append(dict(slot=int(pos), sword_id=sid,
                            name=jp_party._sword_name(sid) or f"{pos}位",
                            level_from=row.get("level"), fatigue_from=row.get("fatigue"),
                            gear=_gear(row, before.get("equip"))))
    result = dict(members=members, status="missing_return")
    if not after or jp_party.party_status(after, team) != 1:
        return result
    start = sortie_experience.jp_roster(before, team)
    end = sortie_experience.jp_roster(after, team)
    gains = sortie_experience.delta(start, end)
    if (not gains or len(gains["members"]) != len(members)
            or any(start[k]["slot"] != end[k]["slot"] for k in start)):
        return dict(result, status="unmatched")
    for member, gain in zip(members, gains["members"]):
        member.update({k: gain[k] for k in ("level_from", "level_to", "fatigue_from",
                                            "fatigue_to", "fatigue_delta", "gain", "effective")})
    result.update(status="confirmed", effective=gains["effective"])
    # 两次出阵名单都可能不完整。新增实例仅作观察，不直接记成掉落或初入手。
    current = jp_party._sword_map(after)
    if pool and pool.keys() <= current.keys():
        result["newly_seen"] = [
            dict(sword_id=row["sword_id"], name=jp_party._sword_name(row["sword_id"]) or "未知刀剑")
            for key, row in current.items() if key not in pool]
    return result


def describe(report):
    if report.get("status") != "confirmed":
        return "未核对到本圈前后同一队伍，经验和气力变化待确认"
    parts = []
    for row in report["members"]:
        change = row["fatigue_delta"]
        mood = f" 气力{change:+d}" if change is not None else ""
        level = f" 升至{row['level_to']}级" if row["level_to"] > row["level_from"] else ""
        parts.append(f"{row['name']} +{row['gain']:,}{level}{mood}")
    return f"有效经验 +{report['effective']:,}｜" + "、".join(parts)
