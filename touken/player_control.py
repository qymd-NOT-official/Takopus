"""Player control survives a panel restart. Only an explicit handback releases it."""
from .runtime_paths import STATE_DIR

PATH = STATE_DIR / "player_control.json"


def held():
    try:
        return PATH.read_text(encoding="utf-8").strip() != "false"
    except FileNotFoundError:
        return False
    except (OSError, UnicodeError):
        return True


def set_held(value):
    PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp = PATH.with_suffix(".tmp")
    tmp.write_text("true" if value else "false", encoding="utf-8")
    tmp.replace(PATH)


def manual_rounds(agent, kind, params, resume):
    """Only count confirmed results from the player's window for this map."""
    since = resume.get("manual_at")
    if not since or not resume.get("remaining_runs") or held():
        return 0
    daily = kind in {"daily_sortie", "daily"}
    if daily:
        kind = params.get("sortie_mode")
    if kind not in {"yosari", "osaka", "sortie"} or (daily and kind == "sortie"):
        return 0
    from .game_state import available_events
    from .training_history import observations
    try:
        until = PATH.stat().st_mtime
        events = available_events(getattr(agent, "device", None))
        if kind == "sortie":
            completed = _training_rounds(events, since, until, params)
        elif kind == "yosari":
            node = "1-" + str(params.get("yosari_map_no" if daily else "map_no", 1))
            completed = {(r["started"], r["team"]) for ts, r in observations(events)
                         if r["completed"] and r["node"] == node and since < r["started"] <= ts <= until}
        else:
            prefix = "osaka_" if daily else ""
            selected = params.get(prefix + "select_floor") in (True, "true", "1", "on", "yes")
            floor = int(params.get(prefix + "target_floor", 81)) if selected else None
            completed = _osaka_victories(events, since, until, floor)
        return min(len(completed), resume["remaining_runs"])
    except (OSError, TypeError, ValueError, AttributeError, OverflowError):
        return 0


def _osaka_victories(events, since, until, floor):
    import re
    from .game_state import successful_body
    from .youzu_log import _event_epoch
    completed = set()
    for event in events:
        if event.get("endpoint") != "/battle/battle":
            continue
        body = successful_body(event)
        if not body or (body.get("koban") or {}).get("is_boss_defeat") is not True:
            continue
        ts = _event_epoch(event)
        if not ts or not since < ts <= until:
            continue
        # A reward alone proves a clear but cannot identify a specific floor.
        if floor is not None:
            name = (body.get("enemy") or {}).get("name", "")
            match = re.search(r"地下\s*([0-9]{1,2})\s*[层階]", name)
            if not match or int(match[1]) != floor:
                continue
        completed.add(ts)
    return completed


def _training_rounds(events, since, until, params):
    """一趟合战场只记一次。撤退打法要看到战斗结算后确实回本丸。"""
    from .game_state import successful_body
    from .youzu_log import _event_epoch

    expected = (str(params.get("chapter", 1)), str(params.get("map_no", 1)), str(params.get("team_no", 3)))
    targets = set((params.get("training_party") or {}).get("targets", ()))
    retreat = params.get("retreat_before_boss") in (True, "true", "1", "on", "yes")
    completed = set()
    pending = started = settled = None
    for event in events:
        ep = event.get("endpoint") or ""
        ts = _event_epoch(event)
        if ep in ("/login/start", "/sally/sally", "/sally/eventsally", "/sally/parallelpastsally"):
            req, pending = pending, None
            started = settled = None
            if ep != "/sally/sally" or not ts or not since < ts <= until:
                continue
            if event.get("direction") == "C->S":
                row = event.get("payload") or {}
                if tuple(str(row.get(k)) for k in ("episode_id", "field_id", "party_no")) == expected:
                    pending = ts
            elif req and req <= ts and successful_body(event):
                started = ts
            continue
        if not started or not ts or not started <= ts <= until or event.get("direction") != "S->C":
            continue
        body = successful_body(event)
        if ep == "/battle/battle":
            party = (((body or {}).get("result") or {}).get("player") or {}).get("party") or {}
            ids = {str(m["serial_id"]) for m in (party.get("slot") or {}).values()
                   if isinstance(m, dict) and m.get("serial_id") not in (None, "", 0, "0")}
            if str(party.get("party_no")) != expected[2] or not ids or not targets <= ids:
                started = None
                continue
            settled = ts
            if (body.get("finish") or {}).get("is_finish") is True:
                completed.add(started)
                started = None
        elif ep in ("/home", "/sally/return"):
            if retreat and settled and settled <= ts and body:
                completed.add(started)
            started = None
    return completed
