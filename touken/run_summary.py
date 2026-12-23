"""委托结束结果汇总（K20）：按 run_id 聚合一次委托的实际消耗、收益、未完成原因、借队归还情况。

数据来源：
- 收支：telemetry events 表里的 resource.change（带 before/after 数字的才计，
  与账房口径一致；被 source_event_id 双写遮蔽的旧事件跳过）。
- 未完成/跳过：成绩单 report 行（✗/⚠ 为未完成，⏭ 为跳过）。
- 借队归还：本 run 最后一条 formation.decision 事件；本 run 没借队时
  再看 auto_activity_restore.json 是否有历史 pending。

任何一步查不到都不许拖垮成绩单：查询失败只让对应段落缺席。
"""
from __future__ import annotations

import json
import os

from touken.runtime_paths import STATE_DIR

_RESTORE_PENDING = STATE_DIR / "auto_activity_restore.json"


def _collect_resource_changes(conn, run_id: str) -> tuple[list[dict], list[dict]]:
    rows = conn.execute(
        "SELECT id, payload FROM events WHERE run_id = ? AND event_type = 'resource.change'",
        (run_id,),
    ).fetchall()
    shadowed = set()
    parsed = []
    for row in rows:
        try:
            payload = json.loads(row["payload"] or "{}")
        except (ValueError, TypeError):
            continue
        source_event_id = payload.get("source_event_id")
        if isinstance(source_event_id, (int, float)):
            shadowed.add(int(source_event_id))
        parsed.append((row["id"], payload))
    totals: dict[str, float] = {}
    for event_id, payload in parsed:
        if event_id in shadowed:
            continue
        before, after = payload.get("before"), payload.get("after")
        if not isinstance(before, (int, float)) or not isinstance(after, (int, float)):
            continue
        name = payload.get("resource")
        if not name:
            continue
        totals[name] = totals.get(name, 0) + (after - before)
    income = [{"resource": n, "delta": d} for n, d in sorted(totals.items()) if d > 0]
    cost = [{"resource": n, "delta": d} for n, d in sorted(totals.items()) if d < 0]
    return income, cost


def _formation_return(conn, run_id: str) -> dict:
    row = conn.execute(
        "SELECT payload FROM events WHERE run_id = ? AND event_type = 'formation.decision' "
        "ORDER BY id DESC LIMIT 1",
        (run_id,),
    ).fetchone()
    if row is not None:
        try:
            payload = json.loads(row["payload"] or "{}")
        except (ValueError, TypeError):
            payload = {}
        return {
            "status": payload.get("status") or "unknown",
            "team": payload.get("team"),
            "mode": payload.get("mode"),
            "reason": payload.get("reason"),
        }
    try:
        record = json.loads(_RESTORE_PENDING.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        record = None
    if isinstance(record, dict) and record.get("status") == "pending":
        return {
            "status": "pending",
            "team": record.get("team"),
            "mode": record.get("mode"),
            "reason": "历史借队尚未归还（非本run产生）",
        }
    return {"status": "none"}


def build_run_summary(report: list[tuple[str, str]],
                      run_id: str | None = None) -> dict:
    """汇总一次委托。report 是 [(label, status)]；run_id 缺省读 MAAMARU_RUN_ID。"""
    if run_id is None:
        run_id = os.environ.get("MAAMARU_RUN_ID") or None
    def _head(s):
        return str(s).lstrip()[:1]

    unfinished = [{"name": n, "status": s} for n, s in report
                  if str(s).strip() and _head(s) not in ("✓", "⏭")]
    skipped = [{"name": n, "status": s} for n, s in report
               if _head(s) == "⏭"]
    summary: dict = {
        "run_id": run_id,
        "unfinished": unfinished,
        "skipped": skipped,
        "income": [],
        "cost": [],
        "formation_return": {"status": "none"},
    }
    if not run_id:
        return summary
    try:
        from touken.telemetry import get_telemetry_store
        conn = get_telemetry_store()._conn()
        summary["income"], summary["cost"] = _collect_resource_changes(conn, run_id)
        summary["formation_return"] = _formation_return(conn, run_id)
    except Exception:
        pass
    return summary
