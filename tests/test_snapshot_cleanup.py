import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from touken.flows.daily import (
    DailyMixin,
    _is_success_status,
    _snapshot_report_status,
)
from touken.flows.snapshot import SnapshotMixin, _parse_furnace_remain
from touken.device_adapter import Point


class _SnapshotMaa:
    def __init__(self, tokens=None, ocr_error=None):
        self.tokens = tokens or []
        self.ocr_error = ocr_error
        self.clicks = []

    def screenshot(self, force=False):
        return object()

    def template_match(self, template, roi=None, threshold=0.7):
        if template == "menu/目录_所持道具.png":
            return Point(1020, 618)
        return None

    def click(self, point):
        self.clicks.append(point)

    def ocr_all(self, roi):
        if self.ocr_error:
            raise self.ocr_error
        return self.tokens


class _SnapshotFlow(SnapshotMixin):
    def __init__(self, device):
        self.device = device
        self.current_location = "锻刀"

    def _open_menu(self):
        self.current_location = "通用入口"
        return True


class SnapshotCleanupTests(unittest.TestCase):
    def test_reads_koban_without_requiring_page_template_and_always_exits(self):
        device = _SnapshotMaa([("519,967 枚", Point(1080, 50))])
        flow = _SnapshotFlow(device)

        with patch("touken.flows.snapshot.time.sleep"):
            koban = flow._read_koban()

        self.assertEqual(koban, 519967)
        self.assertEqual(device.clicks, [Point(1020, 618), Point(1248, 35)])
        self.assertIsNone(flow.current_location)

    def test_missing_koban_still_exits_and_invalidates_navigation_state(self):
        device = _SnapshotMaa([])
        flow = _SnapshotFlow(device)

        with patch("touken.flows.snapshot.time.sleep"):
            self.assertIsNone(flow._read_koban())

        self.assertEqual(device.clicks[-1], Point(1248, 35))
        self.assertIsNone(flow.current_location)

    def test_ocr_exception_still_exits_and_does_not_escape(self):
        device = _SnapshotMaa(ocr_error=RuntimeError("OCR offline"))
        flow = _SnapshotFlow(device)

        with patch("touken.flows.snapshot.time.sleep"):
            self.assertIsNone(flow._read_koban())

        self.assertEqual(device.clicks[-1], Point(1248, 35))
        self.assertIsNone(flow.current_location)

    def test_parse_furnace_remain(self):
        self.assertEqual(_parse_furnace_remain("1:29:57"), "1:29:57")
        self.assertEqual(_parse_furnace_remain("01：29：57"), "1:29:57")
        # OCR 吃掉冒号 → 连续数字按 H MM SS 切
        self.assertEqual(_parse_furnace_remain("012957"), "1:29:57")
        self.assertEqual(_parse_furnace_remain("12957"), "1:29:57")
        # 分秒超界视为脏识别
        self.assertIsNone(_parse_furnace_remain("19:99:00"))
        self.assertIsNone(_parse_furnace_remain("abc"))
        self.assertIsNone(_parse_furnace_remain(""))

    def test_incomplete_forge_snapshot_is_a_snapshot_warning(self):
        flow = DailyMixin()
        flow._last_full_snapshot_complete = False
        messages = list(flow._closing_snapshot_stream(forge_ran=True))
        status = _snapshot_report_status(messages[-1])

        self.assertEqual(status, "⚠ 小判未读到")
        self.assertFalse(_is_success_status(status))

    def test_report_records_current_run_id(self):
        flow = DailyMixin()
        with tempfile.TemporaryDirectory() as temporary, \
                patch("touken.flows.daily.STATUS_DIR", Path(temporary)), \
                patch.dict("os.environ", {"MAAMARU_RUN_ID": "run-current"}):
            payload = flow._flush_report([("登录", "✓")], finished=True)
            saved = json.loads(
                (Path(temporary) / "latest_report.json").read_text("utf-8"))

        self.assertEqual(payload["run_id"], "run-current")
        self.assertEqual(saved["run_id"], "run-current")


# ========== 节点级 Verdict 自报（成绩单治本：认自报不认话术）==========
# 出口颜色对照迁移前词表+专项判分：数据直出/拍摄落盘=绿，目录超时/
# 导航失败=红，与 _snapshot_report_status 的文案口径一致。

from unittest.mock import Mock  # noqa: E402
import itertools  # noqa: E402

from touken import game_state as _gs  # noqa: E402
from touken.flows.report_judge import Verdict  # noqa: E402


def _collect_verdict(gen):
    while True:
        try:
            next(gen)
        except StopIteration as stop:
            return stop.value


def _event(endpoint, payload, at=1000):
    return {"endpoint": endpoint, "direction": "S->C", "status": 200,
            "ts": "2026-12-21 12:00:00", "payload": {"now_time": at, **payload}}


def _full_home(at=1000):
    return _event("/home", {"status": 0,
                            "resource": {"charcoal": 11, "steel": 22,
                                         "coolant": 33, "file": 44, "bill": 55},
                            "currency": {"point": 66, "point_free": 0,
                                         "money": 77},
                            "assist_item_id": 8, "assist_item_num": 88}, at)


def test_snapshot_fast_path_reports_green_verdict(monkeypatch, tmp_path):
    from touken.flows import snapshot as module
    host = SnapshotMixin()
    host.device = Mock()
    host.device.screenshot.side_effect = AssertionError("data requires no screen")
    host.navigate_to_stream = Mock(
        side_effect=AssertionError("data requires no navigation"))
    monkeypatch.setattr(module, "_STATUS_DIR", tmp_path)
    monkeypatch.setattr(module, "available_events", lambda _: [_full_home()])
    monkeypatch.setattr(_gs.time, "time", lambda: 1001)
    verdict = _collect_verdict(host.status_snapshot_stream(phase="after"))
    assert isinstance(verdict, Verdict)
    assert verdict.ok is True
    assert verdict.status == "✓ 家底已落盘"
    saved = json.loads((tmp_path / "inventory.json").read_text(encoding="utf-8"))
    assert saved["resources"]["木炭"] == 11
    assert host._last_full_snapshot_complete is True


def test_snapshot_after_phase_timeout_reports_fail_verdict(monkeypatch):
    from touken.flows import snapshot as module
    host = SnapshotMixin()
    host.device = Mock()
    host.device.exists.return_value = False
    monkeypatch.setattr(module, "available_events", lambda _: [])
    ticks = itertools.count(0.0, 20.0)
    monkeypatch.setattr(module.time, "monotonic", lambda: next(ticks))
    monkeypatch.setattr(module.time, "sleep", lambda _: None)
    verdict = _collect_verdict(host.status_snapshot_stream(phase="after"))
    assert verdict.ok is False
    assert verdict.status == "✗ 等待 90 秒后目录仍不可用，取消本次收工盘点"


def test_snapshot_nav_failure_reports_fail_verdict(monkeypatch):
    from touken.flows import snapshot as module
    host = SnapshotMixin()
    host.device = Mock()
    host.current_location = "本丸"
    host.navigate_to_stream = Mock(return_value=iter(()))
    monkeypatch.setattr(module, "available_events", lambda _: [])
    monkeypatch.setattr(module.time, "sleep", lambda _: None)
    verdict = _collect_verdict(host.status_snapshot_stream())
    assert verdict.ok is False
    assert verdict.status == "✗ 到达锻刀失败"


def test_snapshot_capture_completion_reports_green_verdict(monkeypatch, tmp_path):
    from touken.flows import snapshot as module
    host = SnapshotMixin()
    host.device = Mock()
    host.current_location = "锻刀"
    host.navigate_to_stream = Mock(return_value=iter(()))
    host.device.ocr_all.side_effect = (
        lambda roi: [(str(i * 100), Point(400 + i * 100, 20))
                     for i in range(1, 6)]
        if roi.x == 400 else [])
    host._read_koban = lambda: 77
    monkeypatch.setattr(module, "_STATUS_DIR", tmp_path)
    monkeypatch.setattr(module, "available_events",
                        lambda _: [_event("/home", {"status": 0,
                                                    "resource": {"charcoal": 11}})])
    monkeypatch.setattr(_gs.time, "time", lambda: 1001)
    monkeypatch.setattr(module.time, "sleep", lambda _: None)
    verdict = _collect_verdict(host.status_snapshot_stream())
    assert verdict.ok is True
    assert verdict.status == "✓ 家底已落盘"
    saved = json.loads((tmp_path / "inventory.json").read_text(encoding="utf-8"))
    assert saved["resources"]["玉钢"] == 200
    assert saved["resources"]["小判"] == 77


# ---- _closing_snapshot_stream（日课收工盘点步）----
# 出口颜色对照迁移前词表+专项判分：锻刀已盘点=绿（老口径无文案），
# 小判没读到=⚠、没确认盘点=✗（都是 _snapshot_report_status 会给的行）。

def _verdict_gen(verdict):
    # 已迁移内层的最小替身：一条消息不出，直接自报 Verdict
    if False:
        yield None
    return verdict


def test_closing_snapshot_forge_ran_complete_is_green():
    flow = DailyMixin()
    flow._last_full_snapshot_complete = True
    verdict = _collect_verdict(flow._closing_snapshot_stream(forge_ran=True))
    assert verdict.ok is True
    assert verdict.status is None


def test_closing_snapshot_forge_ran_incomplete_is_warning():
    flow = DailyMixin()
    flow._last_full_snapshot_complete = False
    verdict = _collect_verdict(flow._closing_snapshot_stream(forge_ran=True))
    assert verdict.ok is False
    assert verdict.status == "⚠ 小判未读到"


def test_closing_snapshot_forge_ran_unknown_is_red():
    flow = DailyMixin()
    verdict = _collect_verdict(flow._closing_snapshot_stream(forge_ran=True))
    assert verdict.ok is False
    assert verdict.status == "✗ 未完成本轮盘点"


def test_closing_snapshot_relays_inner_verdict():
    flow = DailyMixin()
    flow.status_snapshot_stream = Mock(return_value=_verdict_gen(
        Verdict(True, "✓ 家底已落盘")))
    verdict = _collect_verdict(flow._closing_snapshot_stream(forge_ran=False))
    assert verdict.ok is True
    assert verdict.status == "✓ 家底已落盘"


def test_closing_snapshot_koban_missing_tail_is_warning():
    # 内层拍完了但小判没读到：内层自报绿，本步尾巴消息带「没读到」——
    # 迁移前词表因此判红、专项判分函数给「⚠ 小判未读到」，Verdict 沿该口径。
    def snap(phase=None):
        yield "[快照] 落盘：小判None"
        return Verdict(True, "✓ 家底已落盘")
    flow = DailyMixin()
    flow.status_snapshot_stream = snap
    flow._last_full_snapshot_complete = False
    verdict = _collect_verdict(flow._closing_snapshot_stream(forge_ran=False))
    assert verdict.ok is False
    assert verdict.status == "⚠ 小判未读到"


if __name__ == "__main__":
    unittest.main()
