import json
from datetime import datetime, timedelta, timezone

import pytest

from panel import hanafuda_goal
from touken import advisor, telemetry

_TZ = timezone(timedelta(hours=8))
_TARGET = 300_000
_NOW_TEXT = "2026-12-23T12:00:00+08:00"


def _ts(value):
    return datetime.fromisoformat(value).timestamp()


def _card(**overrides):
    card = dict(
        mechanics="hanafuda",
        currency="玉",
        start_at="2026-12-20T10:00:00+08:00",
        end_at="2026-12-24T05:00:00+08:00",
        start_date="2026-12-20",
        end_date="2026-12-24",
        previous_start="2026-09-10T10:00:00+08:00",
        previous_end="2026-09-24T05:00:00+08:00",
        ticket_price=300,
        refill_hours=[17],
        refill_amount=2,
        tama_target=_TARGET,
        tama_target_period="秘宝之里@2026-12-20",
        reward_steps=[100_000, 200_000, 300_000],
        reward_sword="测试花牌刀",
        announcement="https://example.invalid/k8-fictional-card",
    )
    card.update(overrides)
    return card


@pytest.fixture
def ledger(tmp_path):
    return telemetry.TelemetryStore(tmp_path / "hanafuda-k8.db")


def _insert(store, at, event_type, payload):
    stamp = _ts(at) if isinstance(at, str) else at
    with store._conn() as conn:
        conn.execute(
            "INSERT INTO events(ts, script, event_type, payload) VALUES (?, 'k8-test', ?, ?)",
            (stamp, event_type, json.dumps(payload)),
        )


def _seed_runs(store, amounts=(800, 800, 800), *, difficulty=4, start_text="2026-12-23T07:00:00+08:00",
               step=600, with_total=False, total_start=290_000):
    first = _ts(start_text)
    for index, amount in enumerate(amounts):
        payload = {"tama": amount, "difficulty": difficulty}
        if with_total:
            payload["tama_total"] = total_start + (index + 1) * amount
        _insert(store, first + index * step, "hanafuda.run_completed", payload)


def _observe_total(store, value, at="2026-12-23T08:00:00+08:00"):
    _insert(store, at, "hanafuda.total_observed", {"tama_total": value})


def _preview(store, card, now_text=_NOW_TEXT, difficulty=4):
    return hanafuda_goal.preview(store, card, _ts(now_text), difficulty)


@pytest.mark.parametrize(
    ("gap", "expected_runs", "expected_cost"),
    [
        (0, 0, 0),
        (-1, 0, 0),
        (-800, 0, 0),
        (1_600, 2, 0),
        (1_601, 3, 300),
        (2_400, 3, 300),
        (2_401, 4, 600),
    ],
)
def test_boundary_ticket_budget_with_two_free_tickets(ledger, gap, expected_runs, expected_cost):
    card = _card()
    now_dt = datetime.fromtimestamp(_ts(_NOW_TEXT), _TZ)
    _seed_runs(ledger)
    _observe_total(ledger, _TARGET - gap)

    plan = advisor.hanafuda_plan(ledger, card, now_dt=now_dt)
    assert plan["free_tickets_remaining"] == 2

    report = _preview(ledger, card)
    assert report is not None
    assert report["current"] == _TARGET - gap
    assert report["days"] == 1
    assert report["cost"] == expected_cost
    assert report["dailyRuns"] == expected_runs

    text = "\n".join(report["lines"])
    if expected_runs == 0:
        assert "还差 0 玉" in text
        assert "预计还要" not in text
    else:
        assert f"还差 {gap:,} 玉" in text
        assert f"场均 800 玉。预计还要 {expected_runs} 圈" in text
        assert "预计还有 2 张免费手形" in text
        assert f"补票约需 {expected_cost} 小判" in text


def test_multi_day_sample_separates_daily_runs_from_total_runs(ledger):
    now_text = "2026-12-21T12:00:00+08:00"
    card = _card(refill_amount=1)
    now_dt = datetime.fromtimestamp(_ts(now_text), _TZ)
    assert advisor.game_days_remaining(now_dt.timestamp(), _ts(card["end_at"])) == 3

    _seed_runs(ledger, start_text="2026-12-21T08:00:00+08:00")
    _observe_total(ledger, _TARGET - 4_800, at="2026-12-21T09:00:00+08:00")

    plan = advisor.hanafuda_plan(ledger, card, now_dt=now_dt)
    assert plan["free_tickets_remaining"] == 3

    report = _preview(ledger, card, now_text)
    assert report["days"] == 3
    assert report["cost"] == 900
    assert report["dailyRuns"] == 2
    text = "\n".join(report["lines"])
    assert "按剩余 3 天分摊，每天约 1,600 玉" in text
    assert "场均 800 玉。预计还要 6 圈" in text
    assert "预计还有 3 张免费手形" in text
    assert "补票约需 900 小判" in text


@pytest.mark.parametrize(
    "case",
    ["two_samples", "corrupt_deltas", "too_few_with_other_difficulty"],
)
def test_without_reliable_average_cost_is_unknown_not_confirmed_zero(ledger, case):
    _observe_total(ledger, _TARGET - 2_400)
    if case == "two_samples":
        _seed_runs(ledger, amounts=(800, 800))
    elif case == "corrupt_deltas":
        _seed_runs(ledger, amounts=(800, 0, 10_001, 800))
        _insert(ledger, "2026-12-23T07:40:00+08:00", "hanafuda.run_completed",
                {"tama": "800", "difficulty": 4})
    else:
        _seed_runs(ledger, amounts=(800, 800))
        _seed_runs(ledger, amounts=(800, 800, 800, 800, 800), difficulty=1,
                   start_text="2026-12-23T09:00:00+08:00")

    report = _preview(ledger, _card())
    assert report["current"] == _TARGET - 2_400
    assert report["cost"] is None
    assert report["dailyRuns"] == 3
    text = "\n".join(report["lines"])
    assert "同难度样本不足" in text
    assert "补票约需" not in text
    assert "0 小判" not in text


@pytest.mark.parametrize(
    ("gap", "expected_runs", "expected_daily"),
    [(1_600, 2, 2), (3_200, 4, 4)],
)
def test_unknown_free_ticket_allowance_is_not_reported_as_free(ledger, gap, expected_runs, expected_daily):
    card = _card(refill_amount=None)
    _seed_runs(ledger)
    _observe_total(ledger, _TARGET - gap)

    plan = advisor.hanafuda_plan(ledger, card, now_dt=datetime.fromtimestamp(_ts(_NOW_TEXT), _TZ))
    assert plan["free_tickets_remaining"] is None

    report = _preview(ledger, card)
    assert report["cost"] is None
    assert report["dailyRuns"] == expected_daily
    text = "\n".join(report["lines"])
    assert f"场均 800 玉。预计还要 {expected_runs} 圈" in text
    assert "补票约需" not in text
    assert "张免费手形" not in text
    assert "0 小判" not in text


@pytest.mark.parametrize(
    ("difficulty", "avg", "expected_runs", "expected_cost", "expected_samples"),
    [(4, 800, 3, 300, 3), (1, 200, 12, 3_000, 6)],
)
def test_mixed_difficulty_records_only_count_matching_difficulty(
    ledger, difficulty, avg, expected_runs, expected_cost, expected_samples,
):
    base = _ts("2026-12-23T07:00:00+08:00")
    for index in range(6):
        _insert(ledger, base + index * 200, "hanafuda.run_completed", {"tama": 200, "difficulty": 1})
        if index < 3:
            _insert(ledger, base + index * 200 + 100, "hanafuda.run_completed",
                    {"tama": 800, "difficulty": 4})
    _observe_total(ledger, _TARGET - 2_400)

    report = _preview(ledger, _card(), difficulty=difficulty)
    assert report["cost"] == expected_cost
    assert report["dailyRuns"] == expected_runs
    text = "\n".join(report["lines"])
    assert f"本期同难度 {expected_samples} 圈，场均 {avg} 玉。预计还要 {expected_runs} 圈" in text


def test_future_run_increments_do_not_change_average_pace_or_budget(ledger):
    _seed_runs(ledger, with_total=True)
    _observe_total(ledger, _TARGET - 2_401)
    _insert(ledger, "2026-12-23T13:00:00+08:00", "hanafuda.run_completed",
            {"tama": 1, "difficulty": 4})
    _insert(ledger, "2026-12-23T14:00:00+08:00", "hanafuda.run_completed",
            {"tama": 50, "difficulty": 4})

    report = _preview(ledger, _card())
    assert report["current"] == _TARGET - 2_401
    assert report["cost"] == 600
    assert report["dailyRuns"] == 4
    text = "\n".join(report["lines"])
    assert "本期同难度 3 圈，场均 800 玉。预计还要 4 圈，约 0.7 小时。" in text
    assert "补票约需 600 小判" in text


def test_missing_cumulative_total_is_marked_as_estimate_with_nonzero_cost(ledger):
    _seed_runs(ledger)

    report = _preview(ledger, _card())
    assert report["current"] is None
    assert report["cost"] == 111_900
    assert report["dailyRuns"] == 99
    text = "\n".join(report["lines"])
    assert "本期累计待同步，暂按从零开始估算" in text
    assert "预计还要 375 圈" in text
    assert "补票约需 111,900 小判" in text


def test_future_cumulative_total_is_not_counted_as_current_progress(ledger):
    # 主线修复钉案：未来时间戳的累计玉（时钟跑偏/异常补录）不得冲抵当前缺口。
    _seed_runs(ledger, with_total=True)
    _observe_total(ledger, _TARGET - 2_401)
    _insert(ledger, "2026-12-23T13:00:00+08:00", "hanafuda.total_observed",
            {"tama_total": _TARGET})
    _insert(ledger, "2026-12-23T14:00:00+08:00", "hanafuda.run_completed",
            {"tama": 800, "tama_total": _TARGET, "difficulty": 4})

    report = _preview(ledger, _card())
    assert report["current"] == _TARGET - 2_401
    assert report["cost"] == 600
    assert report["dailyRuns"] == 4
    text = "\n".join(report["lines"])
    assert "还差 2,401 玉" in text
    assert "还差 0 玉" not in text
