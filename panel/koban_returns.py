"""国服小判远征的归来断点。只跟随本次实际出发的队伍。"""
import time

from touken import player_control
from touken.flow_control import FlowAborted
from . import scheduler, workflow, workflow_waits
from .task_parameters import expedition_routes

ID = "builtin-koban-return"
NAME = "秘宝小判远征"
MAX_RECHECKS = 2


class _PlayerHeld(Exception):
    pass


def _home(events, team, now, since):
    """优先看本趟到期后的最新队况。新派遣可以推翻更早的待命。"""
    from touken import game_state, youzu_log

    for event in reversed(events):
        body = game_state.successful_body(event)
        if not body:
            continue
        at = youzu_log._event_epoch(event)
        if at is None or not max(since, now - game_state.FACT_MAX_AGE) <= at <= now:
            continue
        endpoint = event.get("endpoint")
        if endpoint == "/conquest/start":
            summary = body.get("summary")
            if isinstance(summary, dict) and any(
                    isinstance(row, dict) and str(row.get("party_no")) == str(team)
                    for row in summary.values()):
                return False
        if endpoint == "/conquest/complete" and str(body.get("party_no")) == str(team):
            return True
        parties = body.get("party")
        row = parties.get(str(team)) if isinstance(parties, dict) else None
        if isinstance(row, dict) and row.get("status") is not None:
            return str(row["status"]) == "1" and row.get("finished_at") is None
    return None


class _Review:
    def __init__(self, ready, records):
        self.items = {item["team"]: item for item in ready}
        self.records = records
        self.already_collected = all("retries" in item for item in ready)
        self.unknown = set()
        self.away = set()

    def filter(self, routes, events, now, result):
        allowed = []
        for route in routes:
            team = route["team_no"]
            item = self.items[team]
            home = _home(events, team, now, item["due"] - 5)
            if home is False:
                self.away.add(team)
            elif result is None:
                self.unknown.add(team)
            elif result["departures"].get(team) == item["code"]:
                if home is None and ("retries" in item or not self.records.get(str(team))):
                    self.unknown.add(team)
                else:
                    allowed.append(route)
        return allowed


def departures(routes, before, counts, end):
    """记录由共用派遣流程确认并写入。旧记录或同队另一次派遣不算；过线末趟仍收录只收。"""
    records = scheduler.expedition_records()
    pending = []
    for route in routes:
        team = route["team_no"]
        row = records.get(str(team)) or {}
        if row == before.get(str(team)) or row.get("map_code") != route["map_code"]:
            continue
        try:
            stamp = row["dispatched_at"]
            started = time.mktime(time.strptime(stamp, "%Y-%m-%d %H:%M:%S"))
            minutes = int(row["duration_min"])
        except (ValueError, KeyError, TypeError, OverflowError):
            continue
        due = started + minutes * 60 + 5
        if minutes > 0:
            pending.append(dict(team=team, code=route["map_code"], stamp=stamp,
                                due=due, left=0 if due >= end else counts[team]))
    return pending


def wait(goal, pending, *, partial=None):
    # 只有真正在途的队伍才能唤醒委托。已收取的队伍不出现在归来时间表。
    deferred = [r for r in pending if "retries" in r]
    pending = [r for r in pending if "retries" not in r]
    if not pending:
        if deferred:
            yield "[小判远征] 仍无法核对预算或队伍，本次到此收工，不另等"
        return
    wake = min(r["due"] for r in pending)
    label = time.strftime("%m/%d %H:%M", time.localtime(wake))
    yield f"[小判远征] 预计 {label} 收取，等待期间可做其他事"
    resume = dict(reason="koban", goal=goal, pending=pending)
    if deferred:
        resume["deferred"] = deferred
    if partial:
        resume["partial"] = partial
    raise workflow.WorkflowPaused(wake, resume)


def resume(config_path, params, make_agent):
    state = params["workflow_resume"]
    pending = yield from collect_due(state, lambda: make_agent(config_path), time.time())
    yield from wait(state["goal"], pending, partial=state.get("partial"))
    yield "[小判远征] 本次收派结束"


def collect_due(state, get_agent, now):
    """执行一次到期核对，返回仍待收的班次。调用方决定继续练级还是交回计时器。"""
    from .koban_outlook import dispatch_stream

    goal = state["goal"]
    if now >= goal["end"]:
        yield "[小判远征] 秘宝已结束，只收取已派出的归来奖励，不再续派"
    records = scheduler.expedition_records()
    ready, later = [], []
    for item in [*state["pending"], *state.get("deferred", ())]:
        if "retries" in item and now >= goal["end"]:
            continue
        record = records.get(str(item["team"]))
        if record and (record.get("dispatched_at") != item["stamp"] or record.get("map_code") != item["code"]):
            yield f"[小判远征] 部队{item['team']}已另行派遣，尊重新安排"
            continue
        (ready if item["due"] <= now else later).append(item)
    if not ready or player_control.held():
        return ready + later
    review = _Review(ready, records)
    agent = get_agent()
    agent.device.screenshot(force=True)
    if player_control.held():
        return ready + later
    if not agent._collect_at_home():
        if review.already_collected:
            return ready + later
        raise FlowAborted("不在本丸，已停止本次小判远征续派")
    agent.current_location = "本丸"
    values = {}
    counts = {}
    for item in ready:
        team = item["team"]
        if item["left"] > 0 and now < goal["end"]:
            values[f"enabled_{team}"] = True
            values[f"map_{team}"] = item["code"]
            counts[team] = item["left"] - 1
    reserved = {t for t in goal.get("reservations", ()) if type(t) is int}
    owned = scheduler.managed_teams() | workflow_waits.waiting_teams() | reserved
    routes = expedition_routes(values, scheduler.find_map, owned)
    if review.already_collected and not routes:
        return later
    # 末趟也走同一收取流程。复算可以少派，不能增加队伍、更改地图。
    original_collect = agent.collect_expedition_stream

    def guarded_collect(*args, **kwargs):
        if player_control.held():
            raise _PlayerHeld
        return (yield from original_collect(*args, **kwargs))

    agent.collect_expedition_stream = guarded_collect
    try:
        result = yield from dispatch_stream(agent, routes, goal, returning=True, review=review)
    except _PlayerHeld:
        return ready + later
    finally:
        agent.collect_expedition_stream = original_collect
    if not result.ok:
        raise FlowAborted("小判远征未完成，停止续派")
    for team in sorted(review.away):
        yield f"[小判远征] 部队{team}已不在待命，尊重新安排"
    for team in sorted(review.unknown):
        item = review.items[team]
        remaining = item["retries"] - 1 if "retries" in item else MAX_RECHECKS
        if remaining:
            later.append(dict(item, retries=remaining))
            yield f"[小判远征] 部队{team}暂时无法核对预算或待命状态，顺路再看，最多{remaining}次"
        else:
            yield f"[小判远征] 部队{team}已顺路核对两次，仍无法确认，不再续派"
    eligible = [r for r in routes if r["team_no"] not in review.unknown | review.away]
    later.extend(departures(eligible, records, counts, goal["end"]))
    if agent.current_location != "本丸":
        yield from agent.navigate_to_stream("本丸")
    return later
