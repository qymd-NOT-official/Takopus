"""修行试算。只继承超过修行等级的经验，已极化的记录不再扣门槛。

https://touken.youzu.com/guide/5117741.html
https://wikiwiki.jp/toulove/経験値/レベルアップに必要な経験値
逐级累计值按极 1～35 共用段和 36～99 分段。剑暂参照大太刀曲线。
"""
from bisect import bisect_right
from functools import lru_cache
import json
from pathlib import Path

from . import sword_db

_RULES = {
    "短刀": ("tanto", 60, 445300),
    "脇差": ("waki", 65, 540800), "槍": ("waki", 65, 540800),
    "薙刀": ("waki", 65, 540800),
    "太刀": ("tachi", 75, 770800),
    "大太刀": ("otachi", 80, 907800), "剣": ("otachi", 80, 907800),
}


@lru_cache(maxsize=1)
def curves():
    data = json.loads(Path(__file__).with_name("data").joinpath("kiwame_exp.json").read_text(encoding="utf8"))
    common = data.pop("common")
    return {k: common + tail for k, tail in data.items()}


def estimate(entry):
    info = sword_db.all_swords().get(entry.get("sword_catalog_id"), {})
    kind = info.get("type")
    rule = _RULES.get(kind)
    if kind == "打刀" and info.get("rarity") in (2, 3):
        rule = ("uchi3" if info["rarity"] == 2 else "uchi4", 70, 648800)
    exp, form = entry.get("exp"), entry.get("form_status")
    if not rule or type(exp) is not int or exp < 0 or form not in ("normal", "kiwame"):
        return None
    curve, level, base = rule
    carried = exp - base if form == "normal" else exp
    return dict(curve=curve, required_level=level, base=base if form == "normal" else 0,
                projected=bisect_right(curves()[curve], carried) or None, approximate=kind == "剣")


def with_estimates(archive):
    return {**archive, "exp_curves": curves(), "entries": [
        {**row, "kiwame_exp": estimate(row)} for row in archive.get("entries") or []
    ]}
