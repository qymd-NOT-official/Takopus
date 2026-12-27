"""国服练级预览。只使用快照，不触发游戏同步或变更出阵参数。"""
import sqlite3
from datetime import datetime

from touken import game_sword_archive
from touken.combat_forecast import forecast
from touken.combat_equipment import compare_slots, comparison_note
from touken.enemy_archive import build_enemy_archive
from touken.telemetry import get_telemetry_store
from .lineup_equipment import archived_equipment


def preview(params, *, store=None):
    chapter, field = params["chapter"], params["map_no"]
    if (chapter, field) not in ((1, 1), (5, 4), (8, 2)):
        return None
    state = game_sword_archive.read_archive(store) or {}
    team = ((state.get("formation") or {}).get("teams") or {}).get(str(params["team_no"])) or {}
    plan = params.get("training_party") or {}
    slots = team.get("slots") or {}
    order = plan.get("after") or [slots.get(k) for k in "123456"]
    ids = [str(s) for s in order if s]
    if not ids or len(ids) != len(set(ids)) or team.get("home") is False:
        return None
    rows = [(state.get("swords") or {}).get(s, {}) for s in ids]
    store = store or get_telemetry_store()
    nodes = build_enemy_archive(store, server="cn", limit=100, location_filter={
        "mode": "sortie", "chapter": chapter, "field": field, "powerful": None})["nodes"]
    if not nodes:
        return None
    stock = archived_equipment(state, store.db_path) or []
    equipment = {str(item["serial_id"]): item["equip_id"] for item in stock}
    rule = "8-2" if chapter == 8 else "ordinary"
    data = forecast(rows, equipment, nodes, rule)
    if stock:
        compare_slots(data, rows, state["swords"], stock, nodes, rule, opening=(chapter, field) == (5, 4))
    data.update(chapter=chapter, field=field, observed_at=state.get("updated_at"))
    return data


def describe(params):
    try:
        data = preview(params)
    except (sqlite3.Error, OSError, KeyError, ValueError, TypeError):
        return None
    if not data or not data["members"]:
        return None
    # 最快的几振中优先显示能在更多历史编成中领先者。
    lead = max(data["members"], key=lambda m: (m["faster"], m["battles"]))
    armor = ""
    armored = [m for m in data["members"] if m.get("armored")]
    if armored:
        weakest = min(armored, key=lambda m: m["clears_slot"] / m["armored"])
        if weakest["clears_slot"] < weakest["armored"]:
            armor = (f"。{weakest['name']} 对上其中 {weakest['armored'] - weakest['clears_slot']} "
                     "场的部分敌刀，一击可能打不空一格刀装")
        elif len(armored) == len(data["members"]):
            armor = "。按伤害下限，参与试算的每振刀都够一击打空一格刀装"
    when = datetime.fromtimestamp(data["last_seen"]).strftime("%Y-%m-%d")
    return (f"白刃试算 · {lead['name']} 在 {lead['faster']}/{lead['battles']} 场机动高于全部敌刀"
            f"{armor}。按上次同步的气力和现装，可算 {len(data['members'])}/{data['slots']} 振，"
            f"最近敌情 {when}。" + (comparison_note(data) or ""))
