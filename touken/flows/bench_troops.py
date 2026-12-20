"""国服部队编成的「装备解除」。只允许刀装 + 部队以外。"""
import time

from .. import cn_ocr, player_control
from ..device_adapter import Point, roi_4to4
from ..flow_control import FlowAborted

# 1280×720 国服 MuMu 运行帧，选中绿底、未选黑底。检测文字左侧的空白区。
_BUTTONS = {
    "刀装": (377, 280), "马匹": (552, 280), "御守": (727, 280), "宝物": (903, 280),
    "部队一": (377, 402), "部队二": (552, 402), "部队三": (727, 402), "部队四": (903, 402),
    "部队五": (377, 470), "部队以外": (727, 470), "全部": (903, 470),
}
_ONLY = {"刀装", "部队以外"}


def _text(frame, box, name, x, y):
    return any(word == name and abs(cx-x) < 32 and abs(cy-y) < 16
               for word, cx, cy, _ in cn_ocr.read_region(frame, roi_4to4(*box)))


def _color(frame, x, y):
    b, g, r = frame[y-8:y+8, x-66:x-54, :3].mean(axis=(0, 1))
    if g > 130 and g-r > 20 and g-b > 85:
        return "green"
    if max(b, g, r) < 75:
        return "black"
    if min(b, g, r) > 145 and max(b, g, r) < 220:
        return "gray"
    return None


def selection(frame):
    if frame.shape[:2] != (720, 1280) or not _text(frame, (536, 65, 744, 114), "装备解除", 640, 90):
        return None
    labels = cn_ocr.read_region(frame, roi_4to4(283, 245, 991, 503))
    selected = set()
    for name, (x, y) in _BUTTONS.items():
        if not any(word == name and abs(cx-x) < 24 and abs(cy-y) < 14 for word, cx, cy, _ in labels):
            return None
        color = _color(frame, x, y)
        if color == "green":
            selected.add(name)
        elif color != "black":
            return None
    return selected


def _click(device, x, y):
    if player_control.held():
        raise FlowAborted("玩家接手，停止装备解除")
    device.click(Point(x, y))
    time.sleep(.7)


def choose_scope(device):
    frame = device.screenshot(force=True)
    if not _text(frame, (1115, 278, 1278, 350), "装备解除", 1200, 314):
        raise FlowAborted("编队页未确认装备解除入口")
    _click(device, 1199, 314)
    for name in ("刀装", "部队以外"):
        selected = selection(device.screenshot(force=True))
        if selected is None or selected - _ONLY:
            raise FlowAborted("解除范围不明或含其他选项，未提交")
        if name not in selected:
            _click(device, *_BUTTONS[name])


def submit_scope(device):
    frame = device.screenshot(force=True)
    if (selection(frame) != _ONLY or _color(frame, 640, 605) != "green"
            or not _text(frame, (548, 575, 725, 632), "确定", 640, 605)):
        raise FlowAborted("未单独选中刀装和部队以外，未提交")
    _click(device, 640, 605)
