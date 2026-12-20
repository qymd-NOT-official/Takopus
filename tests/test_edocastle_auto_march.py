"""江户城委托开关：完整出发准备、只读监控、圈数和记账，以及面板接线。"""
from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from test_edocastle_confirmation import Host, OLD_CONFIG
from touken.device_adapter import Point
from touken.flows.edocastle import EdocastleMixin, EDO_AUTO_MARCH_SWITCHES
from touken.flows.report_judge import _is_fail
from touken.flow_control import FlowAborted
from touken.auto_march_settings import apply_details


def drain(flow):
    messages = []
    while True:
        try:
            messages.append(next(flow))
        except StopIteration as stop:
            return messages, stop.value


class PreparingHost(Host):
    def __init__(self):
        super().__init__()
        self._configure_auto_march_settings = Mock(return_value=True)
        self._enable_auto_march = Mock(return_value=True)
        self._disable_auto_march = Mock(return_value=True)
        self.equipment_restored = False

    def _safe_depart_stream(self, cfg, *args, **kwargs):
        self.departure_cfg = cfg
        if not (yield from kwargs['prepare_team_stream']()):
            return False, False
        if self.equipment_restored and not (yield from kwargs['after_equipment_stream']()):
            return False, False
        return True, False


def enter(host, monkeypatch, auto=True):
    monkeypatch.setattr('touken.flows.edocastle.time.sleep', lambda _: None)
    return drain(host._enter_map_stream(deepcopy(OLD_CONFIG), 2, [775, 695],
                                       'heavy', False, False, auto_march=auto))


def test_enable_configures_edocastle_four_switches_before_departure(monkeypatch):
    host = PreparingHost()
    assert enter(host, monkeypatch)[1][0]
    host._configure_auto_march_settings.assert_called_once_with(
        {'heavy': False, 'equipment': False, 'fatigue': True,
         'presentation': False, 'formation': '鱼鳞阵'}, switches=EDO_AUTO_MARCH_SWITCHES)
    host._enable_auto_march.assert_called_once()
    host._disable_auto_march.assert_not_called()
    host._wait_entry_map_or_formation.assert_not_called()


def test_equipment_recovery_reapplies_delegation(monkeypatch):
    host = PreparingHost()
    host.equipment_restored = True
    assert enter(host, monkeypatch)[1][0]
    assert host._configure_auto_march_settings.call_count == 2
    assert host._enable_auto_march.call_count == 2


@pytest.mark.parametrize('failed', ['_configure_auto_march_settings', '_enable_auto_march'])
def test_unconfirmed_delegation_never_confirms_departure(monkeypatch, failed):
    host = PreparingHost()
    getattr(host, failed).return_value = False
    messages, result = enter(host, monkeypatch)
    assert not result[0]
    assert host.device.clicks == []
    assert any(_is_fail(message) for message in messages)


def test_disabled_clears_stale_game_delegation_and_keeps_manual_entry(monkeypatch):
    host = PreparingHost()
    assert enter(host, monkeypatch, auto=False)[1][0]
    host._disable_auto_march.assert_called_once()
    host._configure_auto_march_settings.assert_not_called()
    host._wait_entry_map_or_formation.assert_called_once()
    host._disable_auto_march.return_value = False
    host.device.clicks.clear()
    assert not enter(host, monkeypatch, auto=False)[1][0]
    assert host.device.clicks == []


class MonitorDevice:
    def __init__(self, frames):
        self.frames = iter(frames)
        self.state = set()
        self.click = Mock(side_effect=AssertionError('自动行军监控不能点地图或阵形'))

    def screenshot(self, force=False):
        self.state = next(self.frames, self.state)

    def template_match(self, template, **kwargs):
        return Point(10, 10) if template in self.state else None

    def ocr(self, text, *args, **kwargs):
        return Point(10, 10) if 'stopped' in self.state else None


@pytest.mark.parametrize('frames,ok', [
    ([set(), {'end'}], False),
    ([{'stopped'}], False),
    ([{'entry'}], False),
    ([set()], False),
])
def test_monitor_requires_completion_evidence_and_never_clicks(monkeypatch, frames, ok):
    host = EdocastleMixin()
    host.config = {}
    host.device = MonitorDevice(frames)
    host._deny_heavy_injury_warning = Mock(return_value=False)
    monkeypatch.setattr('touken.flows.edocastle.time.monotonic', iter(range(100)).__next__)
    monkeypatch.setattr('touken.flows.edocastle.time.sleep', lambda _: None)
    messages, result = drain(host._watch_edocastle_auto_march({
        'round_end': {'template': 'end'}, 'ui_title': {'template': 'entry'}}, timeout_s=4))
    assert result == (0, ok)
    host.device.click.assert_not_called()
    assert any(_is_fail(message) for message in messages) is (not ok)


@pytest.mark.parametrize('succeeded', [True, False])
def test_full_auto_path_skips_old_archive_and_manual_route(monkeypatch, succeeded):
    host = EdocastleMixin()
    host.config = {'edocastle': {'ui_title': {'template': 'entry'}},
                   'team_select': {'teams': {'2': [10, 20]}}}
    host.device = SimpleNamespace(screenshot=lambda **kw: None,
                                  template_match=lambda *a, **kw: Point(1, 1))
    host.current_location = '出阵'
    host.navigate_to_stream = lambda _: iter(())
    host.set_progress = Mock()
    host._expedition_takeover_requested = lambda: False
    host._read_key_total = Mock(side_effect=[20, 27, 27, 35])
    host._wait_entry_screen = Mock(return_value=True)
    host._map_run_stream = Mock(side_effect=AssertionError('不能调用旧巡游'))
    host.record_event = Mock()

    def entered(*a, **kw):
        assert kw['auto_march'] is True
        yield '出阵已确认'
        return True, True

    def watched(*a):
        yield '调查完成' if succeeded else '调查未确认完成'
        return 0, succeeded

    host._enter_map_stream = entered
    host._watch_edocastle_auto_march = watched
    host._save_debug_shot = Mock()
    stream = host.edocastle_stream(team_no=2, max_runs=2, auto_march=True)
    messages = []
    if succeeded:
        messages = list(stream)
    else:
        with pytest.raises(FlowAborted):
            while True:
                messages.append(next(stream))
        assert host._preserve_game_scene is True
    host._map_run_stream.assert_not_called()
    if succeeded:
        assert [call.kwargs['keys'] for call in host.record_event.call_args_list] == [7, 8]
        assert not any(_is_fail(message) for message in messages)
    else:
        host.record_event.assert_not_called()
        host._wait_entry_screen.assert_not_called()
        assert any(_is_fail(message) for message in messages)


@pytest.mark.parametrize('value', [True, False])
def test_panel_and_workflow_expose_and_pass_auto_march(monkeypatch, tmp_path, value):
    monkeypatch.setenv('MAAMARU_DATA_DIR', str(tmp_path))
    from panel import server, workflow
    fields = {field['key']: field for field in server._SCRIPTS['edocastle']['params']}
    assert fields['auto_march']['default'] is True
    assert fields['formation_mode']['visibleWhen'] == {'key': 'auto_march', 'is': 'false'}
    assert any(field['key'] == 'auto_march' for field in workflow.NODE_REGISTRY['edocastle']['params'])
    host = Mock()
    host.edocastle_stream.return_value = iter(())
    list(server._build_edocastle(host, 'unused', {'team_no': '2', 'auto_march': value}))
    assert host.edocastle_stream.call_args.kwargs['auto_march'] is value


@pytest.mark.parametrize('presentation', [False, None])
def test_four_setting_readbacks_include_presentation_and_accept_title_variant(monkeypatch, presentation):
    device = Mock()
    device.ocr.side_effect = lambda text, *a, **k: Point(1, 1) if text == '详细设置' else None
    policy = {'heavy': False, 'fatigue': True, 'equipment': False,
              'presentation': False, 'formation': '鱼鳞阵'}
    reads = []

    def read(device, key, switches):
        assert switches is EDO_AUTO_MARCH_SWITCHES
        reads.append(key)
        return presentation if key == 'presentation' else policy[key]

    monkeypatch.setattr('touken.auto_march_settings.read_switch', read)
    monkeypatch.setattr('touken.auto_march_settings.selected_formation', lambda *a: True)
    assert apply_details(device, policy, switches=EDO_AUTO_MARCH_SWITCHES) is (presentation is not None)
    assert 'presentation' in reads
    device.click.assert_not_called()


# ---- K5 成绩单治本：edocastle_stream 全出口自报 Verdict ----

@pytest.fixture(autouse=True)
def _no_sleep(monkeypatch):
    monkeypatch.setattr('touken.flows.edocastle.time.sleep', lambda _: None)


def _step(value):
    yield from ()
    return value


def _auto_host():
    host = EdocastleMixin()
    host.config = {'edocastle': {'ui_title': {'template': 'entry'}},
                   'team_select': {'teams': {'2': [10, 20]}}}
    host.device = SimpleNamespace(screenshot=lambda **kw: None,
                                  template_match=lambda *a, **kw: Point(1, 1))
    host.current_location = '出阵'
    host.navigate_to_stream = lambda _: iter(())
    host.set_progress = Mock()
    host._expedition_takeover_requested = lambda: False
    host._read_key_total = Mock(side_effect=[20, 27, 27, 35])
    host._wait_entry_screen = Mock(return_value=True)
    host._map_run_stream = Mock(side_effect=AssertionError('不能调用旧巡游'))
    host.record_event = Mock()
    return host


def _manual_host():
    host = EdocastleMixin()
    host.config = {'edocastle': {'ui_title': {'template': 'entry'},
                                 'map_archive': 'maps/edocastle-4.json'},
                   'team_select': {'teams': {'2': [10, 20]}}}
    host.device = SimpleNamespace(screenshot=lambda **kw: None,
                                  template_match=lambda *a, **kw: Point(1, 1))
    host.current_location = '出阵'
    host.navigate_to_stream = lambda _: iter(())
    host.set_progress = Mock()
    host._expedition_takeover_requested = lambda: False
    host._enter_map_stream = lambda *a, **k: _step((True, True))
    host._wait_entry_screen = Mock(return_value=True)
    host._return_from_edocastle_settlement = Mock(return_value=True)
    host._save_debug_shot = Mock()
    host.record_event = Mock()
    return host


def test_verdict_unconfigured_is_red():
    host = EdocastleMixin()
    host.config = {}
    messages, verdict = drain(host.edocastle_stream())
    assert verdict.ok is False
    assert verdict.status == "✗ 未配置江户城潜入调查"


def test_verdict_team_missing_is_red():
    host = _auto_host()
    host.config['team_select']['teams'] = {}
    messages, verdict = drain(host.edocastle_stream(team_no=2, auto_march=True))
    assert verdict.ok is False
    assert verdict.status == "✗ 配置里没有部队2的坐标"


def test_verdict_archive_path_missing_is_red(monkeypatch):
    host = _manual_host()
    del host.config['edocastle']['map_archive']
    messages, verdict = drain(host.edocastle_stream(team_no=2, max_runs=1))
    assert verdict.ok is False
    assert verdict.status == "✗ 未配置地图档案路径"


def test_verdict_archive_load_failure_is_red(monkeypatch):
    host = _manual_host()
    monkeypatch.setattr('touken.flows.edocastle.load_archive',
                        lambda _: (_ for _ in ()).throw(ValueError('boom')))
    messages, verdict = drain(host.edocastle_stream(team_no=2, max_runs=1))
    assert verdict.ok is False
    assert verdict.status == "✗ 加载地图档案失败"


def test_verdict_entry_failure_is_red():
    host = _auto_host()

    def opened(cfg):
        yield '[江户城] 进不去活动界面，停'
        return False

    host._open_edocastle_entry = opened
    messages, verdict = drain(host.edocastle_stream(team_no=2, max_runs=1,
                                                    auto_march=True))
    assert verdict.ok is False
    assert verdict.status == "✗ 没能进入江户城活动界面"


def test_verdict_takeover_is_green():
    host = _auto_host()
    host._expedition_takeover_requested = lambda: True
    messages, verdict = drain(host.edocastle_stream(team_no=2, max_runs=2,
                                                    auto_march=True))
    assert verdict.ok is True
    # 接管走公共收工行（旧口径同样判绿），status 用收工行文案。
    assert verdict.status == "✓ 跑了 0 圈，已确认带回 0 把钥匙"


def test_verdict_auto_full_run_is_green(monkeypatch):
    host = _auto_host()

    def entered(*a, **kw):
        yield '出阵已确认'
        return True, True

    def watched(*a):
        yield '调查完成'
        return 0, True

    host._enter_map_stream = entered
    host._watch_edocastle_auto_march = watched
    messages, verdict = drain(host.edocastle_stream(team_no=2, max_runs=2,
                                                    auto_march=True))
    assert verdict.ok is True
    assert verdict.status == "✓ 跑了 2 圈，已确认带回 15 把钥匙"


def test_verdict_auto_watch_failure_raises_and_preserves_scene(monkeypatch):
    host = _auto_host()
    host._enter_map_stream = lambda *a, **k: _step((True, True))
    host._watch_edocastle_auto_march = lambda *a: _step((0, False))
    with pytest.raises(FlowAborted):
        drain(host.edocastle_stream(team_no=2, max_runs=1, auto_march=True))
    assert host._preserve_game_scene is True


def test_verdict_auto_enter_map_failure_raises_and_preserves_scene():
    host = _auto_host()
    host._enter_map_stream = lambda *a, **k: _step((False, False))
    with pytest.raises(FlowAborted):
        drain(host.edocastle_stream(team_no=2, max_runs=1, auto_march=True))
    assert host._preserve_game_scene is True


def test_verdict_manual_enter_map_failure_is_red(monkeypatch):
    monkeypatch.setattr('touken.flows.edocastle.load_archive', lambda _: {})
    host = _manual_host()
    host._read_key_total = Mock(return_value=22)
    host._enter_map_stream = lambda *a, **k: _step((False, False))
    messages, verdict = drain(host.edocastle_stream(team_no=2, max_runs=1))
    assert verdict.ok is False
    assert verdict.status == "✗ 没能进地图，安全收工"


def test_verdict_manual_recovery_red_subpath_is_red(monkeypatch):
    monkeypatch.setattr('touken.flows.edocastle.load_archive', lambda _: {})
    host = _manual_host()
    host._read_key_total = Mock(return_value=22)

    def map_run(*a, **k):
        yield '[江户城] 刚进地图就读不出剩余步数，停'
        return 0, False

    host._map_run_stream = map_run
    host._in_map = lambda cfg: False
    host._formation_mode_state = lambda *a, **k: None
    messages, verdict = drain(host.edocastle_stream(team_no=2, max_runs=1))
    assert verdict.ok is False
    assert verdict.status == "✗ 本圈收不回已知状态，已停手"


def test_verdict_manual_recovery_keeps_legacy_green_without_fail_word(monkeypatch):
    # 口径存疑：「点完节点认不出现场」「收不回已知状态」不在翻车词表，
    # 迁移前词表判绿（假绿）。本批照旧口径自报 True 不改色；是否改红由老大定夺。
    monkeypatch.setattr('touken.flows.edocastle.load_archive', lambda _: {})
    host = _manual_host()
    host._read_key_total = Mock(return_value=22)

    def map_run(*a, **k):
        yield '[江户城] 点完节点后既没开打也没回地图，认不出现场，停手留证（截图已存），不盲动'
        return 0, False

    host._map_run_stream = map_run
    host._in_map = lambda cfg: False
    host._formation_mode_state = lambda *a, **k: None
    messages, verdict = drain(host.edocastle_stream(team_no=2, max_runs=1))
    assert verdict.ok is True
    assert verdict.status is None


def test_verdict_manual_full_run_is_green(monkeypatch):
    monkeypatch.setattr('touken.flows.edocastle.load_archive', lambda _: {})
    host = _manual_host()
    host._read_key_total = Mock(side_effect=[22, 39, 39, 54])
    host._map_run_stream = lambda *a, **k: _step((3, True))
    messages, verdict = drain(host.edocastle_stream(team_no=2, max_runs=1 + 1))
    assert verdict.ok is True
    assert verdict.status == "✓ 跑了 2 圈，已确认带回 32 把钥匙"
