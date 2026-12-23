# -*- coding: utf-8 -*-
"""日课杂务的「玩家今天手动做过没有」检测（K21）。

照 smith.dismantled_today_in_log 的三态口径：做过 → True/次数；
读不到游戏记录 → None（调用方回退旧行为，不拦不扣）；
读到了但没做过 → False/0。日期用自然日，与 dismantled_today 一致。
只认今天的成功响应，宁可少数不多算：检测不到时维持原计划消耗。
"""
from __future__ import annotations

import time


def _today_events(device, endpoints):
    """今天的相关事件列表；读不到记录返回 None。"""
    from ..game_state import available_events
    from ..youzu_log import _event_epoch
    events = available_events(device)
    if not events:
        return None
    today = time.strftime("%Y-%m-%d")
    rows = []
    for event in events:
        if event.get("endpoint") not in endpoints:
            continue
        epoch = _event_epoch(event)
        if epoch is None or time.strftime("%Y-%m-%d", time.localtime(epoch)) != today:
            continue
        rows.append(event)
    return rows


def today_actioned(device, endpoint, *, request_match=None, response_check=None):
    """今天该 endpoint 有没有成功动作。

    request_match(payload)：给 C->S 请求体加的过滤（如只认 shop_id==1 的购买）。
    response_check(body)：给 S->C 成功响应加的过滤（如排除 is_lack=1）。
    设了 request_match 时，要求「今天既有匹配请求、又有合格响应」才算做过。
    """
    from ..game_state import successful_body
    rows = _today_events(device, {endpoint})
    if rows is None:
        return None
    responded = any(
        event.get("direction") == "S->C"
        and (body := successful_body(event))
        and (response_check is None or response_check(body))
        for event in rows)
    if not responded:
        return False
    if request_match is None:
        return True
    return any(
        event.get("direction") == "C->S"
        and request_match(event.get("payload") or {})
        for event in rows)


def today_forge_count(device):
    """今天成功点火几炉（/forge/start 一次一炉，/forge/startmultiple 按槽数）。

    加速完成（fastmultiple）与收旧炉不算新点火：宁可少数让脚本多补，
    不可多数让玩家手动锻过的分量把日课次数扣没了。读不到记录返回 None。
    """
    from ..game_state import successful_body
    rows = _today_events(device, {"/forge/start", "/forge/startmultiple"})
    if rows is None:
        return None
    count = 0
    seen = set()
    from ..youzu_log import _event_epoch
    for event in rows:
        if event.get("direction") != "S->C":
            continue
        body = successful_body(event)
        if not body:
            continue
        key = (_event_epoch(event), event.get("endpoint"))
        if key in seen:
            continue
        seen.add(key)
        if event.get("endpoint") == "/forge/start":
            count += 1
        else:
            slots = body.get("multiple")
            if isinstance(slots, list):
                count += len(slots)
    return count


def free_gift_claimed_today(device):
    """今天的暖心礼包（shop_id==1）领过没有。"""
    return today_actioned(
        device, "/shop/buy",
        request_match=lambda p: str(p.get("shop_id")) == "1",
        response_check=lambda b: str(b.get("is_lack")) != "1")


def synthesize_done_today(device):
    """今天合成（/composition/compose）成功过没有。"""
    return today_actioned(device, "/composition/compose")
