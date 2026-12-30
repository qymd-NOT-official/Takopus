"""只读核对日服刀帐。用 python -m scripts.check_sword_catalog 本地资料.json，不写入游戏或名册。"""
import argparse
import csv
import json
from pathlib import Path

from touken import sword_db


# 已核对的日服极番号。不能靠「初的下一号」判断是否已开放，也不能套到国服。
KNOWN_EXTREMES = {
    *range(4, 107, 2), 111, *range(115, 126, 2), *range(129, 188, 2),
    191, 193, 195, 197,
}
TYPES = {1: "短刀", 2: "脇差", 3: "打刀", 4: "太刀", 5: "大太刀",
         6: "槍", 7: "薙刀", 10: "剣"}


def check_catalog(table):
    if not isinstance(table, str) or not table.strip():
        raise ValueError("缺少刀帐资料")
    issues = []
    seen = set()
    bases = set()
    for row in csv.reader(table.splitlines(), quotechar="'", strict=True):
        if not row:
            continue
        number = int(row[0])
        if number > 900:  # 900 是刀帐〇番。更高的助战和敌方编号不纳入。
            continue
        if number <= 0 or number in seen or len(row) < 35 or not row[2].strip():
            raise ValueError(f"刀帐编号 {number} 重复或资料不全")
        seen.add(number)
        base, name, stage = int(row[1]), row[2], row[4]
        title = f"{number} {name}"
        if stage == "2" and number not in KNOWN_EXTREMES:
            issues.append(f"新增极化 {title}（初 {base}）")
        if stage == "0" and base == number:
            bases.add(number)
        elif stage not in ("1", "2") or base == number:
            issues.append(f"形态待核对 {title}")
            continue
        entry = sword_db.find_by_id(base)
        kind = TYPES.get(int(row[6]))
        if not entry:
            if stage == "0":
                issues.append(f"新增刀剑 {title} {kind or '未知刀种'} {row[8]}花 {row[34]}槽")
            else:
                issues.append(f"缺少基础编号 {base}（{title}）")
            continue
        key, info = entry
        if "book_number" in info and (len(row) <= 43 or row[43] != str(info["book_number"])):
            issues.append(f"刀帐番号待核对 {title}")
        if info["name"] != name:
            issues.append(f"同号异名 {title}（名册为 {info['name']}）")
            continue
        match = sword_db.find_game_sword(number)
        if not match or match[0] != key or match[2] != ("kiwame" if stage == "2" else "normal"):
            issues.append(f"形态映射待核对 {title}")
        if stage == "0":
            fields = {"type": kind, "rarity": int(row[8]), "slots": int(row[34])}
            for field, value in fields.items():
                if info.get(field) != value or not value:
                    issues.append(f"资料待核对 {title} {field} {info.get(field)} → {value}")
            if not info.get("name_zh") or (info["name_zh"] == name and any(
                    "ぁ" <= ch <= "ヿ" for ch in name)):
                issues.append(f"译名待核对 {title}（暂用原名）")
    if not bases:
        raise ValueError("没有常规刀剑，请检查资料版本")
    expected = {int(key.split("_")[1]) for key in sword_db.all_swords()}
    for number in sorted((expected - bases) | (KNOWN_EXTREMES - seen)):
        issues.append(f"本期资料未见 {number}，保留原记录")
    return issues


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    args = parser.parse_args()
    try:
        data = json.loads(args.source.read_text(encoding="utf-8-sig"))
        issues = check_catalog(data.get("SwordMaster") if isinstance(data, dict) else None)
    except (ValueError, OSError, csv.Error):
        parser.error("无法核对，请检查本地刀帐资料是否完整、格式是否匹配")
    print(f"刀帐待核对 {len(issues)} 项")
    for issue in issues:
        print(issue)


if __name__ == "__main__":
    main()
