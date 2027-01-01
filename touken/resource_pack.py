"""按软件版本隔离的资料快照。只在内存中读数据，不解压到程序或玩家目录。"""
from __future__ import annotations

import hashlib
import io
import json
import re
import tempfile
import zipfile
from dataclasses import dataclass, field
from datetime import datetime
from functools import lru_cache
from pathlib import Path

from launcher.version import CURRENT_VERSION
from .runtime_paths import BUNDLE_ROOT, DATA_ROOT

ROOT = DATA_ROOT / "resource-packs" / CURRENT_VERSION
TABLES = ("event_guide.json", "events_meta.json", "swords.json")
PORTRAITS = BUNDLE_ROOT / "resource" / "base" / "image" / "头像"
MAX_SIZE = 12 * 1024 * 1024
_FILENAME = re.compile(r"([0-9]{14})-([a-f0-9]{64})\.zip")
_PORTRAIT = re.compile(r"avatars/([0-9]{4})_(普|极)_[^/\\:]+\.png")


@dataclass
class Snapshot:
    revision: str = ""
    tables: dict[str, bytes] = field(default_factory=dict)
    portraits: dict[int, bytes] = field(default_factory=dict)
    fallback: bool = False


def _check_tables(tables, base_swords: Path | None = None):
    data = {key: json.loads(tables[key]) for key in TABLES}
    guide = data["event_guide.json"]
    if (not isinstance(guide, dict) or guide.get("_schema_version") != 1
            or not isinstance(guide.get("entries"), list) or not guide["entries"]
            or not all(isinstance(row, dict) and isinstance(row.get("id"), str) and row["id"]
                       and isinstance(row.get("name"), str) and row["name"]
                       and row.get("kind") in ("event", "map") and row.get("damage") in ("real", "virtual")
                       and all(isinstance(row.get(k), list) for k in ("aliases", "tips", "bonus_swords"))
                       for row in guide["entries"])):
        raise ValueError("攻略资料格式不对")
    if len({row["id"] for row in guide["entries"]}) != len(guide["entries"]):
        raise ValueError("攻略编号重复")
    events = data["events_meta.json"]
    if not isinstance(events, dict) or not events or not all(
        isinstance(v, dict) and isinstance(v.get("mechanics"), str) and v["mechanics"]
        for v in events.values()
    ):
        raise ValueError("活动资料格式不对")
    swords = data["swords.json"]
    if not isinstance(swords, dict) or swords.get("_schema_version") != "1.0":
        raise ValueError("刀帐版本不兼容")
    chars = swords.get("chars")
    original = json.loads((base_swords or BUNDLE_ROOT / "touken/data/swords.json").read_bytes())["chars"]
    # 旧刀的身份和属性也用于名单保护。变更已有条目需随软件验证。
    if not isinstance(chars, dict) or any(chars.get(k) != v for k, v in original.items()):
        raise ValueError("内置刀帐条目发生变化，请随软件更新")
    seen = set()
    books = set()
    for key, row in chars.items():
        if (not re.fullmatch(r"touken_[0-9]{3}_.+", key) or not isinstance(row, dict)
                or type(row.get("book_number", 0)) is not int
                or not all(isinstance(row.get(k), str) and row[k] for k in ("name", "name_zh", "type"))
                or row.get("rarity") not in range(1, 6) or row.get("slots") not in range(1, 4)):
            raise ValueError("刀帐条目格式不对")
        number = int(key.split("_")[1])
        book = row.get("book_number", number)
        if not number or number in seen or book in books:
            raise ValueError("刀帐编号冲突")
        seen.add(number)
        books.add(book)


def read_pack(raw: bytes, revision: str, base_swords: Path | None = None) -> Snapshot:
    from PIL import Image

    if len(raw) > MAX_SIZE or not re.fullmatch("[0-9]{14}", revision):
        raise ValueError("资料包大小或版本异常")
    datetime.strptime(revision, "%Y%m%d%H%M%S")
    result = Snapshot(revision)
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        names = z.namelist()
        if (len(names) != len(set(names)) or len(names) > 1500
                or sum(i.file_size for i in z.infolist()) > MAX_SIZE * 2):
            raise ValueError("资料包清单异常")
        if z.read("version.txt").decode() != f"{CURRENT_VERSION}/{revision}":
            raise ValueError("资料包不适用于当前软件")
        result.tables = {name: z.read(name) for name in TABLES}
        _check_tables(result.tables, base_swords)
        for name in sorted(set(names) - set(TABLES) - {"version.txt"}):
            match = _PORTRAIT.fullmatch(name)
            if not match or z.getinfo(name).file_size > 512 * 1024:
                raise ValueError("资料包中有不支持的文件")
            png = z.read(name)
            with Image.open(io.BytesIO(png), formats=["PNG"]) as image:
                if max(image.size) > 1024:
                    raise ValueError("头像尺寸过大")
                image.verify()
            result.portraits.setdefault(int(match[1]), png)
        if not result.portraits:
            raise ValueError("缺少头像资料")
    return result


@lru_cache(maxsize=1)
def current() -> Snapshot:
    fallback = False
    for path in sorted(ROOT.glob("*.zip"), reverse=True):
        match = _FILENAME.fullmatch(path.name)
        if not match:
            continue
        try:
            if path.is_symlink() or path.stat().st_size > MAX_SIZE:
                raise ValueError("资料文件异常")
            raw = path.read_bytes()
            if hashlib.sha256(raw).hexdigest() != match[2]:
                raise ValueError("资料文件不完整")
            snapshot = read_pack(raw, match[1])
            snapshot.fallback = fallback
            return snapshot
        except Exception:
            # 不完整或不兼容时只读上一份，全部不可用就回到内置。
            fallback = True
    return Snapshot(fallback=fallback)


def table(name: str, default: Path):
    raw = current().tables.get(name)
    return json.loads(raw if raw is not None else default.read_bytes())


def install(raw: bytes, revision: str, sha256: str):
    if hashlib.sha256(raw).hexdigest() != sha256:
        raise ValueError("资料包校验失败")
    read_pack(raw, revision)
    if revision <= current().revision:
        raise ValueError("资源版本没有更新")
    ROOT.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=ROOT) as staging:
        tmp = Path(staging) / "checked.zip"
        tmp.write_bytes(raw)
        if hashlib.sha256(tmp.read_bytes()).hexdigest() != sha256:
            raise ValueError("写入校验失败")
        tmp.replace(ROOT / f"{revision}-{sha256}.zip")
    current.cache_clear()
