"""委托只读同一本丸、同一游戏日的已确认记录。旧记录缺少归属时不跨登录补算。"""
from contextlib import closing
import json
import sqlite3

from touken.runtime_paths import LOG_DIR


def login_scope(db, start, now, login=None):
    row = db.execute(
        "SELECT ts,payload FROM events WHERE event_type='secretary.observed' "
        "AND ts BETWEEN ? AND ? ORDER BY ts DESC LIMIT 1",
        (start, login if login else now)).fetchone()
    if not row or (login and row[0] != login):
        return None, None
    try:
        data = json.loads(row[1])
    except (ValueError, TypeError):
        return row[0], None
    return row[0], data.get("daily_scope") if isinstance(data, dict) else None


def in_preview(ts, payload, login, scope):
    # 无归属的旧记录和脚本结果只能参考本次登录以后的。
    if not login:
        return True
    tag = payload.get("daily_scope")
    return tag == scope if tag and scope else ts >= login


def previous(scope, start, login, approved_login):
    if not scope or not login:
        return [], False
    try:
        path = LOG_DIR / "telemetry.db"
        with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=.05)) as db:
            same = bool(approved_login and login_scope(db, start, login, approved_login)[1] == scope)
            rows = db.execute(
                "SELECT ts,event_type,payload FROM events WHERE ts>=? AND ts<? "
                "AND event_type IN ('training.yosari','hyakki.settled','hanafuda.settled','daily.observed',"
                "'forge.started','forge.collected')", (start, login))
            result = []
            for ts, kind, raw in rows:
                p = json.loads(raw)
                if isinstance(p, dict) and p.get("daily_scope") == scope and p.get("receipt_key"):
                    result.append((ts, kind, p))
            return result, same
    except (sqlite3.Error, ValueError, TypeError):
        return [], False
