from unittest.mock import Mock

import numpy as np
import pytest

from touken.flows import synthesize as flow
from touken.device_adapter import Point


def frame(start=0):
    image = np.zeros((720, 1280, 3), dtype=np.uint8)
    image[93:112, 133:151] = 255
    image[127+start:227+start, 1111:1116] = 240
    return image


@pytest.fixture
def host(monkeypatch):
    agent = flow.SynthesizeMixin()
    agent.config = {"dismantle": {"whitelist": ["厚藤四郎"]}}
    agent.device = Mock()
    agent.device.screenshot.return_value = frame()
    agent.device.template_match.return_value = Point(1068, 341)
    agent._compose_count_is = lambda n: n == 0
    monkeypatch.setattr(flow.time, "sleep", lambda _: None)
    return agent


def test_scroll_then_recheck_custom_name_and_moving_row(host, monkeypatch):
    host.device.screenshot.side_effect = [frame(), frame(60), frame(61)]
    host.device.template_match.side_effect = [Point(1068, 341), Point(1068, 339)]
    rows = iter(["乱藤四郎", "厚藤四郎", "厚藤四郎"])

    def read(image, roi, **kwargs):
        if roi.x == 430:
            return [(next(rows), 480, 376, .99)]
        return [("1级", 100, 20, .99)]

    monkeypatch.setattr(flow.cn_ocr, "read_region", read)
    scan = host._find_compose_material()
    assert "第 1 屏" in next(scan)
    with pytest.raises(StopIteration) as end:
        next(scan)
    assert end.value.value == ("厚藤四郎", Point(1068, 339))
    host.device.swipe.assert_called_once()
    host.device.click.assert_not_called()


def test_empty_list_disables_default_materials(host):
    host.config["dismantle"]["whitelist"] = []
    assert "白名单为空" in list(host._find_compose_material())[-1]
    host.device.swipe.assert_not_called()


@pytest.mark.parametrize("start,reason", [(0, "未向下移动"), (456, "已到底")])
def test_scroll_terminates(host, start, reason):
    host.device.screenshot.return_value = frame(start)
    host._compose_candidate = lambda *_: None
    assert reason in list(host._find_compose_material())[-1]
    assert host.device.swipe.call_count == (1 if start == 0 else 0)


@pytest.mark.parametrize("level,ranbu", [("11级", "1级"), ("1级", "6级"), ("1级", "")])
def test_skip_trained_or_unclear_duplicate(host, monkeypatch, level, ranbu):
    tokens = iter(["厚藤四郎", level, ranbu])
    monkeypatch.setattr(flow.cn_ocr, "read_region",
                        lambda *a, **kw: [(next(tokens), 480, 376, .99)])
    assert host._compose_candidate(frame(), {"厚藤四郎"}) is None


def test_checked_filter_or_selection_blocks_scan(host):
    image = frame()
    image[95:100, 136:143] = (0, 0, 255)
    host.device.screenshot.return_value = image
    assert "停止合成" in next(host._find_compose_material())
    host.device.screenshot.return_value = frame()
    host._compose_count_is = lambda n: n == 1
    assert "停止合成" in next(host._find_compose_material())
    host.device.click.assert_not_called()


def test_changed_row_aborts(host):
    host._compose_candidate = Mock(side_effect=[
        ("厚藤四郎", Point(1068, 341)), ("厚藤四郎", Point(1068, 442))])
    assert "复核失败" in next(host._find_compose_material())
    host.device.click.assert_not_called()


def test_selected_count_requires_exactly_one(monkeypatch):
    agent = flow.SynthesizeMixin()
    agent.device = Mock()
    read = Mock(side_effect=[[("1", 1, 0, .9), ("/ 30", 2, 0, .9)],
                             [("11 / 30", 1, 0, .9)], []])
    monkeypatch.setattr(flow.cn_ocr, "read_region", read)
    assert agent._compose_count_is(1)
    assert not agent._compose_count_is(1)
    assert not agent._compose_count_is(1)


# ========== Verdict 自报（成绩单治本：认自报不认话术）==========

def run_verdict(gen):
    """把流式生成器跑到头，断言自报了 Verdict 并返回它。"""
    from touken.flows.report_judge import Verdict
    while True:
        try:
            next(gen)
        except StopIteration as stop:
            assert isinstance(stop.value, Verdict), f"未自报 Verdict: {stop.value!r}"
            return stop.value


class _SynthDevice:
    """合成自报测试用的极简设备：template/ocr 按剧本应答，其余 no-op。"""

    def __init__(self, *, base_btn=None, materials_tab=False, compose_btn=None,
                 popup=False):
        self.base_btn = base_btn
        self.materials_tab = materials_tab
        self.compose_btn = compose_btn
        self.popup = popup

    def screenshot(self, force=False):
        return None

    def click(self, pt):
        pass

    def template_match(self, name, roi=None, threshold=0.8):
        if name == "选择png.png":
            return self.base_btn
        if name == "合成.png":
            return self.compose_btn
        return None

    def ocr(self, expected, roi, match_mode="exact"):
        if expected == "一键选择":
            return Point(1, 1) if self.materials_tab else None
        if expected == "是否确认":
            return Point(1, 1) if self.popup else None
        return None


class _SynthHost(flow.SynthesizeMixin):
    """合成流水的测试宿主：素材查找按剧本走，不碰真设备。"""

    def __init__(self, device, *, nav_ok=True, material=("今剑", Point(1068, 341))):
        self.device = device
        self.current_location = "强化" if nav_ok else None
        self.config = {"dismantle": {"whitelist": ["今剑"]}}
        self.material = material
        self._compose_count_is = lambda n: n == 1

    def navigate_to_stream(self, loc):
        yield f"导航到{loc}"

    def _find_compose_material(self):
        if self.material is None:
            yield "[合成] 素材白名单为空，放弃合成"
            return None
        return self.material
        yield


def _synth_host(monkeypatch, device, **kw):
    monkeypatch.setattr(flow.time, "sleep", lambda *_: None)
    monkeypatch.setattr(flow, "selection_filter_checked", lambda frame: False)
    return _SynthHost(device, **kw)


def test_synthesize_nav_fail_reports_verdict(monkeypatch):
    host = _synth_host(monkeypatch, _SynthDevice(), nav_ok=False)
    v = run_verdict(host.synthesize_stream())
    assert not v.ok
    assert v.status == "✗ 到达强化失败"


def test_synthesize_no_base_reports_verdict(monkeypatch):
    host = _synth_host(monkeypatch, _SynthDevice())
    v = run_verdict(host.synthesize_stream())
    assert not v.ok
    assert v.status == "✗ 没找到能选的本体，放弃"


def test_synthesize_no_materials_tab_reports_verdict(monkeypatch):
    host = _synth_host(monkeypatch, _SynthDevice(base_btn=Point(1220, 166)))
    v = run_verdict(host.synthesize_stream())
    assert not v.ok
    assert v.status == "✗ 没进到素材选择界面，放弃"


def test_synthesize_material_search_fail_reports_verdict(monkeypatch):
    """真走 _find_compose_material + _relay_last：内层的话术原样接力成 status。"""
    monkeypatch.setattr(flow.time, "sleep", lambda *_: None)
    monkeypatch.setattr(flow, "selection_filter_checked", lambda frame: False)
    agent = flow.SynthesizeMixin()
    agent.config = {"dismantle": {"whitelist": []}}
    agent.device = _SynthDevice(base_btn=Point(1220, 166), materials_tab=True)
    agent.current_location = "强化"
    agent.navigate_to_stream = lambda loc: iter([f"导航到{loc}"])
    agent._compose_count_is = lambda n: n == 1
    v = run_verdict(agent.synthesize_stream())
    assert not v.ok
    assert v.status == "✗ 素材白名单为空，放弃合成"


def test_synthesize_dry_run_reports_verdict(monkeypatch):
    host = _synth_host(monkeypatch,
                       _SynthDevice(base_btn=Point(1220, 166), materials_tab=True))
    v = run_verdict(host.synthesize_stream(dry_run=True))
    assert v.ok
    assert v.status == "✓ 演习模式：找到白名单素材 今剑"


def test_synthesize_bad_count_reports_verdict(monkeypatch):
    host = _synth_host(monkeypatch,
                       _SynthDevice(base_btn=Point(1220, 166), materials_tab=True))
    host._compose_count_is = lambda n: False
    v = run_verdict(host.synthesize_stream())
    assert not v.ok
    assert v.status == "✗ 未确认只选中一振素材，停止合成"


def test_synthesize_dim_button_reports_verdict(monkeypatch):
    host = _synth_host(monkeypatch,
                       _SynthDevice(base_btn=Point(1220, 166), materials_tab=True))
    v = run_verdict(host.synthesize_stream())
    assert not v.ok
    assert v.status == "✗ 合成按钮没亮（本体属性可能满了），放弃"


def test_synthesize_no_popup_reports_verdict(monkeypatch):
    host = _synth_host(monkeypatch,
                       _SynthDevice(base_btn=Point(1220, 166), materials_tab=True,
                                    compose_btn=Point(1200, 600)))
    v = run_verdict(host.synthesize_stream())
    assert not v.ok
    assert v.status == "✗ 确认弹窗没出现，放弃"


def _run_confirm(monkeypatch, host, outcome):
    monkeypatch.setattr("touken.game_state.begin_operation",
                        lambda device: {})
    monkeypatch.setattr("touken.game_state.confirm_operation",
                        lambda *a, **k: outcome)
    device = host.device
    device.compose_btn = Point(1200, 600)
    device.popup = True
    return run_verdict(host.synthesize_stream())


def test_synthesize_success_reports_verdict(monkeypatch):
    host = _synth_host(monkeypatch,
                       _SynthDevice(base_btn=Point(1220, 166), materials_tab=True))
    v = _run_confirm(monkeypatch, host, True)
    assert v.ok
    assert v.status == "✓ 合成完成：今剑 已喂"


def test_synthesize_rejected_reports_verdict(monkeypatch):
    host = _synth_host(monkeypatch,
                       _SynthDevice(base_btn=Point(1220, 166), materials_tab=True))
    v = _run_confirm(monkeypatch, host, False)
    assert not v.ok
    assert v.status == "✗ 游戏拒绝本次合成，本次停止"


def test_synthesize_unconfirmed_reports_verdict(monkeypatch):
    host = _synth_host(monkeypatch,
                       _SynthDevice(base_btn=Point(1220, 166), materials_tab=True))
    v = _run_confirm(monkeypatch, host, None)
    assert not v.ok
    assert v.status == "✗ 未确认合成结果，本次停止，不再重复消耗刀剑"
