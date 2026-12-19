import json
import sqlite3
from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from panel import daily_chores, daily_history, daily_progress, delegation, delegation_limits as limits
from touken.daily_scope import day_key
from touken.sword_receipts import build_receipts, write_receipts
from touken.telemetry import TelemetryStore
from test_training_history import event, sortie
from test_daily_progress import RESET, YOSARI, HYAKKI


def login(offset, uid=123456789):
    return event("/login/start", RESET+offset, user_id=uid, server_id="test_world",
                 created_at="2020-06-01 10:00:00", secretary=1)


def rounds(offset):
    rows = sortie()
    for e in rows:
        e["payload"]["now_time"] += RESET+offset
    return rows


def single(offset):
    return event("/forge/start", RESET+offset, slot_no="1", finish_count=0,
                 finished_at="2026-12-18 06:00:00")


@pytest.fixture
def ledger(tmp_path, monkeypatch):
    monkeypatch.setattr(daily_history, "LOG_DIR", tmp_path)
    store = TelemetryStore(tmp_path / "telemetry.db")
    yield store
    store._conn().close()


def run(monkeypatch, rows, kind, params, **budget):
    monkeypatch.setattr(limits, "available_events", lambda _: rows)
    return limits.adjust(SimpleNamespace(), kind, params, dict(day=RESET, **budget), now=RESET+500)


@pytest.mark.parametrize("retain_old", [True, False])
def test_manual_two_rounds_and_one_forge(ledger, monkeypatch, retain_old):
    before = [login(1), single(3), *rounds(10), *rounds(50)]
    receipts = build_receipts(before)
    assert not any(s in json.dumps(receipts) for s in ("123456789", "test_world", "2020-06-01"))
    write_receipts(ledger, receipts)
    assert not write_receipts(ledger, receipts)["written"]
    current = [login(100)]
    write_receipts(ledger, build_receipts(current))
    data = before + current if retain_old else current
    assert daily_chores.recorded(path=ledger.db_path, now=RESET+500)["forge"] == 1
    assert daily_progress.preview(YOSARI, path=ledger.db_path, now=RESET+500)[0]["confirmed"] == 2
    check = Mock(return_value={"forge": 1})
    monkeypatch.setattr("touken.flows.daily_task_check.inspect_daily", check)
    assert run(monkeypatch, data, "forge", {"times": 3})[0] == {"times": 2}
    assert run(monkeypatch, data, "yosari", {"runs": 2, "map_no": 4})[0]["runs"] == 1
    assert run(monkeypatch, data+rounds(120), "yosari", {"runs": 2, "map_no": 4})[1].startswith("✓")
    check.assert_called_once()


def test_other_honmaru_same_secretary_and_reset(ledger, monkeypatch):
    before = [login(1), single(2), *rounds(10), *rounds(50)]
    current = [login(100, 777), *rounds(120)]
    write_receipts(ledger, build_receipts(before + current))
    assert daily_chores.recorded(path=ledger.db_path, now=RESET+500)["forge"] == 0
    assert daily_progress.preview(YOSARI, path=ledger.db_path, now=RESET+500)[0]["confirmed"] == 1
    assert run(monkeypatch, before+current, "yosari", dict(runs=3, map_no=4))[0]["runs"] == 2
    body = login(1)["payload"]
    assert day_key(body, RESET) != day_key(body, RESET+86400)
    assert not day_key(dict(body, server_id=None), RESET)
    assert not daily_progress.preview(YOSARI, path=ledger.db_path, now=RESET+86401)[0]["confirmed"]


def test_relogin_hyakki_total_and_extra(ledger, monkeypatch):
    w = dict(start_at=RESET, end_at=RESET+86400, event_key="a")
    monkeypatch.setattr(delegation, "_event_sources", lambda: ({}, []))
    monkeypatch.setattr(delegation, "current_event", lambda: ("hyakki", "a"))
    monkeypatch.setattr(delegation.scheduled_gameplay, "event_window", lambda *a: w)
    before = [login(1), event("/sally", RESET+2, event={"5": dict(raid={"time": 2}, event_id=5, **w)}),
              event("/sally/raid_sally", RESET+3), event("/battle/battle", RESET+4, result={"exp": 1}),
              event("/sally/eventreturn", RESET+5)]
    write_receipts(ledger, build_receipts(before + [login(100)]))
    progress, _ = daily_progress.snapshot(HYAKKI, now=RESET+500, path=ledger.db_path, target=6, event_key="a")
    assert progress[0]["confirmed"] == 1
    budget = dict(target=6, login=RESET+1, event=["hyakki", "a"])
    assert run(monkeypatch, [login(100)], "hyakki", {"runs": 6}, **budget)[0]["runs"] == 5
    assert run(monkeypatch, [login(100, 777)], "hyakki", {"runs": 6}, **budget)[0] is None
    assert run(monkeypatch, [login(100)], "hyakki", {"runs": 2}, extra=2, **budget)[0]["runs"] == 2


def test_claimed_mission_can_only_reduce_consumption(ledger, monkeypatch):
    mission = {"30201": dict(mission_id="30201", status="3", value="3", created_at=RESET+1),
               "30202": dict(mission_id=30202, status=2, value=1, created_at=RESET+2)}
    current = [login(100), event("/mission/index", RESET+120, mission=mission)]
    monkeypatch.setattr("touken.flows.daily_task_check.inspect_daily", lambda _: {})
    for kind in ("forge", "dismantle"):
        assert run(monkeypatch, current, kind, {})[1].startswith("✓")
    mission["30201"]["created_at"] = RESET-1
    assert run(monkeypatch, current, "forge", {})[1].startswith("⚠")
    assert run(monkeypatch, current, "synthesize", {})[1].startswith("⚠")


def test_single_forge_and_incomplete_result(monkeypatch):
    data = [event("/home", RESET-1), single(3)]
    assert run(monkeypatch, data, "forge", {"times": 3})[0]["times"] == 2
    data.append(event("/forge/start", RESET+4, True))
    assert run(monkeypatch, data, "forge", {"times": 3})[0] is None
    assert not build_receipts([event("/forge/start", RESET+1, slot_no=1)])


def test_old_ledger_cannot_extend_a_new_login(ledger, monkeypatch):
    old = build_receipts([login(1), single(3), *rounds(10)])
    for receipt in old:
        receipt["payload"].pop("daily_scope", None)
    write_receipts(ledger, old)
    write_receipts(ledger, build_receipts([login(100)]))
    assert daily_chores.recorded(path=ledger.db_path, now=RESET+500)["forge"] == 0
    assert daily_progress.preview(YOSARI, path=ledger.db_path, now=RESET+500)[0]["confirmed"] is None
    assert run(monkeypatch, [login(100)], "forge", {})[0] is None
    assert run(monkeypatch, [login(100)], "yosari", dict(map_no=4, runs=3))[0] is None


def test_resync_restores_only_scope_and_keeps_progress(ledger, monkeypatch):
    fresh = build_receipts([login(1), single(3), *rounds(10)])
    old = deepcopy(fresh)
    count = 0
    for receipt in old:
        if receipt["payload"].pop("daily_scope", None):
            count += 1
            receipt["payload"]["ocr_evidence"] = {"note": "keep"}
    write_receipts(ledger, old)
    write_receipts(ledger, build_receipts([login(100)]))
    def snapshot():
        return {row["id"]: json.loads(row["payload"]) for row in ledger._conn().execute(
            "SELECT id,payload FROM events")}
    before = snapshot()
    assert write_receipts(ledger, fresh + fresh) == dict(written=0, reconciled=count)
    assert write_receipts(ledger, fresh) == dict(written=0, reconciled=0)
    after = snapshot()
    for key, payload in before.items():
        if "ocr_evidence" in payload:
            assert after[key].pop("daily_scope") == day_key(login(1)["payload"], RESET)
    assert before == after
    assert daily_chores.recorded(path=ledger.db_path, now=RESET+500)["forge"] == 1
    assert daily_progress.preview(YOSARI, path=ledger.db_path, now=RESET+500)[0]["confirmed"] == 1
    assert run(monkeypatch, [login(100)], "yosari", dict(map_no=4, runs=3))[0]["runs"] == 2


def test_conflicts_and_ambiguous_receipts_do_not_assign_scope(ledger):
    a, b = (build_receipts([login(1, uid), single(3)]) for uid in [1, 2])
    old = deepcopy(a)
    for r in old:
        r["payload"].pop("daily_scope")
    write_receipts(ledger, old)
    assert not write_receipts(ledger, a+b)["reconciled"]
    changed = deepcopy(a)
    for r in changed:
        r["payload"]["endpoint"] = "/other"
    assert not write_receipts(ledger, changed)["reconciled"]
    assert write_receipts(ledger, a)["reconciled"] == 2
    assert not write_receipts(ledger, b)["reconciled"]
    assert all(json.loads(row[0])["daily_scope"] == day_key(login(1, 1)["payload"], RESET)
               for row in ledger._conn().execute("SELECT payload FROM events"))


def test_scope_backfill_rolls_back_together(ledger):
    fresh = build_receipts([login(1), single(3)])
    old = deepcopy(fresh)
    for r in old:
        r["payload"].pop("daily_scope")
    write_receipts(ledger, old)
    db = ledger._conn()
    db.execute("""CREATE TRIGGER reject_second BEFORE UPDATE ON events WHEN OLD.id=2
                  BEGIN SELECT RAISE(ABORT,'interrupted'); END""")
    with pytest.raises(sqlite3.IntegrityError):
        write_receipts(ledger, fresh)
    assert all("daily_scope" not in json.loads(r[0]) for r in db.execute("SELECT payload FROM events"))


def test_dismantle_and_compose_are_not_repeated_after_claim(ledger, monkeypatch):
    rows = [login(1), event("/composition/compose", RESET+2, True, base_id=1, material_id="2"),
            event("/composition/compose", RESET+3, sword={"serial_id": 1}),
            event("/sword/dismantle_many", RESET+4, True, serial_ids="12"),
            event("/sword/dismantle_many", RESET+5), event("/mission/rewards", RESET+6)]
    write_receipts(ledger, build_receipts(rows))
    for kind in ("synthesize", "dismantle"):
        assert run(monkeypatch, [login(100)], kind, {})[1].startswith("✓")


def test_read_first_page_before_swiping(monkeypatch):
    from touken.flows import daily_task_check as task
    monkeypatch.setattr("touken.player_control.held", lambda: False)
    monkeypatch.setattr(task.time, "sleep", lambda _: None)
    monkeypatch.setattr(task, "_daily_page", lambda _: True)
    monkeypatch.setattr(task, "pending", lambda _: {"forge": 1, "synthesize": 0})
    agent = Mock(current_location="任务")
    agent._task_reward_config.return_value = {"tabs": {"日常": [1, 2]}}
    agent._task_reward_goto.return_value = iter(())
    assert task.inspect_daily(agent) == {"forge": 1, "synthesize": 0}
    agent.device.swipe.assert_not_called()
