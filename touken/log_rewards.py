"""简明日志的本次收获，只按同服任务编号归集。"""
import json

from .drop_stats import _DROP_SOURCES
from .first_get import first_names
from .sword_archive import _portrait_no


def log_rewards(store, run_ids, *, server="cn"):
    ids = list(dict.fromkeys(r for r in run_ids if r))[:24]
    if not ids:
        return {}
    marks = ",".join("?" for _ in ids)
    rows = store._conn().execute(f"""
        SELECT run_id, event_type, payload FROM events
        WHERE run_id IN ({marks}) AND event_type IN
            ('resource.change','forge.collected','sword.obtained',
             'hanafuda.run_completed','raid.round_completed','sortie.experience')
        ORDER BY id
    """, ids)
    results = {}
    for run, kind, raw in rows:
        try:
            data = json.loads(raw)
        except (ValueError, TypeError):
            continue
        if not isinstance(data, dict):
            continue
        portrait = None
        amount = 1
        if kind == "resource.change":
            if data.get("attribution") != "confirmed":
                continue
            label, amount = data.get("resource"), data.get("delta")
        elif kind == "hanafuda.run_completed":
            label, amount = "玉", data.get("tama")
        elif kind == "raid.round_completed":
            if server != "jp":
                continue
            report = data.get("training")
            if isinstance(report, dict) and report.get("status") == "confirmed":
                xp = report.get("effective")
                if type(xp) is int and xp > 0:
                    entry = results.setdefault(run, {}).setdefault(
                        ("sortie.experience", "有效经验", None),
                        dict(label="有效经验", portrait=None, amount=0, sword=False))
                    entry["amount"] += xp
            names = data.get("first_get")
            if isinstance(names, list):
                for name in names:
                    if isinstance(name, str) and name:
                        results.setdefault(run, {})[("first", name)] = dict(
                            label=f"图鉴 +1 · {name}", amount=1, portrait=None, sword=True, first=True)
            label, amount = "御岁魂", data.get("shells")
        elif kind == "sortie.experience":
            label, amount = "有效经验", data.get("effective")
        else:
            for name in first_names(data):
                group = results.setdefault(run, {})
                group[("first", name)] = dict(label=f"图鉴 +1 · {name}", amount=1,
                                              portrait=None, sword=True, first=True)
            sword = data.get("sword_id")
            if kind == "sword.obtained":
                if data.get("source") not in _DROP_SOURCES:
                    continue
                prefix = "掉落"
                if type(sword) is int and sword > 0:
                    portrait = sword
            else:
                prefix = "出炉"
                if isinstance(sword, str):
                    portrait = _portrait_no({"sword_catalog_id": sword}, "normal")
            if not data.get("name"):
                continue
            label = f"{prefix} {data['name']}"
        if not isinstance(label, str) or not label or type(amount) is not int or not amount:
            continue
        group = results.setdefault(run, {})
        key = (kind, label, portrait)
        item = group.setdefault(key, dict(label=label, portrait=portrait, amount=0,
                                          sword=kind in ("forge.collected", "sword.obtained")))
        item["amount"] += amount
    return {run: [i for i in group.values() if i["amount"]] for run, group in results.items()}
