"""K20 委托结束结果汇总：build_run_summary 的分类、聚合与兜底。"""
import json
import os

import pytest

from touken.run_summary import build_run_summary
from touken.runtime_paths import STATE_DIR


@pytest.fixture
def store(tmp_path, monkeypatch):
    from touken.telemetry import TelemetryStore
    s = TelemetryStore(tmp_path / "telemetry.db")
    monkeypatch.setattr("touken.telemetry.get_telemetry_store", lambda: s)
    return s


def _add_change(store, run_id, resource, before, after, source_event_id=None):
    payload = {"resource": resource, "before": before, "after": after}
    if source_event_id is not None:
        payload["source_event_id"] = source_event_id
    return store._conn().execute(
        "INSERT INTO events(ts, run_id, script, event_type, payload) "
        "VALUES (?, ?, 'test', 'resource.change', ?)",
        (1000.0, run_id, json.dumps(payload, ensure_ascii=False)),
    ).lastrowid


def test_report_classification_only(store, monkeypatch):
    monkeypatch.delenv("MAAMARU_RUN_ID", raising=False)
    report = [("日课", "✓ 完成"), ("领任务奖励", "✗ 未确认领取结果"),
              ("手入", "⚠ 位置不足"), ("刷花", "⏭ 跳过（队伍未恢复）")]
    summary = build_run_summary(report)
    assert [u["name"] for u in summary["unfinished"]] == ["领任务奖励", "手入"]
    assert [s["name"] for s in summary["skipped"]] == ["刷花"]
    assert summary["run_id"] is None
    assert summary["income"] == [] and summary["cost"] == []
    assert summary["formation_return"] == {"status": "none"}


def test_income_cost_aggregation_with_dedup(store):
    old = _add_change(store, "run-1", "小判", 1000, 1600)
    _add_change(store, "run-1", "小判", 1000, 1600, source_event_id=old)  # 双写，遮蔽旧的
    _add_change(store, "run-1", "加速符·极", 30, 28)
    _add_change(store, "run-1", "木炭", None, None)  # 非数字，跳过
    _add_change(store, "run-2", "小判", 0, 9999)  # 别的 run，不混进来
    summary = build_run_summary([], run_id="run-1")
    assert summary["income"] == [{"resource": "小判", "delta": 600}]
    assert summary["cost"] == [{"resource": "加速符·极", "delta": -2}]


def test_formation_return_states(store, monkeypatch):
    conn = store._conn()
    conn.execute(
        "INSERT INTO events(ts, run_id, script, event_type, payload) VALUES "
        "(?, ?, 'test', 'formation.decision', ?)",
        (1000.0, "run-1", json.dumps(
            {"status": "restored", "team": 2, "mode": "活动", "reason": "原阵容已核对"},
            ensure_ascii=False)))
    summary = build_run_summary([], run_id="run-1")
    assert summary["formation_return"]["status"] == "restored"
    assert summary["formation_return"]["team"] == 2

    # 本 run 没借队，但历史 pending 还在 → 提醒归还
    pending_path = STATE_DIR / "auto_activity_restore.json"
    pending_path.parent.mkdir(parents=True, exist_ok=True)
    pending_path.write_text(json.dumps(
        {"status": "pending", "team": 3, "mode": "异去"}, ensure_ascii=False),
        encoding="utf-8")
    summary = build_run_summary([], run_id="run-2")
    assert summary["formation_return"]["status"] == "pending"
    assert summary["formation_return"]["team"] == 3

    pending_path.unlink()
    summary = build_run_summary([], run_id="run-2")
    assert summary["formation_return"] == {"status": "none"}


def test_telemetry_failure_never_breaks_report(monkeypatch):
    monkeypatch.setenv("MAAMARU_RUN_ID", "run-x")
    monkeypatch.setattr("touken.telemetry.get_telemetry_store",
                        lambda: (_ for _ in ()).throw(RuntimeError("库炸了")))
    summary = build_run_summary([("日课", "✓")])
    assert summary["run_id"] == "run-x"
    assert summary["income"] == [] and summary["formation_return"] == {"status": "none"}
