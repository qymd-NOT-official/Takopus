# -*- coding: utf-8 -*-
"""预设编队按刀装格换装。坐标取自 1280×720 MuMu 运行帧。"""

import re
import time

from ..device_adapter import Point, roi_4to4
from ..roi_overrides import get_roi


_EQUIP_TITLE = get_roi("formation_treasure.title", (530, 0, 755, 58))
_TROOP_TITLE = get_roi("formation_troops.title", (845, 90, 1020, 130))
_LIST = get_roi("formation_troops.list", (850, 126, 1250, 690))
_SLOT_CY = (166, 266, 365)


def _has_text(device, expected, roi):
    device.screenshot(force=True)
    return bool(device.ocr(expected, roi_4to4(*roi)))


def _slot_tokens(device, position):
    cy = _SLOT_CY[position - 1]
    device.screenshot(force=True)
    return device.ocr_all(roi_4to4(315, cy - 42, 548, cy + 43)) or []


def find_troop_in_list(device, name):
    """逐页找完整名称；同名同品级任选一件，列表停滞才停止。"""
    previous = None
    for _ in range(20):
        device.screenshot(force=True)
        tokens = device.ocr_all(roi_4to4(*_LIST)) or []
        matches = [point for value, point in tokens
                   if str(value).strip() == name and 130 <= point.y <= 650]
        if matches:
            return min(matches, key=lambda point: point.y)
        signature = tuple((str(value).strip(), point.y // 5)
                          for value, point in tokens if 940 <= point.x <= 1240)
        if not signature or signature == previous:
            return None
        previous = signature
        device.swipe(1100, 590, 1100, 250, 600)
        time.sleep(0.4)
    return None


def equip_preset_troop_stream(agent, slot_no, position, name, team_no=None, *, empty_only=False):
    """只装备精确名称；每一步失明都停在当前编队，绝不继续出发。"""
    from .team_roster import _ROW_CY

    from ..game_state import available_events, troop_matches
    device = agent.device
    if (not isinstance(slot_no, int) or not 1 <= slot_no <= 6
            or not isinstance(position, int) or not 1 <= position <= 3
            or not isinstance(name, str) or not name.strip()):
        yield "[刀装] 位置或刀装名称不认识，停"
        return False
    if not _has_text(device, "部队编成", (480, 0, 800, 60)):
        yield "[刀装] 不在部队编成页，停"
        return False
    device.click(Point(964, _ROW_CY[slot_no - 1]))
    time.sleep(0.6)
    if not _has_text(device, "更换装备", _EQUIP_TITLE):
        yield "[刀装] 装备页没打开，停"
        return False

    try:
        before = available_events(device) if team_no else []
        current = troop_matches(before, team_no, slot_no, position, name.strip()) if team_no else None
        if current is True or current is None and any(str(value).strip() == name.strip()
               for value, _ in _slot_tokens(device, position)):
            yield f"[刀装] {slot_no}号位第{position}格已经是「{name}」"
            return True
        if empty_only and not any(str(t).strip() == "空" for t, _ in _slot_tokens(device, position)):
            yield f"[刀装] {slot_no}号位第{position}格未确认空位，保留原状"
            return False
        device.click(Point(350, _SLOT_CY[position - 1]))
        time.sleep(0.4)
        if not _has_text(device, "刀装", _TROOP_TITLE):
            yield f"[刀装] {slot_no}号位没有打开第{position}格刀装列表，停"
            return False
        if empty_only and not _selected_slot(device.screenshot(), position):
            yield "[刀装] 未确认选中的空格，停止整备"
            return False
        point = find_troop_in_list(device, name.strip())
        if point is None:
            yield f"[刀装] 没找到「{name}」，或列表没读全，停"
            return False
        if not (yield from _confirm_troop(device, point)):
            return False
        actual = troop_matches(available_events(device), team_no, slot_no, position,
                               name.strip(), previous=before) if team_no else None
        if actual is False or actual is None and not any(str(value).strip() == name.strip()
                   for value, _ in _slot_tokens(device, position)):
            yield "[刀装] 换装后没有读到目标刀装，停"
            return False
        yield f"[刀装] ✓ {slot_no}号位第{position}格已装备「{name}」"
        return True
    finally:
        if _has_text(device, "更换装备", _EQUIP_TITLE):
            device.click(Point(152, 26))
            time.sleep(0.4)


def _confirm_troop(device, point):
    device.click(point)
    time.sleep(0.3)
    device.screenshot(force=True)
    confirm = device.ocr("确定", roi_4to4(980, point.y + 8,
                                     1130, min(point.y + 55, 700)))
    if not confirm:
        yield "[刀装] 选中后没有读到确定，停"
        return False
    device.click(confirm)
    time.sleep(0.5)
    return True


def stock_choice(tokens):
    """更换装备页只列这振能用的刀装。按同行数量选库存，优先普通特上。"""
    from ..client_equipment import EQUIPMENT_NAMES
    known = {name for kind, name in EQUIPMENT_NAMES.values() if kind == "troop"}
    choices = []
    for name, x, y, confidence in tokens:
        if name not in known or confidence < .9 or not (950 < x < 1140 and 135 <= y <= 610):
            continue
        counts = [t for t, cx, cy, score in tokens
                  if 1170 < cx <= 1250 and abs(cy - y) <= 9 and score >= .9]
        if len(counts) != 1 or not re.fullmatch(r"[xX×][1-9][0-9]*", counts[0]):
            continue
        choices.append((name.endswith("·新春"), not name.endswith("·特上"), y, name, x))
    if choices:
        _, _, y, name, x = min(choices)
        return name, Point(x, y)
    return None


def _gear(events, team, member):
    from ..game_state import sword_facts, team_snapshot
    current = team_snapshot(events, team)
    if not current or not any(m.slot == member.slot and m.serial_id == member.serial_id
                              and m.equipment is not None for m in current.members):
        return None
    row = sword_facts(events)["swords"][member.serial_id]
    return tuple(str(row[f"equip_serial_id{i}"] or 0) for i in (1, 2, 3))


def _selected_slot(frame, position):
    """国服更换装备运行帧，当前格上沿有亮绿色描边。"""
    if getattr(frame, "shape", None) != (720, 1280, 3):
        return False
    y = _SLOT_CY[position - 1]
    border = frame[y-44:y-34, 340:518]
    green = (border[..., 1] > 225) & (border[..., 0] < 110) & (border[..., 2] < 190)
    return bool((green.mean(axis=1) > .85).sum() >= 2)


def fill_empty_slots(agent, team, member, positions, tag):
    """已在更换装备页。每次只点已核对的空格，并复查原有刀装的实例。"""
    from .. import cn_ocr
    from ..game_state import available_events
    device = agent.device
    before = _gear(available_events(device), team, member)
    if before is None or tuple(v != "0" for v in before) != member.equipment:
        yield f"{tag} {member.slot}号位成员或刀装已变化，停止补装"
        return False
    for position in positions:
        label = f"{tag} {member.slot}号位第{position}格"
        if before[position-1] != "0" or not any(
                str(t).strip() == "空" for t, _ in _slot_tokens(device, position)):
            yield label + "未确认空位，保留现有刀装"
            return False
        device.click(Point(350, _SLOT_CY[position-1]))
        time.sleep(.4)
        if not _has_text(device, "刀装", _TROOP_TITLE):
            yield label + "未打开刀装列表"
            return False
        frame = device.screenshot()
        if not _selected_slot(frame, position):
            yield label + "没有选中目标空格，停止补装"
            return False
        choice = stock_choice(cn_ocr.read_region(frame, roi_4to4(*_LIST)))
        if not choice:
            yield label + "未找到可确认的适配库存，停止补装"
            return False
        name, point = choice
        if not (yield from _confirm_troop(device, point)):
            return False
        after = _gear(available_events(device), team, member)
        if (not after or after[position-1] == "0"
                or any(a != b for i, (a, b) in enumerate(zip(before, after), 1) if i != position)):
            yield label + "未确认只补入目标格，停止出阵"
            return False
        before = after
        yield label + f"已补入「{name}」"
    return True
