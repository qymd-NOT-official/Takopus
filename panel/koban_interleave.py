"""同一委托里，在练级圈间或日课间隙顺路处理小判远征。"""
import time

from touken import player_control
from touken.flow_control import FlowAborted
from . import koban_returns


def between_loops(agent, team=None):
    watch = agent._koban_watch
    if not watch or agent.current_location != "本丸":
        return False
    now = time.time()
    pending = watch["pending"]
    if not any(item["due"] <= now for item in pending) or player_control.held():
        return False

    # 留用当前练级队，包括已借入的临时队。即使旧断点漏记了预留队也不派它。
    available = [item for item in pending if item["team"] != team]
    if len(available) != len(pending):
        yield f"[小判远征] 部队{team}正在练级，取消该队本次续派"
    if not any(item["due"] <= now for item in available):
        agent._koban_watch = dict(watch, pending=available) if available else None
        return False

    if all("retries" in item for item in available if item["due"] <= now):
        yield "[小判远征] 已回本丸，顺路复核续派"
    elif team is None:
        yield "[小判远征] 已回本丸，顺路处理到期远征"
    else:
        yield "[小判远征] 本圈已回本丸，先核对到期远征，再继续练级"
    if getattr(agent, "_expedition_takeover_requested", lambda: False)():
        return False
    # 沿用正常归来处理，不开第二个任务。出错时不重试状态未明的派遣。
    later = [item for item in available if item["due"] > now]
    agent._koban_watch = dict(watch, pending=later) if later else None
    remaining = yield from koban_returns.collect_due(dict(watch, pending=available), lambda: agent, now)
    agent._koban_watch = dict(watch, pending=remaining) if remaining else None
    if player_control.held():
        return True
    if agent.current_location != "本丸":
        raise FlowAborted("收派后未确认回到本丸，停止练级" if team else "收派后未确认回到本丸，停止委托")
    if team is not None:
        yield "[小判远征] 已回本丸，按剩余圈数继续"
    return True
