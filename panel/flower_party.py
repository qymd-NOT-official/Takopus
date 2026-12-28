"""花札超难委托。确认单固定成员，整批出阵共用一次借还。"""
import time

from touken import event_briefing, game_sword_archive, sword_archive, telemetry
from touken.flow_control import FlowAborted
from touken.flows.report_judge import Verdict
from touken.hanafuda_review import latest_review
from touken.hanafuda_lineup import ULTRA_DIFFICULTY
from touken.battlefield import LEVELS
from touken.sword_identity import distinguishable, visible_identity
from . import activity_automation as loan, lineup_equipment, scheduler
from .event_briefing_api import _resolve_candidate, archive_to_roster

EVENT = dict(name="秘宝之里", battle="day", damage="virtual")
FIELD = dict(EVENT, battlefield=dict(difficulty=ULTRA_DIFFICULTY, place="屋外", weather="晴"))
SLOTS = "123456"


def preview(team):
    if team in scheduler.managed_teams():
        raise ValueError("这支部队有远征排班，暂不临时换人")
    state = game_sword_archive.read_archive(None) or {}
    teams = (state.get("formation") or {}).get("teams") or {}
    current = teams.get(str(team)) or {}
    slots = current.get("slots") or {}
    before = [str(slots.get(k) or "") for k in SLOTS]
    if current.get("home") is not True or not all(before) or len(set(before)) != 6:
        raise ValueError("临时编队需要原队六振都在本丸，才能按原站位归还")
    archive = sword_archive.get_sword_archive()
    if not archive.get("done"):
        raise ValueError("需要完整刀帐才能临时编队")
    review = latest_review(telemetry.get_telemetry_store(), state, team)
    roster = archive_to_roster(archive, now=time.time(), lineup=True)
    result = event_briefing.build_briefing(EVENT, roster, ultra=(team, teams), flower_review=review)
    formation = result["formation"]
    rows = formation["candidates"]
    if len(rows) != 6:
        raise ValueError(result["summary"])
    after = []
    for row in rows:
        entry, error = _resolve_candidate(row, archive["entries"])
        if error:
            raise ValueError(error)
        after.append(str(entry["serial_id"]))
    swords = state.get("swords") or {}
    ids = set(before + after)
    if len(set(after)) != 6 or any(not swords.get(k, {}).get("sword_id") for k in ids):
        raise ValueError("成员身份尚未核对齐，请同步后重试")
    if any(str(swords[k].get("protect")) != "1" for k in ids - set(before)):
        raise ValueError("临时调入的队外成员未确认锁定，先用原队或更新刀帐")
    stock = lineup_equipment.archived_equipment(state)
    _, gear, _ = lineup_equipment.preview(state, stock, FIELD, after, (), False)
    order = [f"{r['name']} {r['level']}级" for r in rows]
    note = formation["train_note"].removesuffix("套用预设只换人，空位要另补刀装。")
    return dict(team=team, before=before, after=after,
                swords={k: str(swords[k]["sword_id"]) for k in ids}), order, (
        f"{note}{gear}，只补空位。整批结束还原六人站位，新补刀装留在刀上。")


def _live_plan(body, team, expected):
    if not body or not loan._at_home(body, team):
        return None
    parties = {k: loan._lineup(body, k) for k in body["party"]}
    before = parties.get(str(team))
    after = dict(zip(SLOTS, expected["after"]))
    if (not before or any(v is None for v in parties.values())
            or [before[k] for k in SLOTS] != expected["before"]
            or len(set(after.values())) != 6 or set(after.values()) & loan._other_members(parties, team)):
        return None
    swords = body.get("sword") or {}
    archive = sword_archive.get_sword_archive()
    entries = {str(e.get("serial_id")): e for e in archive["entries"]}
    for sid in set(before.values()) | set(after.values()):
        row = swords.get(sid, {})
        if not row.get("sword_id") or str(row["sword_id"]) != expected["swords"].get(sid):
            return None
        if sid in after.values():
            entry = entries.get(sid, {})
            minimum = LEVELS[ULTRA_DIFFICULTY - 1]["kiwame"]
            if entry.get("form_status") != "kiwame" or not loan._eligible(entry, swords, set(), minimum):
                return None
            if sid not in before.values() and str(row.get("protect")) != "1":
                return None
    # 尚未换人时就检查将离队的刀能否从选择列表中认回来。
    for sid in set(before.values()) - set(after.values()):
        row = swords[sid]
        found = loan.sword_db.find_game_sword(loan._number(row["sword_id"]))
        if not found:
            return None
        target = visible_identity(row, found, parse=loan._number)
        if any(not distinguishable(target, visible_identity(other, found, parse=loan._number))
               for key, other in swords.items() if key != sid and str(other.get("sword_id")) == str(row["sword_id"])):
            return None
    return loan.lineup_plan(team, before, after, swords, archive, "花札超难",
                            "按委托确认的顺序临时编队", full_order=True)


def run(agent, params, path, expected, dispatch):
    from touken.player_control import held
    team = expected["team"]
    if (str(params.get("team_no", 3)) != str(team) or str(params.get("difficulty", 4)) != "4"
            or team in scheduler.managed_teams() or loan._pending() or held()):
        raise FlowAborted("花札委托状态已变化，未换队")
    body = yield from loan.fresh_body_stream(agent, team)
    if not body and getattr(agent, "current_location", None) != "编队":
        return Verdict(False, "⚠ 未能打开编队页，未换队、未出阵")
    if not body or not (body.get("party") or {}).get(str(team)) or not body.get("sword"):
        return Verdict(False, f"⚠ 未能核对部队{team}的最新编队，未换队、未出阵")
    plan = _live_plan(body, team, expected)
    if not plan:
        return Verdict(False, "⚠ 花札成员、状态或部队占用有变化，保留现状，未出阵")
    order = expected["after"]
    stock = body.get("equip")
    (missing, _), _, _ = lineup_equipment.preview(
        {"swords": body["sword"]}, stock.values() if isinstance(stock, dict) else (), FIELD, order, (), False)
    if missing:
        return Verdict(False, f"⚠ 有 {missing} 格刀装无法确认补齐，未换队")

    def prepared(script, host, settings, config):
        yield from lineup_equipment.prepare(host, plan, body, FIELD)
        return (yield from dispatch(host, settings, config))

    return (yield from loan.execute_lineup(agent, plan, prepared, "hanafuda", params, path))
