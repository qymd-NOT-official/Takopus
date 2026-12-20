# -*- coding: utf-8 -*-
"""成绩单翻车词表判定：误伤白名单的回归测试。"""
from touken.flows.report_judge import _is_fail


def test_light_injury_fallback_notice_is_not_fail():
    # 10-20 假红冤案：刷花轻伤停时游戏没有对应设置项，脚本改用行军监控
    # 执行——这是正常功能说明，被词表的「停止」误伤导致刷花假翻车。
    assert not _is_fail('[出阵] 游戏没有轻伤停止设定，改用脚本行军执行轻伤停止')


def test_real_stop_still_fails():
    assert _is_fail('[刷花] 换入后未确认疲劳≤49，停止')


def test_practice_degraded_roster_read_is_not_fail():
    # 12-20 假红冤案：演练画面降级读取是有意兜底（按认出的成员评分），
    # 「尚未确认」被词表的「未确认」误伤，3 胜收工却记 ✗。
    assert not _is_fail('[演练]   画面读取（未取得本次完整阵容，空位尚未确认）: 平野藤四郎(短刀 Lv.74)')


def test_transient_nav_failure_with_recovery_is_not_fail():
    # 12-20 假红冤案：演练重导航一次没成、随后自愈照常打完，
    # 中途的导航失败不该把整块连坐判红；真打不开有终态红句兜底。
    assert not _is_fail('[NAV] 目录始终未展开，导航失败')


def test_empty_inbox_visual_fallback_is_not_fail():
    assert not _is_fail('[炼糖·收件箱] 当前筛选下看不到待领邮件，收工')


def test_real_unconfirmed_claim_still_fails():
    assert _is_fail('收件箱：点击领取后未确认领到邮件，停止操作，不再反复往返')


def test_verdict_contract():
    from touken.flows.report_judge import Verdict
    green = Verdict(True)
    assert green.ok is True and green.status is None
    red = Verdict(False, "✗ 一场没赢")
    assert red.ok is False and red.status == "✗ 一场没赢"
