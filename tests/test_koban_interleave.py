from types import SimpleNamespace

import pytest

from panel import koban_interleave, scheduler, workflow_waits
from touken import expedition_sakura, player_control
from touken.flow_control import FlowAborted
from touken.flows.daily import DailyMixin
from touken.flows.report_judge import Verdict


class Host(DailyMixin):
    current_location = "本丸"
    held = False
    collected = 0
    confirmed = True

    def _expedition_takeover_requested(self):
        return self.held

    def _collect_at_home(self):
        return True

    def collect_expedition_stream(self, redispatch):
        self.collected += 1
        yield "等待结算"
        return Verdict(self.confirmed)


@pytest.fixture
def host(monkeypatch):
    agent = Host()
    agent.device = SimpleNamespace(screenshot=lambda **kw: None)
    agent._koban_watch = dict(goal={"end": 2000}, pending=[
        dict(team=4, code="B1", due=990, stamp="first", left=0),
        dict(team=2, code="D4", due=1500, stamp="later", left=1),
    ])
    agent.records = {"4": dict(map_code="B1", dispatched_at="first")}
    monkeypatch.setattr(koban_interleave.time, "time", lambda: 1000)
    monkeypatch.setattr(scheduler, "expedition_records", lambda: agent.records)
    monkeypatch.setattr(scheduler, "managed_teams", lambda: set())
    monkeypatch.setattr(workflow_waits, "waiting_teams", lambda: set())
    monkeypatch.setattr(player_control, "held", lambda: agent.held)

    def recover(_):
        yield "无需恢复"
        return True

    monkeypatch.setattr(expedition_sakura, "recover_stream", recover)
    return agent


def test_truthful_collection_failure_keeps_other_timer(host):
    host.confirmed = False
    host._koban_watch["pending"][0]["left"] = 1
    with pytest.raises(FlowAborted, match="未完成"):
        list(koban_interleave.between_loops(host, 3))
    assert host.collected == 1
    assert [row["team"] for row in host._koban_watch["pending"]] == [2]
    assert host.collect_expedition_stream.__func__ is Host.collect_expedition_stream


def test_manual_reassignment_before_checkpoint_does_not_reuse_old_target(host):
    host.records["4"]["dispatched_at"] = "manual"
    lines = list(koban_interleave.between_loops(host, 3))
    assert "另行派遣" in str(lines) and host.collected == 0
    assert [row["team"] for row in host._koban_watch["pending"]] == [2]


def test_training_team_never_redispatched(host):
    host._koban_watch["pending"][0]["left"] = 1
    assert "正在练级" in str(list(koban_interleave.between_loops(host, 4)))
    assert host.collected == 0
    assert [row["team"] for row in host._koban_watch["pending"]] == [2]


def test_handoff_at_checkpoint_retains_both_timers(host):
    gen = koban_interleave.between_loops(host, 3)
    assert "本圈已回本丸" in next(gen)
    host.held = True
    list(gen)
    assert host.collected == 0 and len(host._koban_watch["pending"]) == 2
    host.held = False
    list(koban_interleave.between_loops(host, 3))
    assert host.collected == 1
    assert [row["team"] for row in host._koban_watch["pending"]] == [2]
    assert list(koban_interleave.between_loops(host, 3)) == []
    assert host.collected == 1
