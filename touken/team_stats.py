"""国服编队页的部队综合能力，按现装合计，不套战场和阵形修正。"""

FIELDS = ("hp_max", "atk", "def", "mobile", "back", "scout", "hide", "loyalties")
SLOTS = ("equip_serial_id1", "equip_serial_id2", "equip_serial_id3", "horse_serial_id")

# 打击、防御、机动、冲力、侦察、隐蔽。兵力损耗不改变刀装加成。
BONUSES = {
    1: (0, 0, 0, 0, 1, 1), 2: (0, 0, 0, 0, 2, 2), 3: (0, 0, 0, 0, 3, 3),
    4: (0, 0, 1, 2, 0, 0), 5: (0, 0, 2, 3, 0, 0), 6: (0, 0, 3, 5, 0, 0),
    7: (0, 0, 2, 0, 0, 1), 8: (0, 0, 2, 0, 0, 2), 9: (0, 0, 5, 0, 0, 3),
    10: (1, 2, 0, 0, 0, 0), 11: (2, 2, 0, 0, 0, 0), 12: (3, 5, 0, 0, 0, 0),
    13: (0, 5, 0, 0, 0, 0), 14: (0, 7, 0, 0, 0, 0), 15: (0, 10, 0, 0, 0, 0),
    16: (1, 0, 2, 0, 0, 0), 17: (2, 1, 3, 0, 0, 0), 18: (3, 3, 5, 0, 0, 0),
    19: (1, 3, 0, 1, 0, 0), 20: (2, 3, 1, 2, 0, 0), 21: (3, 5, 3, 3, 0, 0),
    22: (0, 2, 2, 0, 1, 1), 23: (0, 3, 3, 0, 2, 2), 24: (0, 5, 5, 0, 3, 3),
    25: (0, 0, 0, 0, 0, 2), 26: (1, 0, 0, 1, 0, 3), 27: (3, 0, 0, 3, 0, 5),
    28: (0, 0, 0, 0, 2, 0), 29: (1, 0, 0, 1, 3, 0), 30: (3, 0, 0, 3, 5, 0),
    31: (2, 0, 0, 0, 1, 1), 32: (3, 0, 0, 0, 2, 2), 33: (6, 0, 0, 0, 3, 3),
    34: (0, 0, 0, 0, 2, 0), 35: (1, 0, 0, 1, 3, 0), 36: (3, 0, 0, 3, 5, 0),
    37: (0,) * 6, 38: (0,) * 6, 237: (1, 0, 2, 0, 0, 0),
    238: (1, 1, 2, 0, 0, 0), 239: (2, 2, 3, 0, 0, 0),
    10001: (3, 0, 7, 0, 0, 0), 10002: (0, 3, 10, 3, 0, 0),
    10003: (2, 2, 13, 0, 0, 0), 10004: (0, 2, 17, 0, 2, 2),
    10005: (0, 0, 13, 3, 0, 0), 10006: (0, 3, 15, 0, 0, 0),
    10007: (0, 0, 13, 0, 3, 2), 10008: (3, 0, 17, 0, 0, 2),
    11011: (0, 0, 5, 0, 0, 0), 11021: (3, 0, 2, 0, 0, 0), 11031: (5, 0, 0, 0, 0, 0),
    11045: (5,) * 6,
}
BONUSES.update({100 + n: BONUSES[n] for n in range(3, 31, 3)})
BONUSES.update({n: (2,) * 6 for n in range(11041, 11045)})
BONUSES.update({n: (3,) * 6 for n in range(11046, 11050)})


def _number(value):
    return int(value) if str(value).isdecimal() and len(str(value)) <= 12 else None


def team_stats(rows, stock):
    """返回各项合计。缺面板时只留空该项，装备不明时不把裸值当成现装。"""
    if not 1 <= len(rows) <= 6:
        return None
    totals = {}
    for field in FIELDS:
        values = [_number(row.get(field)) for row in rows]
        totals[field] = sum(values) if None not in values else None
    items = {str(i["serial_id"]): _number(i.get("equip_id")) for i in stock or [] if i.get("serial_id")}
    seen = set()
    for row in rows:
        if any(row.get(k) not in (None, "", 0, "0") for k in ("artifact_serial_id1", "artifact_serial_id2")):
            return None
        for slot in SLOTS:
            if slot not in row:
                return None
            if row[slot] in (None, "", 0, "0"):
                continue
            serial = str(row[slot])
            bonus = BONUSES.get(items.get(serial))
            if not bonus or serial in seen:
                return None
            seen.add(serial)
            for field, value in zip(FIELDS[1:-1], bonus):
                if totals[field] is not None:
                    totals[field] += value
    return totals
