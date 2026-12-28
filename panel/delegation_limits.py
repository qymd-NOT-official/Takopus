"""委托专用。预览上限随断点保留，每块执行前只缩减本次参数。"""
import time

from touken.advisor import _next_game_day_reset
from touken.game_state import available_events, successful_body
from touken.youzu_log import _event_epoch
from .daily_chores import forge_target

CONSUMING = {"forge", "synthesize", "dismantle"}


def day_start(now):
    return int(_next_game_day_reset(now)) - 86400


def _session(events, start, now, kind):
    """只看最后一次登录后的记录。记录从半途开始时不能证明之前没做。"""
    login, first = None, None
    rows = []
    complete = True
    relevant = {
        "practice": {"/battle/practicebattle"},
        "forge": {"/forge/start", "/forge/startmultiple", "/forge/fastmultiple"},
        "synthesize": {"/composition/compose"},
        "dismantle": {"/sword/dismantle_many"},
        "hyakki": {"/sally/raid_sally"},
        "hanafuda": {"/sally/eventsally"},
        "yosari": {"/sally/parallelpastsally"},
    }[kind]
    for event in events:
        ts = _event_epoch(event)
        if not ts or ts > now:
            if event.get("endpoint") in relevant:
                complete = False
            continue
        if first is None:
            first = ts
        if event.get("endpoint") == "/login/start" and successful_body(event):
            if ts > start:
                complete = False
            rows = []
            login = ts
        rows.append(event)
    if not any(_event_epoch(e) >= start and successful_body(e) for e in reversed(rows)):
        return [], login, False
    return rows, login, bool(first and first <= start and complete)


def _spent(rows, kind, start):
    from touken.sword_receipts import _daily_actions, single_forge_slot
    if kind != "forge":
        if any(ts >= start and p["action"] == kind for ts, _, p in _daily_actions(rows)):
            return 1
        ep = "/composition/compose" if kind == "synthesize" else "/sword/dismantle_many"
        # 请求没有对应结果或本体不匹配时不能判为零次。
        return None if any(e.get("endpoint") == ep and _event_epoch(e) >= start for e in rows) else 0
    # 收旧炉不抵点火。加速锻造看完成数量，普通锻造看实际开炉。
    seen = set()
    count = 0
    pending = {}
    for event in rows:
        ep = event.get("endpoint")
        if ep not in ("/forge/start", "/forge/startmultiple", "/forge/fastmultiple"):
            continue
        if event.get("direction") == "C->S":
            if ep in pending:
                return None
            pending[ep] = event.get("payload")
            continue
        body = successful_body(event)
        ts = _event_epoch(event)
        pending.pop(ep, None)
        if ts < start:
            continue
        if not body:
            return None
        if ep == "/forge/start":
            n = 1 if single_forge_slot(body) else None
        elif ep == "/forge/fastmultiple":
            n = body.get("finish_count")
        else:
            slots = body.get("multiple")
            n = len(slots) if isinstance(slots, list) else None
        if str(n) not in ("1", "10") or (ts, ep) in seen:
            return None
        seen.add((ts, ep))
        count += int(n)
    return None if pending else count


def _earlier(events, rows, start, login, approved):
    """游戏可能保留前一次登录，也可能只剩本次。以收据键合并两种来源。"""
    from touken.daily_scope import day_key
    from touken.sword_receipts import build_receipts
    from .daily_history import previous
    if not login or login <= start or not rows:
        return [], False
    scope = day_key(successful_body(rows[0]), start)
    if not scope:
        return [], False
    saved, same = previous(scope, start, login, approved)
    unique = {p["receipt_key"]: (ts, k, p) for ts, k, p in saved}
    prefix = events[:next(i for i, e in enumerate(events) if e is rows[0])]
    if any(e.get("endpoint") == "/login/start" for e in prefix):
        for r in build_receipts(prefix):
            p, ts = r["payload"], r["ts"]
            if p.get("daily_scope") == scope and start <= ts < login:
                unique[p["receipt_key"]] = (ts, r["event_type"], p)
                if ts == approved and r["event_type"] == "secretary.observed":
                    same = True
    return list(unique.values()), same


def _mission_floor(rows, kind, start):
    """国服日常单锻三档与刀解。只提高已完成下限，不凭缺行或零值批准消耗。"""
    from touken.event_points import _parse_server_time
    goals = {"forge": (("30201", 3), ("30200", 2), ("30199", 1)),
             "dismantle": (("30202", 1),)}
    for e in reversed(rows):
        if e.get("endpoint") != "/mission/index" or _event_epoch(e) < start:
            continue
        missions = (successful_body(e) or {}).get("mission")
        if not isinstance(missions, dict):
            continue
        for key, count in goals.get(kind, ()):
            row = missions.get(key)
            if not isinstance(row, dict) or str(row.get("mission_id")) != key:
                continue
            created = _parse_server_time(row.get("created_at"))
            if (created and start <= created <= _event_epoch(e)
                    and str(row.get("status")) in ("2", "3") and str(row.get("value")) == str(count)):
                return count
        break
    return 0


def _task_progress(agent, kind, day, login):
    """仅在同一轮、同一登录内复用；每项读一次后即失效。"""
    from touken.flows.daily_task_check import inspect_daily
    if agent is None:
        return None
    cache = getattr(agent, "_delegate_daily_check", None)
    if not isinstance(cache, tuple) or cache[:2] != (day, login):
        cache = day, login, inspect_daily(agent)
        agent._delegate_daily_check = cache
    return cache[2].pop(kind, None)


def _free_budget(rows, kind, start, window):
    """现有免费票只限制本次出阵上限，不反推已打次数。"""
    from touken.event_points import _parse_server_time
    for e in reversed(rows):
        if e.get("endpoint") != "/sally" or _event_epoch(e) < start:
            continue
        body = successful_body(e)
        if not body:
            continue
        if kind == "yosari":
            pp = body.get("parallel_past")
            items = pp.get("tegata_item") if isinstance(pp, dict) else None
            item = items.get("6005") if isinstance(items, dict) else None
            if not isinstance(item, dict) or str(item.get("consumable_id")) != "6005":
                return None
            n = item.get("num")
            return int(n) if str(n) in ("0", "1", "2", "3") else None
        events = body.get("event")
        if not isinstance(events, dict):
            return None
        matches = [v for v in events.values() if isinstance(v, dict) and v.get("raid")
                   and _parse_server_time(v.get("start_at")) == window["start_at"]
                   and _parse_server_time(v.get("end_at")) == window["end_at"]]
        cost = matches[0].get("cost") if len(matches) == 1 else None
        if not isinstance(cost, dict) or str(cost.get("purchased")) != "0":
            return None
        n = cost.get("rest")
        return int(n) if str(n) in ("0", "1", "2", "3", "4", "5", "6") else None
    return None


def _practice_budget(agent, params, start, now):
    """上批胜场抵目标，本批记录与画面胜章只取较大值。"""
    from touken.game_state import practice_period
    from touken.sword_receipts import _daily_actions

    events = available_events(getattr(agent, "device", None))
    rows, login, _ = _session(events, start, now, "practice")
    earlier, _ = _earlier(events, rows, start, login, None)
    times = {ts for ts, kind, p in earlier
             if kind == "daily.observed" and p.get("action") == "practice"}
    times.update(ts for ts, _, p in _daily_actions(rows)
                 if start <= ts <= now and p["action"] == "practice")
    target = int(getattr(agent, "config", {}).get("practice", {}).get("max_wins", 3))
    if len(times) >= target:
        return None, f"✓ 今日演练已确认 {len(times)} 胜，跳过"
    if "practice_pool" in params:
        # 暂停后排班可能已变，只缩小本次预览允许的范围。
        from .scheduler import managed_teams
        pool = sorted(set(params["practice_pool"]) - managed_teams())
        if not pool:
            return None, "⚠ 没有空闲队，跳过演练"
        params = {**params, "practice_pool": pool}
    current = sum(practice_period(ts) == practice_period(now) for ts in times)
    remaining = target - len(times)
    return {**params, "_practice_budget": (current + remaining, current)}, (
        f"今日已确认 {len(times)} 胜，还差 {remaining} 胜，进场再核对胜章")


def adjust(agent, kind, params, limits, *, now=None):
    """返回实际参数和说明。None 表示跳过，⚠ 让整份成绩单标为部分完成。"""
    from . import delegation, scheduled_gameplay
    now = time.time() if now is None else now
    start = day_start(now)
    event = limits.get("event")
    if event and kind == event[0]:
        if tuple(event) != delegation.current_event():
            return None, "⚠ 活动已结束或换期，保留其他安排"
    if kind == "practice":
        if limits["day"] != start:
            return None, "⚠ 已过换日时间，未沿用昨天的目标"
        return _practice_budget(agent, params, start, now)
    if kind not in CONSUMING | {"yosari", "hyakki", "hanafuda"}:
        return params, ""
    if kind in ("hyakki", "hanafuda") and (not limits.get("target") or limits.get("extra", 0) >= limits["target"]):
        return params, ""
    extra = limits.get("extra", 0) if kind in ("hyakki", "hanafuda") else 0
    def uncertain(reason):
        if extra:
            return {**params, "runs": min(extra, params["runs"])}, f"{reason}，只执行本次指定次数"
        return None, f"⚠ {reason}，未追加消耗"
    if start != limits["day"]:
        return None, "⚠ 已过换日时间，未沿用昨天的目标"
    events = available_events(getattr(agent, "device", None))
    rows, login, complete = _session(events, start, now, kind)
    if not rows:
        return uncertain("暂时读不到游戏记录")
    earlier, same = _earlier(events, rows, start, login, limits.get("login"))
    if kind in CONSUMING:
        from .daily_chores import _facts
        target = forge_target(params) if kind == "forge" else 1
        done = _spent(rows, kind, start)
        if done is None or not target:
            return None, "⚠ 操作结果不明确，未追加消耗"
        prior = _facts(earlier, start)[0]["started" if kind == "forge" else kind]
        floor = _mission_floor(rows, kind, start)
        needs_check = floor > done + prior
        done = max(done + prior, floor)
        if done >= target:
            return None, f"✓ 今日已完成 {done}，跳过"
        recorded = limits.get("recorded", {}).get(kind, 0)
        if needs_check or prior or not complete or done < recorded:
            # 任务只显示普通锻刀前三次，不能据此批准十连或扩大目标。
            if kind == "forge" and (target > 3 or params.get("forge_limited") == "true"):
                return None, "⚠ 日常任务无法核对额外锻刀，未追加消耗"
            checked = _task_progress(agent, kind, start, login)
            if checked is None or checked < max(done, recorded):
                return None, "⚠ 日常任务缺口未确认，未追加消耗"
            if checked >= target:
                return None, "✓ 日常任务已达标，跳过"
            if not checked:
                return params, "已核对日常任务，尚未完成"
            done = checked
        if done:
            if params.get("forge_limited") == "true":
                return None, "⚠ 已有点火记录，不自动补十连"
            return {**params, "times": target - done}, f"今日已点火 {done} 振，只补 {target - done} 振"
        return params, ""
    window = None
    if kind == "yosari":
        from touken.training_history import observations
        target = 3
        node = "1-" + str(params.get("map_no", 1))
        rounds = {p["started"] for ts, p in observations(rows)
                  if start <= ts and p["completed"] and p["node"] == node}
        rounds.update(p["started"] for _, k, p in earlier if k == "training.yosari"
                      and p.get("completed") is True and p.get("node") == node
                      and isinstance(p.get("started"), (int, float)))
        done = len(rounds)
    else:
        from touken.sword_receipts import _hyakki_rounds, hanafuda_rounds
        target = limits["target"]
        window = scheduled_gameplay.event_window(kind, *delegation._event_sources(), now)
        if not window or window["event_key"] != event[1]:
            return None, "⚠ 活动期次未确认"
        if limits.get("login") and limits["login"] != login and not same:
            return None, "⚠ 登录记录已变化，未沿用之前的进度"
        def matches(ts, p):
            if not isinstance(p.get("started"), (int, float)):
                return False
            if kind == "hanafuda":
                return window["start_at"] <= p["started"] <= ts < (window.get("end_at") or now + 1)
            return p.get("period_start") == window["start_at"] and p.get("period_end") == window["end_at"]
        settled = hanafuda_rounds if kind == "hanafuda" else _hyakki_rounds
        rounds = {p["started"] for ts, p in settled(rows) if ts >= start and matches(ts, p)}
        rounds.update(p["started"] for ts, k, p in earlier if k == kind + ".settled" and matches(ts, p))
        done = len(rounds)
    if done < limits.get("recorded", {}).get(kind, 0):
        return uncertain("无法复核预览中的圈数")
    if done >= target and not extra:
        return None, f"✓ 今日已完成 {done} 圈，跳过"
    if not done and not complete and kind == "hanafuda":
        if params.get("use_koban_refill"):
            return uncertain("今日花札圈数未确认")
        return params, "未见今日结算，只用现有令牌，不补票"
    if not done and not complete:
        tickets = _free_budget(rows, kind, start, window)
        if not tickets:
            return uncertain("未确认有可用的免费票")
        runs = min(int(params["runs"]), tickets, target)
        return {**params, "runs": runs, "auto_refill": False}, f"今日圈数不明，按现有免费票最多打 {runs} 圈，不补票"
    # 手动接管和全天记录可能指向同一圈，取两个剩余上限的交集。
    runs = min(int(params["runs"]), max(extra, target - done))
    return {**params, "runs": runs}, f"今日已确认 {done} 圈，本次最多 {runs} 圈"
