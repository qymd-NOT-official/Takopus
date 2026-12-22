"""小判目标的纸面比较。优先留箱，远征和开箱建议，不写入委托。"""
from itertools import groupby, product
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


def steps(lane):
    groups = [(code, len(list(group))) for code, group in groupby(lane)]
    return " → ".join(f"{code}×{n}" if n > 1 else code for code, n in groups)


def project(lanes, maps, gap, hours):
    """每天同一时刻起跑。最后一天只取各队路线前缀，优先少跑，再比回程时间。"""
    daily = sum(maps[c]["小判"] for lane in lanes.values() for c in lane)
    if not daily or gap <= 0 or hours <= 0:
        return 0, {}, 0
    rounds = min((gap - 1) // daily, ceil(hours / 24) - 1)
    remaining = gap - rounds * daily
    options = []
    for lane in lanes.values():
        choices = [(0, 0, 0)]
        minutes = income = 0
        for n, code in enumerate(lane, 1):
            minutes += maps[code]["duration_min"]
            if minutes >= (hours - rounds * 24) * 60:
                break
            income += maps[code]["小判"]
            choices.append((n, minutes, income))
        options.append(choices)

    def rank(combo):
        trips, times, values = zip(*combo)
        return max(0, remaining - sum(values)), sum(trips), max(times), sum(values)

    last = min(product(*options), key=rank)
    picks = {team: lanes[team][:n] for team, (n, _, _) in zip(lanes, last) if n}
    return rounds, picks, rounds * daily + sum(value for _, _, value in last)


def compare(inventory, cost, days, reserve, activity_team, preset, busy, hours):
    stock = ((inventory.get("resources") or {}).get("小判") or {}).get("count")
    boxes = inventory.get("koban_boxes") or {}
    boxed = inventory.get("koban_reserve")
    if type(stock) is not int or cost is None or reserve < 0:
        return None
    balance = stock - cost
    gap = max(0, reserve - balance)
    cash = [f"上次同步有现钱 {stock:,}，预计票费 {cost:,}。"]
    if balance >= 0:
        cash.append(f"现钱够付，箱子先不动。扣完票费预计余 {balance:,}。")
    else:
        cash.append(f"票费还差 {-balance:,}，先靠远征补，补票前看实际到账。")
    if boxed is not None:
        cash.append(f"未开箱另有 {boxed:,}。" + (
            f"连箱算预计余 {balance + boxed:,}。" if balance + boxed >= 0 else ""))
    else:
        cash.append("小判箱记录不全，暂不计入。")
    if gap and reserve:
        cash.append(f"想保留 {reserve:,} 现钱，还要补 {gap:,}，按活动天数日均 {ceil(gap/max(1, days)):,}。")
    state = game_sword_archive.read_archive(None) or {}
    activity = members(state, activity_team) if activity_team and not preset else []
    tired = sum(0 <= m["fatigue"] < 20 for m in activity)
    warning = ""
    if tired:
        warning = f"上次同步部队{activity_team}有 {tired} 振气力低于 20，开场前先核对。"
    elif preset:
        warning = "花牌使用预设编队，请在开场前核对实际气力。"
    lines = []
    income = 0
    if gap and activity_team:
        auto = scheduler.load_config().get("automation", {})
        teams = auto.get("teams") or [2, 3, 4]
        maps = expedition_planner.load_maps()
        used = set(busy) | {activity_team}
        lanes = {}
        daily = 0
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
            lanes[team] = lane
            lines.append(f"部队{team} · {steps(lane)} · {minutes/60:g} 小时 · {value:,} 小判")
        if daily:
            rounds, picks, income = project(lanes, maps, gap, hours)
            lines.append(f"每轮 {daily:,} 小判。按现在起每天一轮、全程大成功试算，未扣等待和刷花时间。")
            if income >= gap:
                last = "、".join(f"部队{team} 跑 {steps(lane)}" for team, lane in picks.items())
                prefix = f"跑完 {rounds} 轮后，" if rounds else ""
                lines.append(f"{prefix}{last} 即可。预计共收 {income:,}，扣票费后余 {balance+income:,}。")
            else:
                lines.append(f"收摊前预计最多收 {income:,}，离目标仍差 {gap-income:,}。")
        else:
            lines.append("上次同步没有可按整条路线估算的空闲队。")
        lines.insert(0, f"留出花牌部队{activity_team}，按小判模板试算，收益到账后才算现钱。")
    fallback = ""
    shortage = -balance - income
    if shortage > 0:
        combination = boxes_for(shortage, boxes)
        if combination:
            amount, label = combination
            fallback = f"若远征后票费仍差 {shortage:,}，可手动开{label}，共 {amount:,}。"
        elif boxed is not None and boxed < shortage:
            fallback = f"即使算上未开的箱子，票费还差 {shortage-boxed:,}。"
        else:
            fallback = "票费可能不够，开箱前请核对实际缺口和库存。"
    elif income < gap:
        lines.append("票费预计够付，可以暂时低于保留目标，箱子先留着。")
    return dict(cash=cash, routes=lines, warning=warning, fallback=fallback)
