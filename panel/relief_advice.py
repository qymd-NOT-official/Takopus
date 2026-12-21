"""委托预览中的替补试排。只比较队外同职责人选，不改动委托与手入设置。"""
from collections import Counter

from touken import event_briefing, sword_db, youzu_log
from touken.client_equipment import troop_capacity
from touken.lineup_gear import _assets
from touken.team_state import injury_reaches_threshold

from .activity_automation import _number
from .lineup_equipment import archived_equipment


def _member(sid, row):
    found = sword_db.find_game_sword(_number(row.get("sword_id")))
    if not found or str(row.get("serial_id")) != sid:
        return None
    catalog, info, form = found
    name = info.get("name_zh") or info["name"]
    hp, maximum = _number(row.get("hp")), _number(row.get("hp_max"))
    fatigue = _number(row.get("fatigue"), -1)
    if not 0 < hp <= maximum or not 0 <= fatigue <= 100:
        return None
    return dict(sid=sid, catalog=catalog, kind=info["type"], form=form, row=row,
                label=name + ("·极" if form == "kiwame" else ""),
                capacity=troop_capacity(info, form), fatigue=fatigue,
                injury=youzu_log.injury_tier(hp, maximum), level=_number(row.get("level")))


def _role(m, targets, osaka):
    if m["sid"] in targets:
        return "点名培养"
    if osaka and m["catalog"] == "touken_043_hakata_toushirou":
        return "小判加成"
    if m["catalog"] == "touken_208_heishi_shourinken":
        return "封枪"
    if m["kind"] in ("剣", "剑"):
        return "神技"
    return ""


def osaka_floor_advice(state, params, gear):
    """按长挂挖小判的打法比较候选层。只看同步阵容，不推断解锁进度或收益。"""
    def result(reason, floor=None):
        return dict(floor=floor, reason=reason)

    team = str(params.get("team_no", 3))
    if team.startswith("preset:"):
        return result("本次会换预设，当前阵容不能代表换队后的人选。")
    party = ((state.get("formation") or {}).get("teams") or {}).get(team) or {}
    if party.get("home") is not True:
        return result(f"上次同步未确认部队{team}在本丸，先核对阵容。")
    slots = party.get("slots") or {}
    ids = [str(slots.get(i)) for i in "123456"]
    swords = state.get("swords") or {}
    members = [_member(s, swords.get(s) or {}) for s in ids]
    if len(set(ids)) != 6 or not all(members):
        return result(f"部队{team}未确认到六振完整资料，暂不选层。")
    threshold = params.get("repair_threshold") or "light"
    for m in members:
        if m["injury"] and injury_reaches_threshold(m["injury"], threshold):
            return result(f"{m['label']}{m['injury']}，先核对伤停设置。降层不能代替处理伤势。")
        if m["fatigue"] < 20:
            return result(f"{m['label']}疲劳，先恢复气力再考虑楼层。")
    hakata = any(_role(m, (), True) == "小判加成" for m in members)
    bonus = "博多在队，有小判加成。" if hakata else "博多不在队，少了小判加成。"
    keepers = [(i, m) for i, m in enumerate(members, 1) if _role(m, (), True) == "封枪"]
    if len(keepers) != 1:
        return result(bonus + "未确认唯一的丙子，长挂选往期没有高速枪的 88 层。91 层也要防枪。", 88)
    slot, keeper = keepers[0]
    morale = keeper["fatigue"]
    facts = f"{bonus}丙子在{slot}号位，气力 {morale}。"
    if morale < 50:
        return result(facts + "丙子没花，先刷花或选 88 层。91 层也要靠丙子封枪。", 88)
    plan = event_briefing.flower_plan("osaka", 99)
    if not plan:
        return result(facts + "缺少本期控花参考，暂不推荐高层。")
    equipped = {serial for i in range(1, 4)
                if (serial := _number(keeper["row"].get(f"equip_serial_id{i}"))) > 0}
    bows = sum((gear.get(serial) or "").split("·")[0] == plan["troop"] for serial in equipped)
    facts += f"已确认{plan['troop']} {bows}/{plan['count']}。"
    if params.get("rotate_captain") in (True, "true", "1", "on"):
        return result(facts + "轮换队长会打乱控花站位，长挂优先 88 层。", 88)
    if slot != plan["slot"] or bows < plan["count"]:
        return result(facts + "已有花，确认护卫能清枪后可先试 91 层。99 层建议先核对二号位三弓。", 91)
    return result(facts + "符合二号位三弓争誉的打法。确认护卫能及时清枪后，可试 99 层。", 99)


def _gear(member, names):
    row = member["row"]
    if not member["capacity"] or any(_number(row.get(f"artifact_serial_id{i}")) for i in (1, 2)):
        return None
    equipped = Counter()
    for i in range(1, member["capacity"] + 1):
        key = f"equip_serial_id{i}"
        if key not in row:
            return None
        value = row[key]
        if value in (None, 0, "0", ""):
            continue
        if str(value) not in names:
            return None
        equipped[names[str(value)]] += 1
    return equipped


# 机动、打击，见 docs/strategy/mobility.md。仅比较现有马，不拆借。
_HORSES = {"01王庭": (7, 3), "02三国黑": (10, 0), "03松风": (13, 2),
           "04小云雀": (17, 0), "05高楯黑": (13, 0), "06花柑子": (15, 0),
           "07青海波": (13, 0), "08望月": (17, 3)}


def _horse(row, names, field):
    serial = row.get("horse_serial_id", "unknown")
    if field.horse_factor == 0 or serial in (None, 0, "0", ""):
        return 0, 0
    stats = _HORSES.get(names.get(str(serial)))
    if not stats or field.horse_factor is None:
        return None
    return tuple(field.horse_bonus(value) for value in stats)


def _compare(original, candidate, names, stock, field):
    # 同刀种、形态及刀装组合下比较档案数值，不把装备加成再算一次。
    if candidate["level"] < original["level"] or not original["level"]:
        return "等级不足"
    minimum_morale = 81 if original["fatigue"] >= 81 else 50 if original["fatigue"] >= 50 else 20
    if candidate["fatigue"] < minimum_morale:
        return "气力不足"
    base, other = original["row"], candidate["row"]
    required_horse, mounted = _horse(base, names, field), _horse(other, names, field)
    if required_horse is None or mounted is None:
        return "马匹待确认"
    if any(a > b for a, b in zip(required_horse, mounted)):
        return "马匹加成不足"
    required, held = _gear(original, names), _gear(candidate, names)
    if required is None or held is None or sum(required.values()) != original["capacity"]:
        return "装备待确认"
    missing = required - held
    if held - required or missing - stock:
        return "现装不符" if held - required else "同款刀装不足"
    for key, label in (("mobile", "机动"), ("atk", "打击")):
        minimum = _number(base.get(key))
        if not minimum or not _number(other.get(key)):
            return "属性待确认"
        if _number(other[key]) < minimum:
            return label + "不足"
    return missing


def relief_notes(state, params, field, *, osaka=False, targets=()):
    """伤停或疲劳才试排。已借出的刀和库存不会重复分配。"""
    teams = (state.get("formation") or {}).get("teams", {})
    team = teams.get(str(params.get("team_no", 3)))
    if not isinstance(team, dict) or team.get("home") is not True:
        return []
    if any(not isinstance(t, dict) or set(t.get("slots") or {}) != set("123456") for t in teams.values()):
        return []
    swords = state.get("swords", {})
    slots = team["slots"]
    occupied = {str(s) for party in teams.values() for s in party["slots"].values() if s}
    members = {sid: m for sid, row in swords.items() if (m := _member(sid, row))}
    lineup = [members.get(str(slots[i])) for i in "123456"]
    if any(m is None for m in lineup) or len({m["sid"] for m in lineup}) != 6:
        return []
    threshold = params.get("repair_threshold") or "light"
    blocked = [m for m in lineup if m["fatigue"] < 20 or (
        m["injury"] and injury_reaches_threshold(m["injury"], threshold))]
    if not blocked:
        return []
    equipment = archived_equipment(state)
    names, stock = _assets(swords, equipment or [])
    used = {m["catalog"] for m in lineup}
    identities = Counter((m["label"], m["level"]) for m in members.values())
    bench = [m for sid, m in members.items() if sid not in occupied and not m["injury"]
             and _number(m["row"].get("protect")) == 1 and not _role(m, targets, osaka)]
    notes, unavailable = [], {}
    for original in blocked:
        label = original["label"]
        role = _role(original, targets, osaka)
        if role:
            notes.append(f"{label}承担{role}，保留原位，优先考虑换队或等待。")
            continue
        if not equipment:
            unavailable.setdefault("库存待确认", []).append(label)
            continue
        choices, issues = [], Counter()
        for other in bench:
            if (other["catalog"] in used or other["kind"] != original["kind"]
                    or other["form"] != original["form"]):
                continue
            if identities[other["label"], other["level"]] != 1:
                issues["同名同级待确认"] += 1
                continue
            result = _compare(original, other, names, stock, field)
            if isinstance(result, str):
                issues[result] += 1
            else:
                choices.append((other, result))
        if not choices:
            reason = "、".join(issues) or "无空闲同刀种同形态人选"
            unavailable.setdefault(reason, []).append(label)
            continue
        candidate, needed = min(choices, key=lambda x: (
            sum(x[1].values()), -x[0]["level"], -x[0]["fatigue"], x[0]["sid"]))
        stock.subtract(needed)
        used.add(candidate["catalog"])
        gear = "需从库存补" + "、".join(f"{k}×{v}" for k, v in needed.items()) if needed else "沿用现装"
        notes.append(f"{label}可考虑由{candidate['label']} {candidate['level']}级替班，{gear}。")
    for reason, labels in unavailable.items():
        notes.append("、".join(labels) + f"暂无合适替补（{reason}）。")
    return ["替补试排 · " + "".join(notes) + "仅供参考，不自动换人或用符。"]
