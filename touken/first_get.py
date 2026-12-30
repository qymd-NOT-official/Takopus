"""初入手相册。照片只留在本服数据目录，不作为第二份掉落收据。"""
from __future__ import annotations

import hashlib
import json
import math
import os
import re
import time

from . import runtime_paths, sword_db


def folder(server):
    return (runtime_paths.JP_DATA_DIR if server == "jp" else runtime_paths.DATA_ROOT) / "first-get"


def _identity(name):
    if not isinstance(name, str) or not name.strip():
        return None
    name = name.strip()
    # 同名多振共用图鉴纪念，不把照片绑定给某一振实例。不能用模糊匹配。
    for info in sword_db.all_swords().values():
        if name in (info["name"], info.get("name_zh")):
            return info.get("name_zh") or info["name"]
    return name


def _key(name):
    return hashlib.sha256(name.encode()).hexdigest()[:32]


def first_names(payload):
    rows = payload.get("swords", [payload])
    if isinstance(rows, list):
        for row in rows:
            if isinstance(row, dict) and row.get("is_first_get_sword") is True:
                name = _identity(row.get("name"))
                if name:
                    yield name


def confirmed(value):
    # 字符串 "false"、"0" 都不能按 Python 的非空字符串判断。
    return value is True or (type(value) is int and value == 1) or value in ("1", "True", "true")


_announced = set()


def announce(server, names, ts, *, photo=False):
    # 启动时同步的历史记录只进初见簿；同一进程内画面和收据只播一次。
    if not isinstance(ts, (int, float)) or not -10 <= time.time() - ts <= 300:
        return
    for name in names:
        if (server, name) in _announced:
            continue
        _announced.add((server, name))
        try:
            print(f"[初入手] 图鉴 +1 · {name}" + ("，纪念照已保存" if photo else ""))
        except (OSError, UnicodeError):
            pass


def _source(kind, data):
    if kind == "forge.collected":
        return "锻刀"
    if data.get("chapter") and data.get("map_no"):
        return f"合战场 {data['chapter']}-{data['map_no']}"
    return {"raid.drop": "联队战", "osaka.drop": "大阪城",
            "sortie.drop": "合战场", "battle.drop": "出阵"}.get(data.get("source"), "")


def album(store, server):
    entries = {}
    rows = store._conn().execute(
        "SELECT ts,event_type,payload FROM events WHERE event_type IN "
        "('sword.obtained','forge.collected') AND payload LIKE '%is_first_get_sword%' ORDER BY ts")
    for ts, kind, raw in rows:
        try:
            data = json.loads(raw)
            if not isinstance(data, dict):
                continue
            for name in first_names(data):
                entries.setdefault(name, dict(name=name, ts=ts, source=_source(kind, data), photo=None))
        except (ValueError, TypeError):
            continue
    for file in folder(server).glob("*.json"):
        try:
            info = json.loads(file.read_text(encoding="utf-8"))
            name = info["name"]
            if not isinstance(name, str) or file.stem != _key(name):
                continue
            stamp = float(info["ts"])
            if not math.isfinite(stamp) or not 0 < stamp < 1e11:
                continue
            entry = entries.setdefault(name, dict(name=name, ts=stamp, source="", photo=None))
            if isinstance(info.get("source"), str) and entry["source"] in ("", "联队战", "出阵"):
                entry["source"] = info["source"]
            if file.with_suffix(".png").is_file():
                entry["photo"] = file.stem
        except (KeyError, OSError, ValueError, TypeError):
            continue
    return sorted(entries.values(), key=lambda row: row["ts"], reverse=True)


def photo_path(server, key):
    if not re.fullmatch(r"[0-9a-f]{32}", key):
        return None
    path = folder(server) / (key + ".png")
    if path.is_file() and not path.is_symlink() and path.with_suffix(".json").is_file():
        return path
    return None


def remember(server, name, image, source="", ts=None):
    name = _identity(name)
    if not name:
        return False
    root = folder(server)
    root.mkdir(parents=True, exist_ok=True)
    path = root / (_key(name) + ".png")
    if photo_path(server, path.stem):
        return False
    # 先完整写图，再让相册看见它。未完成的临时文件不展示。
    temp = path.with_suffix(f".{os.getpid()}.tmp")
    image.save(temp, format="PNG")
    temp.replace(path)
    meta = dict(name=name, ts=ts or time.time(), source=source)
    temp.write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
    temp.replace(path.with_suffix(".json"))
    return True


def _match_label(label):
    text = "".join(label).replace(" ", "").replace("_", "")
    for info in sword_db.all_swords().values():
        kind = info["type"]
        cn = {"脇差": "胁差", "槍": "枪", "剣": "剑"}.get(kind, kind)
        if any(text == prefix + name for prefix in (kind, cn)
               for name in (info["name"], info.get("name_zh")) if name):
            return info.get("name_zh") or info["name"]
    return None


def _jp_tokens(image, box):
    from . import jp_ocr
    return [text.strip() for text, score, *_ in jp_ocr.read_tokens(image.crop(box)) if score >= .91]


def jp_story_name(image):
    """只核对刀种和刀名，不据此判断初入手。"""
    return _match_label(_jp_tokens(image, (87, 620, 430, 676)))


def _recognize(image, jp=True):
    # 2026-12-30 日服祢々切丸实测。只接受完整「初」印和同一名牌的刀种、刀名。
    if jp:
        if _jp_tokens(image, (90, 380, 345, 617)) != ["初"]:
            return None
        return jp_story_name(image)

    from . import cn_ocr
    from .device_adapter import Region, roi_4to4
    from .flows.sortie_cn import CnSortieViewMixin
    if [t[0] for t in cn_ocr.read_region(image, Region(50, 270, 230, 214), .91)] != ["初"]:
        return None
    # 有无刀派立牌时名牌高度不同，只组合同行文字，不能把台词当作名字。
    tokens = cn_ocr.read_region(image, roi_4to4(*CnSortieViewMixin._NAME_PLATE_ROI), .91)
    for token, x, y, _ in tokens:
        name = _match_label([token])
        if name:
            return name
        if token.strip() in CnSortieViewMixin._SWORD_TYPES:
            for other, ox, oy, _ in tokens:
                if ox > x and abs(oy - y) <= 12 and (name := _match_label([token, other])):
                    return name
    return None


def observe(device, frame, server):
    """只看已有帧，不追加截屏或点击。先稀疏检查印章颜色，避开日常画面的 OCR。"""
    try:
        import numpy as np
        jp = server == "jp"
        if jp:
            if frame.size != (1508, 1003):
                return
            sample = np.asarray(frame.crop((90, 380, 345, 617)))[::6, ::6, :3]
        else:
            if frame.shape[:2] != (720, 1280):
                return
            sample = frame[270:483:5, 50:279:5, 2::-1]
        r, g, b = sample.transpose(2, 0, 1)
        if ((r > 155) & (g < 75) & (b < 100)).mean() < .10:
            device._first_get_seen = False
            return
        if getattr(device, "_first_get_seen", False) or (sample.min(axis=2) > 215).mean() < .04:
            return
        now = time.monotonic()
        if now < getattr(device, "_first_get_retry", 0):
            return
        device._first_get_retry = now + .4
        name = _recognize(frame, jp)
        if name:
            from PIL import Image
            image = frame if jp else Image.fromarray(frame[:, :, 2::-1])
            source = getattr(device, "first_get_source", "")
            names = getattr(device, "raid_first_get", None)
            if jp and isinstance(names, list) and name not in names:
                names.append(name)
            if remember(server, name, image, source):
                announce(server, [name], time.time(), photo=True)
            device._first_get_seen = True
    except Exception as exc:
        if not getattr(device, "_first_get_error", False):
            device._first_get_error = True
            print(f"[初入手] 纪念照未能保存（{type(exc).__name__}），不影响游戏")
