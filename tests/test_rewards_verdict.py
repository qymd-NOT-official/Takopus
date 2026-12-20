# -*- coding: utf-8 -*-
"""成绩单治本 K5·批B：万屋免费礼包与任务奖励角标接力层的 Verdict 自报。

口径来源：迁移前词表 + report_judge._shop_report_status 专项判分给什么色，
Verdict 就报什么色；status 文案沿用专项判分函数会给出的那行。
既有测试（test_known_issue_recovery / test_chore_game_facts 等）只 list()
消息不断言 return，本文件专断 Verdict。
"""
from unittest.mock import Mock

from touken.flows.report_judge import Verdict
from touken.flows.rewards import RewardsMixin


def run_verdict(gen):
    while True:
        try:
            next(gen)
        except StopIteration as stop:
            verdict = stop.value
            break
    assert isinstance(verdict, Verdict)
    return verdict


def _shop_host(monkeypatch, *, location="万屋", config=None, ocr_hits=(),
               template_hits=(), confirm=True):
    """万屋最小宿主：ocr/template 按名字命中，confirm_operation  monkeypatch。"""
    from touken.flows import rewards as module
    host = RewardsMixin()
    host.current_location = location
    host.navigate_to_stream = lambda _: iter(())
    host.config = ({"shop": {"free_gift": config}}
                   if config is not None else {})
    host.device = Mock(adb_address=None)
    ocr_map = dict(ocr_hits)
    host.device.ocr.side_effect = (
        lambda expected, *args, **kwargs: ocr_map.get(expected))
    template_map = dict(template_hits)
    host.device.template_match.side_effect = (
        lambda template, **kwargs: template_map.get(template))
    monkeypatch.setattr(module, "confirm_operation", lambda *_: confirm)
    monkeypatch.setattr(module.time, "sleep", lambda _: None)
    return host


_GIFT_CONFIG = {
    "find_text": {"expected": "暖心", "roi": [0, 100, 700, 650]},
    "claim_button": {"template": "claim"},
    "popup_verify": {"expected": "0", "roi": [0, 0, 1280, 720]},
    "popup_buy": {"template": "buy"},
}


def test_verdict_unconfigured_is_fail(monkeypatch):
    host = _shop_host(monkeypatch, config=None)
    host.config = {}
    verdict = run_verdict(host.claim_free_gift_stream())
    assert verdict.ok is False
    assert verdict.status == "✗ 未配置暖心礼包"


def test_verdict_arrival_failure_is_fail(monkeypatch):
    host = _shop_host(monkeypatch, location="本丸", config=_GIFT_CONFIG)
    verdict = run_verdict(host.claim_free_gift_stream())
    assert verdict.ok is False
    assert verdict.status == "✗ 到达万屋失败"


def test_verdict_gift_not_found_is_fail(monkeypatch):
    host = _shop_host(monkeypatch, config=_GIFT_CONFIG)
    verdict = run_verdict(host.claim_free_gift_stream())
    assert verdict.ok is False
    assert verdict.status == "✗ 未找到暖心礼包"


def test_verdict_sold_out_is_green(monkeypatch):
    from touken.device_adapter import Point
    host = _shop_host(monkeypatch, config=_GIFT_CONFIG,
                      ocr_hits={"暖心": Point(300, 300), "售罄": Point(900, 520)})
    verdict = run_verdict(host.claim_free_gift_stream())
    assert verdict.ok is True
    assert verdict.status == "✓ 此前已领取（售罄）"


def test_verdict_claim_button_not_found_is_fail(monkeypatch):
    from touken.device_adapter import Point
    host = _shop_host(monkeypatch, config=_GIFT_CONFIG,
                      ocr_hits={"暖心": Point(300, 300)})
    verdict = run_verdict(host.claim_free_gift_stream())
    assert verdict.ok is False
    assert verdict.status == "✗ 未识别到领取按钮，未点击"


def test_verdict_popup_price_not_confirmed_is_fail(monkeypatch):
    from touken.device_adapter import Point
    host = _shop_host(monkeypatch, config=_GIFT_CONFIG,
                      ocr_hits={"暖心": Point(300, 300)},
                      template_hits={"claim": Point(500, 300)})
    verdict = run_verdict(host.claim_free_gift_stream())
    assert verdict.ok is False
    assert verdict.status == "✗ 未确认0价，已取消"


def test_verdict_purchase_not_confirmed_is_fail(monkeypatch):
    from touken.device_adapter import Point
    host = _shop_host(monkeypatch, config=_GIFT_CONFIG,
                      ocr_hits={"暖心": Point(300, 300), "0": Point(640, 360)},
                      template_hits={"claim": Point(500, 300)})
    verdict = run_verdict(host.claim_free_gift_stream())
    assert verdict.ok is False
    assert verdict.status == "✗ 购买未确认，已取消"


def test_verdict_claim_success_is_green(monkeypatch):
    from touken.device_adapter import Point
    host = _shop_host(monkeypatch, config=_GIFT_CONFIG,
                      ocr_hits={"暖心": Point(300, 300), "0": Point(640, 360)},
                      template_hits={"claim": Point(500, 300),
                                     "buy": Point(640, 600)})
    verdict = run_verdict(host.claim_free_gift_stream())
    assert verdict.ok is True
    assert verdict.status == "✓ 本次领取成功"


# ========== 任务奖励：RewardsMixin 角标接力层（ToukenAgent 上的活入口）==========

class _BadgeHost(RewardsMixin):
    """只提供角标预检 + 循环钩子的最小宿主，验证接力层自己的出口与 relay。"""

    def __init__(self, cfg, badge):
        self._cfg = cfg
        self._badge = badge

    def _task_reward_config(self):
        return self._cfg

    def _task_reward_badge(self):
        return self._badge

    def _task_reward_goto(self):
        yield "[TASK] 导航中"
        return True

    def _task_reward_claimable(self):
        return None

    def _task_reward_tab_present(self, tab_name, tab_coord):
        return True

    def _task_reward_click_tab(self, tab_coord):
        pass

    def _task_reward_claim_button_state(self, task_config):
        return "inactive", None

    def _task_reward_close_list(self, task_config):
        return ["[TASK] 已关闭任务列表"]

    def record_event(self, event_type, **payload):
        pass


def test_verdict_no_badge_is_green_and_skips():
    host = _BadgeHost({"tabs": {"日常": [48, 204]}}, badge=False)
    verdict = run_verdict(host.claim_task_rewards_stream())
    assert verdict.ok is True
    assert verdict.status == "✓ 任务没有角标，无需领取"


def test_verdict_relay_passes_inner_verdict():
    # badge=None → 进内层循环；内层 Verdict 必须穿过接力层 return (yield from ...)
    host = _BadgeHost({"tabs": {"日常": [48, 204]}}, badge=None)
    verdict = run_verdict(host.claim_task_rewards_stream())
    assert verdict.ok is True
    assert verdict.status == "✓ 所有任务奖励领取完毕"
