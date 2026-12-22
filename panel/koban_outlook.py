"""小判目标的纸面比较。开箱和小判排班互为备选，不写入委托。"""
from itertools import groupby
from math import ceil

from touken import expedition_planner, game_sword_archive, sword_db, youzu_log
from . import scheduler


def boxes_for(gap, boxes):
    """先少开金额，再少开箱子。按大中小 700/400/200 的面值计算。"""
    if gap <= 0:
        return None
    counts = []
    for size, value in zip("大中小", (700, 400, 200)):
        row = boxes.get("小判箱·" + size) or {}
        count = row.get("count")
        if row.get("value_each") != value or type(count) is not int or count < 0:
            return None
        counts.append(count)
    big, mid, small = counts
    # 四个大箱与七个中箱等额；中小箱能拼出的余数每四个大箱重复一次。
    limit = min(big, ceil(gap / 700))
    choices = []
    for a in range(limit, max(-1, limit - 5), -1):
        rest = max(0, gap - a * 700)
        for b in {min(mid, rest // 400), min(mid, ceil(rest / 400))}:
            c = max(0, ceil((rest - b * 400) / 200))
            value = a * 700 + b * 400 + c * 200
            if c <= small and value >= gap:
                choices.append((value, a + b + c, a, b, c))
    if not choices:
        return None
    value, _, *amounts = min(choices)
    return value, "、".join(f"{size}箱 × {n}" for size, n in zip("大中小", amounts) if n)


def members(state, team):
    party = ((state.get("formation") or {}).get("teams") or {}).get(str(team)) or {}
    if not party.get("home"):
        return []
    rows = []
    for sid in (party.get("slots") or {}).values():
        if not sid:
            continue
        row = (state.get("swords") or {}).get(str(sid)) or {}
        found = sword_db.find_game_sword(youzu_log._int(row.get("sword_id")))
        hp, maximum = youzu_log._int(row.get("hp"), -1), youzu_log._int(row.get("hp_max"))
        if not found or not 0 < hp <= maximum:
            return []
        rows.append(dict(level=youzu_log._int(row.get("level")), sword_type=found[1]["type"],
                         fatigue=youzu_log._int(row.get("fatigue"), -1),
                         injury=youzu_log.injury_tier(hp, maximum)))
    return rows


def compare(inventory, cost, days, reserve, activity_team, preset, busy, hours):
    stock = ((inventory.get("resources") or {}).get("小判") or {}).get("count")
    boxes = inventory.get("koban_boxes") or {}
    boxed = inventory.get("koban_reserve")
    if type(stock) is not int or cost is None or reserve < 0:
        return None
    balance = stock - cost
    gap = max(0, reserve - balance)
    cash = [f"按上次同步，现钱 {stock:,}，扣票费后预计余 {balance:,}。"]
    if boxed is not None:
        cash.append(f"未开箱另有 {boxed:,}，合计预计余 {balance + boxed:,}。")
    else:
        cash.append("小判箱记录不全，暂不计入。")
    if gap:
        cash.append(f"离现钱目标差 {gap:,}，活动期每天平均补 {ceil(gap/days):,}。")
        combination = boxes_for(gap, boxes)
        if combination:
            amount, label = combination
            cash.append(f"只靠库存补齐可开{label}，共 {amount:,}，预计余 {balance + amount:,}。")
        elif boxed is not None:
            cash.append(f"全开仍差 {max(0, gap-boxed):,}。")
    state = game_sword_archive.read_archive(None) or {}
    activity = members(state, activity_team) if activity_team and not preset else []
    tired = sum(0 <= m["fatigue"] < 20 for m in activity)
    warning = ""
    if tired:
        warning = f"上次同步部队{activity_team}有 {tired} 振气力低于 20，开场前先核对。"
    elif preset:
        warning = "花牌使用预设编队，请在开场前核对实际气力。"
    lines = []
    if gap and activity_team:
        auto = scheduler.load_config().get("automation", {})
        teams = auto.get("teams") or [2, 3, 4]
        maps = expedition_planner.load_maps()
        used = set(busy) | {activity_team}
        daily = capacity = 0
        if auto.get("enabled"):
            lines.append("独立排班已开启，以下为模板对照，不能与原排班收益相加。")
        for team, lane in zip(teams, scheduler.PRESETS["小判"]):
            if team in used or team not in range(2, 6):
                continue
            used.add(team)
            squad = members(state, team)
            if not squad or any(m["injury"] == "重伤" or m["fatigue"] < 20 for m in squad):
                continue
            if any(code not in maps or not expedition_planner.check_map_eligibility(
                    code, maps[code], squad)["eligible"] for code in lane):
                continue
            value = sum(maps[code]["小判"] for code in lane)
            daily += value
            minutes = sum(maps[code]["duration_min"] for code in lane)
            groups = [(code, len(list(group))) for code, group in groupby(lane)]
            steps = " → ".join(f"{code}×{n}" if n > 1 else code for code, n in groups)
            lines.append(f"部队{team} · {steps} · {minutes/60:g} 小时 · {value:,} 小判")
            # 按模板每天同一时刻开班，最后一班只计收摊前能回来的部分。
            elapsed = 0
            for code in lane:
                elapsed += maps[code]["duration_min"]
                capacity += max(0, ceil((hours*60 - elapsed) / 1440)) * maps[code]["小判"]
        if daily:
            lines.append(f"合计每轮 {daily:,}，需 {ceil(gap/daily)} 轮。按全程大成功估算，所得箱子需另开。")
            if gap > capacity:
                lines.append(f"即使现在起每天一轮，收摊前预计仍差 {gap-capacity:,}。")
            lines.append("仅按上次队伍和已知条件试算，未扣等待和刷花时间。")
        else:
            lines.append("上次同步没有可按整条路线估算的空闲队。")
        lines.insert(0, f"留出花牌部队{activity_team}，按小判模板比较整轮收益。")
    return dict(cash=cash, routes=lines, warning=warning)
