"""国服日课归属。只给当日结算附加可比对标记，不保存账号、区服或角色资料。"""
import hashlib
import json
from bisect import bisect_right

from .advisor import _next_game_day_reset
from .game_state import successful_body
from .youzu_log import _event_epoch


def day_key(body, start):
    if not body:
        return None
    uid, server, created = (body.get(k) for k in ("user_id", "server_id", "created_at"))
    if not (str(uid).isdecimal() and len(str(uid)) <= 24 and int(uid) > 0
            and isinstance(server, (int, str)) and server and isinstance(created, str) and created.strip()):
        return None
    fields = [int(start), str(server), str(uid), created]
    return hashlib.sha256(json.dumps(fields).encode()).hexdigest()


def mark_receipts(events, receipts):
    logins = [(ts, successful_body(e)) for e in events if e.get("endpoint") == "/login/start"
              and e.get("direction") == "S->C" and (ts := _event_epoch(e))]
    times = [ts for ts, _ in logins]
    if not times or times != sorted(times):
        return
    for receipt in receipts:
        if receipt["event_type"] not in {"secretary.observed", "training.yosari", "hyakki.settled", "hanafuda.settled",
                                         "daily.observed", "forge.started", "forge.collected"}:
            continue
        ts, payload = receipt["ts"], receipt["payload"]
        index = bisect_right(times, ts) - 1
        if index < 0 or payload.get("started", ts) < times[index]:
            continue
        key = day_key(logins[index][1], _next_game_day_reset(ts) - 86400)
        if key:
            payload["daily_scope"] = key
