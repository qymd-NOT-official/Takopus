"""同一委托里，普通合战场两圈之间处理已到期的小判远征。"""
import time

from touken import player_control
from touken.flow_control import FlowAborted
from . import koban_returns


def between_loops(agent, team):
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

    yield "[小判远征] 本圈已回本丸，先核对到期远征，再继续练级"
    if agent._expedition_takeover_requested():
        return False
    # 沿用正常归来处理，不开第二个任务。出错时不重试状态未明的派遣。
    later = [item for item in available if item["due"] > now]
    agent._koban_watch = dict(watch, pending=later) if later else None
    remaining = yield from koban_returns.collect_due(dict(watch, pending=available), lambda: agent, now)
    agent._koban_watch = dict(watch, pending=remaining) if remaining else None
    if player_control.held():
        return True
    if agent.current_location != "本丸":
        raise FlowAborted("收派后未确认回到本丸，停止练级")
    yield "[小判远征] 已回本丸，按剩余圈数继续"
    return True
