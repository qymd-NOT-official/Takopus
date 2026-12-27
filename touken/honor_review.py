"""按实战结算记录誉。只有逐击归属清楚、与实际结果吻合时才解释差距。"""
from .ranged_review import _GEAR


def signature(party):
    """保留同名实例与站位，兵力或气力变化不会变成另一套配装。"""
    keys = ("serial_id", "sword_id", "equip_serial_id1", "equip_serial_id2",
            "equip_serial_id3", "horse_serial_id", "artifact_serial_id1", "artifact_serial_id2")
    result = {}
    for slot, row in party.items():
        if not row:
            continue
        if str(slot) not in {"1", "2", "3", "4", "5", "6"} or not isinstance(row, dict):
            return None
        if any(k not in row for k in keys[:6]) or row.get("equip_serial_id4"):
            return None
        values = [str(row.get(k) or 0) for k in keys]
        if not all(v.isdecimal() for v in values) or "0" in values[:2]:
            return None
        result[str(slot)] = values
    if len(result) < 2 or len({v[0] for v in result.values()}) != len(result):
        return None
    return result


def _damage(hits):
    total = 0
    for hit in hits:
        for key, value in hit.items():
            if key == "sword" or key.startswith("soldier"):
                if type(value) is not int or value < 0:
                    raise ValueError
                total += value
    return total


def _totals(body, party, slots):
    if body.get("one_on_one"):
        return None
    totals = dict.fromkeys(slots.values(), 0)
    opening = body["first_atk"]
    for weapon in (*_GEAR, "bean"):
        groups = (opening.get(weapon) or {}).get("enemy")
        if not groups:
            continue
        amount = sum(_damage(g["def"]) for g in groups.values())
        if not amount:
            continue
        # 按受击目标分组，同兵种多人出手时不能把整组都记给首发者。
        shooters = [str(k) for k, row in party.items() if row and any(
            row.get(f"equip_id{i}") in _GEAR.get(weapon, ())
            and (row.get(f"init_soldier{i}") or 0) > 0 for i in range(1, 4))]
        if len(shooters) != 1:
            return None
        totals[shooters[0]] += amount
    for attacks in [body.get("preemptive_attack") or [], *(t["attacks"] for t in body["battle"])]:
        for attack in attacks:
            attacker = slots.get(str(attack["atk"]))
            if not attacker:
                continue
            if attack.get("double") not in (None, 0, "0"):
                return None
            totals[attacker] += sum(_damage(d["damage"]) for d in attack["def"])
    return totals


def review_honor(body):
    try:
        party = body["player"]["party"]
        team = signature(party)
        if not team:
            return None
        slots = {v[0]: k for k, v in team.items()}
        winner = slots[str(body["result"]["mvp"])]
    except (TypeError, KeyError, AttributeError):
        return None
    result = dict(team=team, winner=winner)
    try:
        totals = _totals(body, party, slots)
        if totals and totals[winner] and min(totals, key=lambda k: (-totals[k], int(k))) == winner:
            result["damage"] = totals
    except (TypeError, KeyError, AttributeError, ValueError):
        pass
    return result


def margins(records, slot):
    """固定原伤害及队长，比较现站位与二号位需要再打多少点才能拿誉。"""
    for record in records:
        damage = record.get("damage")
        if not damage or record["winner"] == slot:
            continue
        gap = damage[record["winner"]] - damage[slot]
        yield (gap + int(record["winner"] < slot),
               gap + int(damage.get("1") == damage[record["winner"]]))
