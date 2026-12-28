"""秘宝小判预算。仅按本次委托派首趟，开箱始终只给建议。"""
from datetime import datetime
from itertools import groupby, product
from math import ceil, isfinite
from statistics import median

from touken import advisor, expedition_planner, game_sword_archive, sword_db, youzu_log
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
        since = max(row["observed_at"], party["status_at"]) if row.get("observed_at") and party.get("status_at") else None
        rows.append(dict(level=youzu_log._int(row.get("level")), sword_type=found[1]["type"], rest_since=since,
                         fatigue=youzu_log._int(row.get("fatigue"), -1),
                         injury=youzu_log.injury_tier(hp, maximum)))
    return rows


def steps(lane):
    groups = [(code, len(list(group))) for code, group in groupby(lane)]
    return " → ".join(f"{code}×{n}" if n > 1 else code for code, n in groups)


def project(lanes, maps, gap, hours, *, readiness=None, urgent=False):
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
        # 只用当前气力比较今天能出发的队伍，不把它外推到未来几天。
        selected = [readiness[t]["average"] for t, n in zip(lanes, trips)
                    if readiness and not rounds and n]
        mean = sum(selected) / len(selected) if selected else 0
        return (max(0, remaining - sum(values)), sum(trips),
                max(times) if urgent else 0, -mean, max(times), sum(values))

    last = min(product(*options), key=rank)
    picks = {team: lanes[team][:n] for team, (n, _, _) in zip(lanes, last) if n}
    return rounds, picks, rounds * daily + sum(value for _, _, value in last)


def _sakura_seconds(store, now):
    """最近 90 天实际跑完的 1-1 单圈耗时，不含换队和还队。"""
    if store is None or now is None:
        return None
    rows = store.recent_events(script="sakura", event_type="sortie.completed",
                               from_ts=now - 90 * 86400, to_ts=now, limit=100)
    seconds = []
    for row in rows:
        p = row["payload"]
        duration = p.get("duration_seconds")
        if (p.get("chapter") == p.get("map_no") == 1 and p.get("outcome") == "completed"
                and p.get("battle_count") == 2 and type(duration) in (int, float)
                and isfinite(duration) and duration > 0):
            seconds.append(duration)
    return median(seconds) if len(seconds) >= 3 else None


def preparation_notes(store, now, readiness, selected, maps, hours, urgent):
    """建议只针对首趟，不替玩家开刷花或改排班。"""
    from touken.expedition_receipts import trip_samples
    from touken.telemetry import TelemetryStore

    history = {}
    if isinstance(store, TelemetryStore) and now is not None:
        for trip in trip_samples(store, now - 30 * 86400, now):
            if trip["usable"]:
                mood = expedition_planner.sakura_readiness(trip["departure"]["members"])
                if mood:
                    history.setdefault((trip["map_code"], mood["band"]), []).append(trip["result"])
    missing = sum(readiness[t]["missing"] for t in selected)
    if not missing:
        if all(readiness[t]["average"] == 100 for t in selected):
            yield "首趟全员气力 100，直接派。续派时重新看气力。"
        else:
            yield "首趟都在飘花，直接派。飘花仍可能普通成功，届时按实收重算。"
    elif urgent:
        yield f"有 {missing} 振没飘花，票钱紧，先出发。普通成功可能没有小判。"
    else:
        seconds = _sakura_seconds(store, now)
        for team, lane in selected.items():
            count = readiness[team]["missing"]
            if not count:
                continue
            slack = hours * 60 - sum(maps[c]["duration_min"] for c in lane)
            note = f"部队{team} 有 {count} 振没飘花。"
            if seconds is None:
                yield note + "缺少近期刷花耗时，先按原队出发。"
                continue
            # 每振先按一圈比较，实际刷满可能要多圈，不能用旧版气力增量承诺时间。
            minutes = count * seconds / 60
            if minutes >= slack:
                yield note + f"每振先刷一圈合计约 {minutes:.1f} 分钟，可能少收一趟，建议直接派。"
            else:
                yield note + (f"每振先刷一圈合计约 {minutes:.1f} 分钟，未计换队和追加圈数。"
                              "有空可手动补花，本次直接派。")
    for team, lane in selected.items():
        band = readiness[team]["band"]
        results = history.get((lane[0], band))
        if results:
            yield (f"{lane[0]} · {band} · 近 30 天可核对 {len(results)} 趟，"
                   f"其中 {results.count('大成功')} 趟大成功。")


def today_income(store, now, observed):
    """只展示已确认的远征奖励，现金余额始终以库存为准。"""
    start = advisor._next_game_day_reset(now) - 86400
    total = latest = 0
    before = None
    while True:
        rows = store.recent_events(limit=500, script="youzu_log", event_type="resource.change",
                                   from_ts=start, to_ts=now + 1, before_id=before)
        for row in rows:
            p = row["payload"]
            if (row["ts"] <= now and p.get("resource") == "小判"
                    and p.get("source") == "youzu_log.conquest/complete"
                    and p.get("attribution") == "confirmed" and type(p.get("delta")) is int
                    and p["delta"] > 0):
                total += p["delta"]
                latest = max(latest, row["ts"])
        if len(rows) < 500:
            break
        before = rows[-1]["id"]
    if not total:
        return ""
    note = "有奖励晚于余额记录，等现钱同步后再扣减缺口。" if latest > (observed or 0) else "按现钱重算，不重复加。"
    return f"今日远征已确认收入 {total:,} 小判。{note}"


def compare(inventory, cost, days, reserve, activity_team, preset, busy, hours, *, now=None, store=None, events=()):
    stock = ((inventory.get("resources") or {}).get("小判") or {}).get("count")
    boxes = inventory.get("koban_boxes") or {}
    boxed = inventory.get("koban_reserve")
    if type(stock) is not int or cost is None or reserve < 0:
        return None
    balance = stock - cost
    gap = max(0, reserve - balance)
    observed = inventory["resources"]["小判"].get("observed_at")
    stamp = datetime.fromtimestamp(observed, advisor._TZ).strftime("%m/%d %H:%M") if observed else "上次同步"
    cash = [f"{stamp} 现钱 {stock:,}，预计票费 {cost:,}。"]
    if store is not None and now is not None:
        if receipt := today_income(store, now, observed):
            cash.append(receipt)
    if balance >= 0:
        cash.append(f"现钱够付，箱子先不动。扣完票费预计余 {balance:,}。")
    else:
        cash.append(f"票费还差 {-balance:,}，先靠远征补，补票前看实际到账。")
    if boxed is not None:
        cash.append(f"未开箱另有 {boxed:,}。" + (
            f"连箱算预计余 {balance + boxed:,}。" if balance + boxed >= 0 else ""))
    else:
        cash.append("小判箱记录不全，暂不计入。")
    if not gap:
        cash.append("扣完票费也达到保留目标，不用再为秘宝加派远征。")
    if gap and reserve:
        cash.append(f"想保留 {reserve:,} 现钱，还要补 {gap:,}，按活动天数日均 {ceil(gap/max(1, days)):,}。")
    state = game_sword_archive.read_archive(None) or {}
    if events:
        state = game_sword_archive.update_archive(events, state) or state
    activity = members(state, activity_team) if activity_team and not preset else []
    from touken.flower_control import resting_fatigue
    tired = [m for m in activity if 0 <= resting_fatigue(m["fatigue"], m.get("rest_since"), now) < 20]
    warning = ""
    if tired:
        estimated = any(resting_fatigue(m["fatigue"], m.get("rest_since"), now) != m["fatigue"] for m in tired)
        basis = "按待机推算，" if estimated else "上次同步"
        warning = f"{basis}部队{activity_team}有 {len(tired)} 振气力低于 20，开场前先核对。"
    elif preset:
        warning = "花牌使用预设编队，请在开场前核对实际气力。"
    lines = []
    income = 0
    departures = {}
    reasons = {}
    if gap and activity_team:
        schedule = scheduler.load_config()
        auto = schedule.get("automation", {})
        teams = auto.get("teams") or [2, 3, 4]
        maps = expedition_planner.load_maps()
        used = set(busy) | {activity_team} | scheduler.managed_teams(schedule)
        lanes = {}
        readiness = {}
        daily = 0
        if auto.get("enabled"):
            lines.append("已留出独立排班负责的队伍。")
        for team, lane in zip(teams, scheduler.PRESETS["小判"]):
            if team in used or team not in range(2, 6):
                continue
            used.add(team)
            squad = members(state, team)
            mood = expedition_planner.sakura_readiness(squad)
            if not mood:
                reasons[team] = "无法确认在家且可派遣"
                continue
            if any(m["injury"] == "重伤" for m in squad):
                reasons[team] = "上次同步有重伤队员"
                continue
            if any(m["fatigue"] < 20 for m in squad):
                reasons[team] = "上次同步有队员气力低于 20"
                continue
            if any(code not in maps or not expedition_planner.check_map_eligibility(
                    code, maps[code], squad)["eligible"] for code in lane):
                reasons[team] = "未满足整条路线的条件"
                continue
            value = sum(maps[code]["小判"] for code in lane)
            daily += value
            minutes = sum(maps[code]["duration_min"] for code in lane)
            lanes[team] = lane
            reasons[team] = "本次试算无需派这队"
            readiness[team] = mood
            condition = mood["band"]
            if mood["average"] < 100:
                condition += f" · 平均气力 {mood['average']:.1f}"
            lines.append(f"部队{team} · {steps(lane)} · {minutes/60:g} 小时 · {value:,} 小判 · {condition}")
        if daily:
            rounds, picks, income = project(lanes, maps, gap, hours,
                                            readiness=readiness, urgent=balance < 0)
            lines.append(f"每轮 {daily:,} 小判。按现在起每天一轮、全程大成功试算，未扣等待和刷花时间。")
            departures = {team: lane[0] for team, lane in (lanes if rounds else picks).items()}
            if departures:
                if len(departures) < len(lanes):
                    lines.append("先尽量补足缺口，再少跑几趟。" + (
                        "票钱不足，优先早点收钱，再比平均气力。" if balance < 0 else
                        "趟数相同先比平均气力，再比回程时间。"))
                lines.extend(preparation_notes(store, now, readiness, lanes if rounds else picks,
                                               maps, min(24, hours) if rounds else hours, balance < 0))
            if now is not None:
                upcoming = []
                for team, code in departures.items():
                    end = datetime.fromtimestamp(now + maps[code]["duration_min"] * 60, advisor._TZ)
                    upcoming.append(f"部队{team} {code} 约 {end:%m/%d %H:%M} 回来")
                if upcoming:
                    lines.insert(0, "现在出发，" + "，".join(upcoming) + "。")
                else:
                    lines.append("现在出发也赶不上收摊，先不加派。")
            if income >= gap:
                last = "、".join(f"部队{team} 跑 {steps(lane)}" for team, lane in picks.items())
                prefix = f"跑完 {rounds} 轮后，" if rounds else ""
                lines.append(f"{prefix}{last} 即可。若全程大成功，共收 {income:,}，扣票费后余 {balance+income:,}。")
            else:
                lines.append(f"全程大成功时收摊前最多收 {income:,}，离目标仍差 {gap-income:,}。")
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
    return dict(cash=cash, routes=lines, warning=warning, fallback=fallback, departures=departures,
                gap=gap, reasons={k: v for k, v in reasons.items() if k not in departures})


def forecast(store, flower, goal, busy, now, events=(), *, explain=True):
    if not flower or flower["cost"] is None or now >= goal["end"]:
        return None
    inventory = store.client_item_inventory(now)
    if events:
        from touken import game_state
        cash = game_state.resource_facts(events).get("小判")
        previous = (inventory.get("resources") or {}).get("小判") or {}
        if cash and previous.get("observed_at", 0) <= cash["observed_at"] <= now:
            inventory = {**inventory, "resources": {"小判": cash}}
    return compare(inventory, flower["cost"], flower["days"],
                   goal["reserve"], goal["team"], goal["preset"], busy,
                   (goal["end"] - now) / 3600, now=now, store=store if explain else None, events=events)


def dispatch_stream(agent, routes, goal, *, returning=False, review=None):
    """收取后重新算，只能从已核对的队伍、地图中减项。"""
    import time
    from touken import game_state, telemetry
    from touken.runtime_paths import STATUS_DIR
    from . import hanafuda_goal

    def recheck():
        events = game_state.available_events(getattr(agent, "device", None))
        now = time.time()
        card = advisor.load_event_cards(STATUS_DIR).get("秘宝之里")
        if not card or hanafuda_goal.window(card)[1].timestamp() != goal["end"] or now >= goal["end"]:
            return []
        store = telemetry.get_telemetry_store()
        flower = hanafuda_goal.preview(store, card, now, goal["difficulty"])
        busy = set(range(2, 6)) - {row["team_no"] for row in routes}
        result = forecast(store, flower, goal, busy, now, events, explain=False)
        from touken import player_control
        if player_control.held():
            return []
        if review:
            return review.filter(routes, events, now, result)
        allowed = result["departures"] if result else {}
        return [r for r in routes if allowed.get(r["team_no"]) == r["map_code"]]

    repeats = goal.get("repeats", 0) if not returning else 0
    before = scheduler.expedition_records() if repeats else {}
    options = {"already_collected": True} if review and review.already_collected else {}
    result = yield from agent._daily_expedition_step(routes, recheck=recheck, **options)
    if repeats and result.ok:
        from .koban_returns import departures
        pending = departures(routes, before, {r["team_no"]: repeats for r in routes}, goal["end"])
        if pending:
            agent._koban_watch = dict(goal=goal, pending=pending)
    return result
