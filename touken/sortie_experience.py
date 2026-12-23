"""普通合战场的单圈经验账。仅比较同一振的累计值，缺资料不估算。"""
import json
import logging
import time

from . import game_state, sortie_cost, sword_db, youzu_log

LOG = logging.getLogger(__name__)


def roster(slots, pool):
    result = {}
    for slot, member in slots.items():
        sid = member.get("serial_id") if isinstance(member, dict) else member
        if sid in (None, "", 0, "0"):
            continue
        key = str(sid)
        row = pool.get(key)
        if not row or str(row.get("serial_id", key)) != key or key in result:
            return None
        values = [str(row.get(k)) for k in ("sword_id", "level", "exp")]
        if not all(v.isdecimal() for v in values):
            return None
        sword, level, exp = map(int, values)
        if not level or not sword or not key.isdecimal():
            return None
        result[key] = dict(slot=int(slot), sword_id=sword, level=level, exp=exp,
                           hp=youzu_log._int(row.get("hp"), -1), max_hp=youzu_log._int(row.get("hp_max")),
                           fatigue=youzu_log._int(row.get("fatigue"), None),
                           gear=sortie_cost.snapshot(row))
    return result or None


def delta(before, after):
    if not before or not after or before.keys() != after.keys():
        return None
    gains = []
    for sid, old in sorted(before.items(), key=lambda item: item[1]["slot"]):
        new = after[sid]
        gain = new["exp"] - old["exp"]
        if (old["sword_id"] != new["sword_id"] or new["level"] < old["level"]
                or gain < 0 or (not gain and new["level"] > old["level"])):
            return None
        found = sword_db.find_game_sword(old["sword_id"])
        name = (found[1].get("name_zh") or found[1].get("name")) if found else None
        fatigue_from, fatigue_to = old.get("fatigue"), new.get("fatigue")
        fatigue_delta = (fatigue_to - fatigue_from
                         if isinstance(fatigue_from, int) and isinstance(fatigue_to, int)
                         else None)
        gains.append(dict(serial_id=sid, sword_id=old["sword_id"], slot=old["slot"],
                          name=name or f'{old["slot"]}位', level_from=old["level"], level_to=new["level"],
                          gain=gain, effective=gain if old["level"] < 99 else 0,
                          fatigue_from=fatigue_from, fatigue_to=fatigue_to,
                          fatigue_delta=fatigue_delta,
                          **sortie_cost.losses(old, new, found)))
    return dict(members=gains, effective=sum(m["effective"] for m in gains))


def summary(result):
    parts = []
    for m in result["members"]:
        if m["level_from"] >= 99:
            continue
        up = f'（升到{m["level_to"]}级）' if m["level_to"] > m["level_from"] else ""
        parts.append(f'{m["slot"]}位{m["name"]} +{m["gain"]:,}{up}')
    gains = "、".join(parts) or "出发时已全员满级"
    return f'本圈有效经验 +{result["effective"]:,} · {gains}。全队{sortie_cost.describe(result["members"])}'


def cn_delta(events, team, start, end):
    # 用本圈首战以前的最近队伍与最后一场结算配对。不能将上圈末战归到本圈。
    battles = []
    for i, event in enumerate(events):
        if event.get("endpoint") != "/battle/battle" or not game_state.successful_body(event):
            continue
        at = youzu_log._event_epoch(event)
        if at and start <= at <= end + 1:
            battles.append(i)
    if not battles:
        return None
    previous = events[:battles[0]]
    facts = game_state.sword_facts(previous)
    last_battle = facts["battle_index"]
    slots = facts["parties"].get(str(team), {})
    before = roster(slots, facts["swords"])
    if not before:
        return None
    for sid in before:
        observed = facts["field_times"][sid].get("exp", 0)
        if (not start - game_state.FACT_MAX_AGE <= observed <= start + 1
                or facts["field_indices"][sid].get("exp", -1) <= last_battle):
            return None
    prior = before
    for index in battles:
        rows = events[index]["payload"].get("result", {}).get("player", {}).get("party", {}).get("slot")
        if not rows:
            return None
        pool = {str(r["serial_id"]): r for r in rows.values() if r.get("serial_id")}
        after = roster(rows, pool)
        if not after or after.keys() != before.keys():
            return None
        for key, current in after.items():
            if current["sword_id"] != before[key]["sword_id"]:
                return None
            award = pool[key].get("get_exp")
            if award is not None and youzu_log._int(award, -1) != current["exp"] - prior[key]["exp"]:
                return None
        prior = after
    return delta(before, after)


def record_cn(host, team, chapter, map_no, start, retreat, prepared_at=None):
    from .selection_identity import client_events
    if not getattr(getattr(host, "device", None), "adb_path", None):
        return None
    try:
        end = time.time()
        result = cn_delta(client_events(host.device), team, start, end)
        if result:
            host.record_event("sortie.experience", server="cn", chapter=chapter, map_no=map_no,
                              team_no=team, retreat_before_boss=retreat,
                              seconds=round(end-start, 2),
                              prep_seconds=round(start-prepared_at, 2) if prepared_at and prepared_at <= start else None,
                              **result)
            return summary(result)
    except Exception:
        LOG.debug("本圈经验资料不完整", exc_info=True)
    return "本圈经验未同步完整，暂不计入收益"


def jp_roster(payload, team):
    from .jp_party import _sword_map
    slots = (payload.get("party", {}).get(str(team)) or {}).get("slot", {})
    return roster(slots, _sword_map(payload))


def jp_finish(nav, payload, team, chapter, map_no, retreat):
    # 日服最后一圈也等正常的队伍同步，不为记账额外切画面。
    try:
        before = jp_roster(payload, team)
        if before:
            prepared_at = getattr(nav, "_xp_prepared_at", None)
            nav._xp_pending = nav.record_event("sortie.experience_pending", server="jp", team_no=team, chapter=chapter,
                             map_no=map_no, before=before, retreat_before_boss=retreat,
                             prep_seconds=round(nav._last_departure_at-prepared_at, 2) if prepared_at else None,
                             seconds=round(time.time()-nav._last_departure_at, 2))
            if nav._xp_pending:
                nav.log("本圈经验待下一次队伍同步")
    except Exception:
        LOG.debug("日服出阵经验资料不完整", exc_info=True)

def settle_jp(store, ts, payload):
    """只允许首次新鲜队伍同步结清上一圈，过期或换队不再追认。"""
    try:
        db = store._conn()
        last = db.execute(
            "SELECT id,ts,payload,run_id,script,event_type FROM events WHERE ts>=? "
            "AND event_type IN ('sortie.experience_pending','sortie.experience','sortie.experience_unknown') "
            "ORDER BY id DESC LIMIT 1", (ts - 180,)).fetchone()
        if not last or last[5] != "sortie.experience_pending" or ts <= last[1]:
            return
        meta = json.loads(last[2])
        before = meta.pop("before")
        after = jp_roster(payload, meta["team_no"])
        gains = delta(before, after)
        event = "sortie.experience" if gains else "sortie.experience_unknown"
        data = dict(meta, pending=last[0], **(gains or {}))
        db.execute("INSERT INTO events(ts,run_id,script,event_type,payload) SELECT ?,?,?,?,? "
                   "WHERE NOT EXISTS (SELECT 1 FROM events WHERE id>? AND event_type IN "
                   "('sortie.experience_pending','sortie.experience','sortie.experience_unknown'))",
                   (ts, last[3], last[4], event, json.dumps(data, ensure_ascii=False), last[0]))
        db.commit()
    except Exception:
        LOG.debug("日服经验暂未结算", exc_info=True)


def jp_refresh(nav, latest):
    pending = getattr(nav, "_xp_pending", None)
    if not pending or not latest:
        return
    try:
        from .telemetry import get_jp_telemetry_store
        store = get_jp_telemetry_store()
        settle_jp(store, latest[0], latest[1])
        events = store.recent_events(1, event_type="sortie.experience")
        if events and events[0]["payload"].get("pending") == pending:
            nav.log("上一圈结算 · " + summary(events[0]["payload"]).removeprefix("本圈"))
    except Exception:
        LOG.debug("日服经验未读到", exc_info=True)
    nav._xp_pending = None


def history(store, order, chapter, map_no, retreat, targets):
    """只比较同一路线和同一批实例。轮换队长允许变更站位。"""
    wanted = {str(i) for i in order if i}
    focus = set(map(str, targets)) or wanted
    if not wanted or not focus <= wanted:
        return None
    samples = []
    for event in store.recent_events(300, event_type="sortie.experience"):
        p = event["payload"]
        if (p["chapter"], p["map_no"], p["retreat_before_boss"]) != (chapter, map_no, retreat):
            continue
        if {m["serial_id"] for m in p["members"]} != wanted or p["seconds"] <= 0:
            continue
        samples.append(p)
        if len(samples) >= 20:
            break
    if samples:
        # 只合计口径一致的圈，老记录仍可单独展示出阵效率。
        timed = [p for p in samples if p.get("prep_seconds") is not None and p["prep_seconds"] >= 0]
        selected = timed or samples
        runs = len(selected)
        members = [m for p in selected for m in p["members"]]
        gain = sum(m["effective"] for m in members if m["serial_id"] in focus)
        seconds = sum(p["seconds"] for p in selected)
        label = "点名刀" if targets else "全队"
        if timed:
            prep = sum(p["prep_seconds"] for p in timed)
            seconds += prep
            timing = f"含整备 {round(prep)} 秒"
        else:
            timing = "旧记录缺整备耗时，按出阵时间"
        return (f"同阵容同路线最近 {runs} 圈，{label}有效经验 +{gain:,}，"
                f"{timing}，折合每小时约 {round(3600 * gain / seconds):,}。"
                f"全队{sortie_cost.describe(members)}。")


def preview(params, retreat):
    from . import game_sword_archive, telemetry
    try:
        party = params.get("training_party") or {}
        order = party.get("after")
        if not order:
            state = game_sword_archive.read_archive(None) or {}
            team = (state.get("formation") or {}).get("teams", {}).get(str(params["team_no"])) or {}
            order = (team.get("slots") or {}).values()
        return history(telemetry.get_telemetry_store(), order, params["chapter"], params["map_no"],
                       retreat, party.get("targets") or [])
    except Exception:
        LOG.debug("练级历史暂不可用", exc_info=True)
        return None
