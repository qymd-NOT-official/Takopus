"""Compile a one-off CN commission without editing workflows or schedules."""
import time

from . import daily_chores, daily_progress, delegation_limits, scheduled_gameplay, scheduler, workflow, workflow_preflight
from .day_conductor import _digest
from .task_parameters import expedition_routes, expedition_snapshot

ID = "builtin-delegation"
GOALS = {"daily", "event", "training", "expedition"}
CHORES = {"signin", "free_gift", "practice", "naihanka", "forge", "dismantle", "synthesize"}
FINISH = {"inbox_supplies", "inbox_scan", "snapshot", "ledger_sync"}


def _dispatch_board(routes, managed, reservations, skip, koban, budget, outlook):
    by_team = {route["team_no"]: route for route in routes}
    rows = []
    for team in range(2, 6):
        if team in by_team:
            route = by_team[team]
            code = route["map_code"]
            rows.append(dict(team=team, destination=f"{code} {route['map_name']}",
                             minutes=(scheduler.find_map(code) or {}).get("duration_min"),
                             preset=bool(route.get("formation_id")), sakura=route["sakura_before_dispatch"]))
            continue
        if team in managed:
            reason = "独立排班负责"
        elif team in skip:
            reason = "本次指定不派"
        elif team in reservations:
            reason = "留给" + "、".join(reservations[team])
        elif not koban:
            reason = "常用安排未启用"
        elif budget and team == budget["team"]:
            reason = "留给秘宝之里"
        elif not outlook:
            reason = "预算待确认"
        elif outlook.get("gap") == 0:
            reason = "现钱够用"
        else:
            reason = outlook.get("reasons", {}).get(team, "未分配小判路线")
        rows.append(dict(team=team, reason=reason))
    return rows


def _event_sources():
    from touken.advisor import load_event_cards
    from touken.runtime_paths import STATUS_DIR
    try:
        calendar, _ = workflow_preflight._cached_calendar()
    except (OSError, ValueError, KeyError):
        calendar = {}
    return load_event_cards(STATUS_DIR), calendar.get("announcements", [])


def current_event():
    cards, announcements = _event_sources()
    opened = []
    for kind in ("osaka", "hyakki", "edocastle", "raid", "hanafuda"):
        window = scheduled_gameplay.event_window(kind, cards, announcements, time.time())
        if window and window["event_key"] != "permanent":
            opened.append((kind, window["event_key"]))
    return opened[0] if len(opened) == 1 else None


def build(options, *, approved=None, completed_expedition=None):
    from .honor_advice import advice as honor_advice
    from .server import _bool, _i, _load_panel_settings, _resolve_team
    if not isinstance(options, dict):
        raise ValueError("请重新选择委托")
    goals = options.get("goals", [])
    if not isinstance(goals, list) or any(not isinstance(k, str) or k not in GOALS for k in goals):
        raise ValueError("委托项目无效")

    def number(key, default, limit=99):
        value = options.get(key, default)
        if type(value) is not int or not 1 <= value <= limit:
            raise ValueError(f"请填写 1 到 {limit} 之间的整数")
        return value

    daily = "daily" in goals
    saved = _load_panel_settings().get("params", {})
    source = workflow.find_preset(workflow.DAILY_PRESET_ID) if daily else {}
    nodes = (source or {}).get("nodes", [])
    # 未保存过偏好的旧预设沿用原委托默认值。单独委托活动不受日课勾选影响。
    disabled = {row["id"] for row in ((source or {}).get("daily_ui") or {}).get("rows", [])
                if row.get("enabled") is False}
    daily_yosari = daily and "yosari" not in disabled
    yosari_auto = False
    daily_event = daily and "activity" not in disabled
    chores = [dict(n, params=dict(n["params"])) for n in nodes if n["type"] in CHORES]
    matchup = options.get("autoPractice") == "matchup"
    auto_practice = options.get("autoPractice") is True or matchup
    practice_slots = []
    finish = [n for n in nodes if n["type"] in FINISH]
    plan = [{"type": k, "params": {}} for k in ("boot_emulator", "login")]
    battles, reservations, identities = [], {}, []
    details = {key: [] for key in GOALS}
    warnings = []
    dispatch_choices = []
    dispatch_board = []
    training_maps = []
    route_advice = None
    guard_menu = {} if approved is None else None
    floor_advice = None
    targets = []

    def reserve(settings, purpose, default=3, *, practice=False):
        team, formation, error = _resolve_team(settings, default)
        if error or team not in range(1, 6):
            raise ValueError(error or "请检查出阵部队")
        reservations.setdefault(team, []).append(purpose)
        if formation:
            identities.append(formation)
        elif practice:
            from touken.practice_advice import preview
            return preview(team)
        return f"部队{team}" + (f" · 换成{formation['name']}" if formation else "")

    for node in chores + finish:
        kind, params = node["type"], node["params"]
        label = workflow.NODE_REGISTRY[kind]["label"]
        if kind == "practice":
            params.pop("practice_pool", None)
            params.pop("practice_matchup", None)
            if auto_practice:
                # 保留原队的远征占位，避免切到自动演练后多派一队。
                original, _, error = _resolve_team(params, 2)
                if not error and original in range(2, 6):
                    reservations.setdefault(original, []).append("演练")
                params.pop("team_no", None)
                practice_slots.append((len(details["daily"]), params))
            else:
                label += " · " + reserve(params, "演练", 2, practice=True)
        if kind == "forge":
            target = daily_chores.forge_target(params)
            label += f" · 今日目标 {target} 振" if target else " · 请检查次数"
            if params.get("event_recipe"):
                label += " · 只用限锻配方"
            elif (params.get("prefer_event_recipe") is True and not params.get("single_speedup")
                  and params.get("forge_limited") != "true"):
                label += " · 有限锻时用活动公式，否则用日常配方"
        details["daily"].append(label)
    if daily_yosari:
        y = next((n["params"] for n in nodes if n["type"] == "yosari"), None)
        if y is None:
            legacy = next((n["params"] for n in nodes if n["type"] == "daily_sortie"
                           and n["params"].get("sortie_mode") == "yosari"), None)
            y = ({**legacy, "map_no": legacy.get("yosari_map_no", 1)} if legacy
                 else saved.get("yosari", {}))
        y = {**y, "runs": 3, "auto_refill": False}
        y.pop("delegate_fallback", None)
        y.pop("delegate_reserved", None)
        yosari_auto = not str(y.get("team_no", "")).startswith("preset:") and str(y.get("map_no")) in ("3", "4")
        if options.get("yosariTeam") is not None:
            y["team_no"] = number("yosariTeam", 3, 5)
        elif yosari_auto:
            y["delegate_fallback"] = True
        battles.append({"type": "yosari", "params": y})
        team_label = reserve(y, "异去")
        if options.get("yosariTeam") is not None:
            team_label = "只用" + team_label
        elif yosari_auto:
            team_label = "优先" + team_label
        details["daily"].insert(len(chores), f"异去 1-{y.get('map_no', 1)} · {team_label} · 今日目标 3 次")

    if approved is not None and not isinstance(approved, dict):
        raise ValueError("请刷新委托预览")
    event = current_event() if approved is None else approved.get("event")
    if event is not None:
        if (not isinstance(event, (tuple, list)) or len(event) != 2
                or event[0] not in ("osaka", "hyakki", "edocastle", "raid", "hanafuda")
                or not isinstance(event[1], str)):
            raise ValueError("活动信息无效，请刷新预览")
        event = tuple(event)
    count = max(6 if daily_event else 0, number("eventRuns", 6) if "event" in goals else 0)
    event_name = workflow.NODE_REGISTRY[event[0]]["label"] if event else ""
    from . import hanafuda_goal
    from touken import advisor, telemetry
    from touken.runtime_paths import STATUS_DIR
    card = advisor.load_event_cards(STATUS_DIR).get("秘宝之里") or {}
    flower = None
    harvest = bool(event and event[0] == "hanafuda" and card.get("reward_steps"))
    use_party = options.get("flowerLineup", False)
    if type(use_party) is not bool or (use_party and not (harvest and count)):
        raise ValueError("临时编队只用于本次秘宝之里委托，请重新预览")
    party = party_note = party_order = None
    can_party = False
    rotation = options.get("flowerRotation")
    if rotation is not None and (type(rotation) is not int or rotation not in (0, 5, 10, 20)
                                 or not harvest or "event" not in goals):
        raise ValueError("请重新选择秘宝之里的队长轮换方式")
    saved_rotation = None
    koban = "expedition" in goals and options.get("kobanDispatch") is True
    if (approved is None or (koban and completed_expedition is None)) and card.get("reward_steps"):
        flower = hanafuda_goal.preview(telemetry.get_telemetry_store(), card, time.time(),
                                        saved.get("hanafuda", {}).get("difficulty", 4))
    if options.get("flowerTickets") and not (harvest and "event" in goals):
        raise ValueError("当前委托没有开放的秘宝之里，请清除补票上限")
    mode = options.get("eventMode", "extra") if "event" in goals else "extra"
    if mode not in ("today", "extra"):
        raise ValueError("请选择活动次数的计算方式")
    can_total = bool(event and event[0] in ("hyakki", "hanafuda"))
    total = mode == "today"
    target = count if total else None
    scope = None
    blocked = False
    if total and not can_total:
        blocked = True
        count = 0
        warnings.append("当前活动暂不支持今天合计，请改选本次再打。")
    progress_nodes = list(battles)
    if can_total and count:
        progress_nodes.append({"type": event[0], "params": {}})
    if approved is not None:
        progress = []
        if total and can_total:
            cap = approved.get("eventRuns")
            if type(cap) is not int or not 0 <= cap <= count:
                raise ValueError("活动次数已变化，请刷新预览")
            count = cap
    elif total and can_total:
        progress, scope = daily_progress.snapshot(progress_nodes, target=target, event_key=event[1])
        remaining = progress[-1]["remainingMax"]
        count = remaining or 0
        if remaining is None:
            warnings.append(f"无法核对本丸今天的{event_name}进度，已略过活动。可选「本次再打」指定次数。")
            details["event"].append(f"{event_name} · 今日进度未确认，暂不出阵")
            blocked = set(goals) == {"event"}
        elif remaining == 0:
            details["event"].append(f"{event_name} · 今天已达标，只检查任务奖励")
    else:
        progress = daily_progress.preview(progress_nodes)
    estimate = 0
    if event and count:
        kind = event[0]
        params = scheduled_gameplay.merged_params(kind, saved.get(kind, {}))
        params.update(runs=count, auto_refill=False, use_koban_refill=False, auto_buy_ticket=False)
        if harvest:
            number_team, preset_team, error = _resolve_team(params, 3)
            can_party = not error and not preset_team and _i(params, "difficulty", 4) == 4
            if use_party:
                if not can_party:
                    raise ValueError("临时编队需要选超难和一个部队编号，不能同时套用已保存的预设")
                if approved is None:
                    from .flower_party import preview
                    party, party_order, party_note = preview(number_team)
                else:
                    party = approved.get("flowerParty")
                    if not isinstance(party, dict) or party.get("team") != number_team:
                        raise ValueError("临时编队已变化，请重新预览")
                params["team_no"] = number_team
            saved_rotation = (_i(params, "rotate_captain_margin", 10)
                              if _bool(params.get("rotate_captain")) else 0)
            if rotation is not None:
                params["rotate_captain"] = rotation > 0
                if rotation:
                    params["rotate_captain_margin"] = rotation
            goal = hanafuda_goal.settings(card, options, count)
            if goal["tickets"]:
                from uuid import uuid4
                goal["budget"] = uuid4().hex if approved is None else approved.get("flowerBudget")
                if not isinstance(goal["budget"], str) or len(goal["budget"]) != 32:
                    raise ValueError("请重新核对本次补票额度")
            params.update(flower_goal=goal, use_koban_refill=bool(goal["tickets"]))
        if kind == "hyakki":
            params["auto_equip"] = True
        team = "部队1" if kind == "hyakki" else reserve(params, event_name)
        if kind == "osaka":
            params.update(select_floor=True, target_floor=number("floor", 1))
            team += f" · 地下{params['target_floor']}层"
        battles.append({"type": kind, "params": params})
        if kind == "hyakki":
            team += " · 用库存补空位"
        estimate = count
        if can_total and daily_event and not total and progress:
            estimate = max(progress[-1]["remainingMax"] if progress[-1]["remainingMax"] is not None else 6,
                           number("eventRuns", 6) if "event" in goals else 0)
        line = f"{event_name} · {team} · 最多 {estimate} 次"
        if harvest:
            margin = saved_rotation if rotation is None else rotation
            line += f" · 累计 {goal['target']:,} 玉即停"
            line += f" · 队员气力比队长低至少 {margin} 点时轮换" if margin else " · 固定队长"
            if goal["tickets"]:
                line += f" · 最多补 {goal['tickets']} 张（{goal['tickets'] * goal['price']:,} 小判）"
        details["event"].append(line)
        if kind == "osaka" and approved is None:
            from .formation_preview import flower_advice, recent_troops
            from touken import game_sword_archive
            from touken.battlefield import Battlefield
            from .relief_advice import osaka_floor_advice, relief_notes
            state = game_sword_archive.read_archive(None) or {}
            gear = recent_troops(state.get("complete_at", 0))
            floor_advice = osaka_floor_advice(state, params, gear)
            details["event"].extend(flower_advice(params, state=state, gear=gear))
            if honor := honor_advice(params, state=state, osaka=True):
                details["event"].append(honor)
            pinned = options.get("trainIds") if "training" in goals else []
            details["event"].extend(relief_notes(
                state, params,
                Battlefield(place="屋外", time="昼"), osaka=True,
                targets=pinned if isinstance(pinned, list) else []))
    elif count:
        warnings.append("暂时无法确认唯一可跑的活动。" +
                        ("请先取消活动勾选。" if "event" in goals else "日课会略过活动。"))
    release = {"approved": options.get("releaseBench")}
    training_issue = None
    if "training" in goals:
        params = scheduled_gameplay.merged_params("sortie", saved.get("sortie", {}))
        params.update(team_no=number("team", 3, 5), chapter=number("chapter", 1, 8),
                      map_no=number("map", 4, 4), runs=number("loops", 1))
        params.pop("training_party", None)
        targets = options.get("trainIds", [])
        notes = []
        if targets != []:
            from .training_plan import _maps, recommend
            training_maps = sorted({entry["chapter"] for entry in _maps()})
            try:
                busy = set(reservations) | ({1} if event and count and event[0] == "hyakki" else set())
                train_mode = options.get("trainMode", "full")
                retreat = options.get("trainRetreat")
                if retreat is not None:
                    if type(retreat) is not bool:
                        raise ValueError("请选择是否在王点前撤退")
                    params["retreat_before_boss"] = retreat
                recommendation, notes = recommend(
                    targets, busy, auto_equip=params.get("auto_equip", True) in (True, "true", "1", "on", "yes"),
                    horses=options.get("trainHorses") is True, gear_details=details.setdefault("equipment", []),
                    release=release, pinned_team=options.get("trainTeam"),
                    pinned_chapter=1 if train_mode == "pair" else options.get("trainChapter"),
                    guard_pins=options.get("trainGuards"),
                    guard_menu=guard_menu, mode=train_mode,
                    retreat=_bool(params.get("retreat_before_boss")))
                records = options.get("trainRecords", [])
                if (not isinstance(records, list) or any(type(n) is not int or n not in range(2, 6) for n in records)):
                    raise ValueError("练级记录只能选记录二至五")
                if records:
                    recommendation["training_party"]["records"] = sorted(set(records))
                    notes = [s.replace("临时解散本队，重编两振", "优先用记录换队，无匹配时临时解散本队、重编两振")
                             for s in notes]
                    notes.append("允许使用部队记录 " + "、".join(map(str, sorted(set(records)))) +
                                 "，已有玩家记录时跳过，按原流程换人。")
                params.update(recommendation)
                if not _bool(params.get("retreat_before_boss")):
                    notes.append("路线允许进王，可能增加战损和检非违使进度。")
            except ValueError as exc:
                blocked = True
                training_issue = str(exc)
                warnings.append(str(exc))
        elif approved is None:
            from .formation_preview import training_advice
            notes = training_advice(params)
        if not targets or "training_party" in params:
            battles.append({"type": "sortie", "params": params})
            details["training"].append(f"合战场 {params['chapter']}-{params['map_no']} · {reserve(params, '练级')} · {params['runs']} 圈")
            details["training"].extend(notes)
            if approved is None:
                from .training_routes import compare
                route_advice = compare(params)
                from .combat_preview import describe
                matchup = describe(params)
                if matchup:
                    details["training"].append(matchup)
                if honor := honor_advice(params):
                    details["training"].append(honor)
                from touken.sortie_experience import preview
                measured = preview(params, _bool(params.get("retreat_before_boss")))
                if measured:
                    details["training"].append(measured)
                if (params["chapter"], params["map_no"]) == (8, 2):
                    warnings.append("8-2 本次不会在桥前自动撤退。想走不过桥路线，请手动操作。")
                elif (params["chapter"], params["map_no"]) == (8, 3):
                    warnings.append("8-3 本次不会在玉钢点前自动撤退。想提前回城，请手动操作。")
    from . import koban_outlook
    goal_budget = None
    reserve_cash = options.get("reserveCash", 1_000_000)
    if flower and type(reserve_cash) is int and 0 <= reserve_cash <= 100_000_000:
        activity_team, preset_team, error = _resolve_team(saved.get("hanafuda", {}), 3)
        if not error and activity_team in range(1, 6):
            goal_budget = dict(reserve=reserve_cash, team=activity_team, preset=bool(preset_team),
                               end=hanafuda_goal.window(card)[1].timestamp(),
                               difficulty=saved.get("hanafuda", {}).get("difficulty", 4))
    routes = []
    if "expedition" in goals or practice_slots:
        schedule = scheduler.load_config()
        managed = scheduler.managed_teams(schedule)
    if "expedition" in goals:
        values = expedition_snapshot(schedule, saved.get("sakura", {}))
        skip = options.get("skipDispatch", [])
        if not isinstance(skip, list) or any(type(n) is not int or n not in range(2, 6) for n in skip):
            raise ValueError("请选择本次不派远征的部队")
        if koban:
            repeats = options.get("kobanRepeats", 0)
            if type(repeats) is not int or not 0 <= repeats <= 3:
                raise ValueError("每队最多续派 0 到 3 趟")
            # 本次替代常用安排，绝不沿用其刷花开关或编队预设。
            values = {"sakura_before_dispatch": False}
            if goal_budget:
                goal_budget["reservations"] = sorted(reservations)
                flower["outlook"] = koban_outlook.forecast(
                    telemetry.get_telemetry_store(), flower, goal_budget, set(reservations) | set(skip), time.time())
                departures = (flower["outlook"] or {}).get("departures", {})
                for team, code in departures.items():
                    values[f"enabled_{team}"] = True
                    values[f"map_{team}"] = code
                if repeats and departures:
                    goal_budget["repeats"] = repeats
                values["koban_goal"] = goal_budget
            if completed_expedition is not None:
                # 让位后复核原核对单。已经派出的一队此刻自然不在家，不重算已完成步骤。
                values = dict(completed_expedition)
            elif not goal_budget or not flower.get("outlook"):
                warnings.append("暂时算不出秘宝预算，本次远征只收奖励。")
        for team in range(2, 6):
            if koban and team in skip:
                dispatch_choices.append(dict(team=team, reason=""))
                continue
            if values.get(f"enabled_{team}") not in (True, "true"):
                continue
            reason = ("自动排班负责" if team in managed else
                      "留给" + "、".join(reservations[team]) if team in reservations else "")
            dispatch_choices.append(dict(team=team, reason=values[f"map_{team}"] if koban else reason))
        for team in set(reservations) | managed | set(skip):
            values[f"enabled_{team}"] = False
        routes = expedition_routes(values, scheduler.find_map, set())
        dispatch_board = _dispatch_board(routes, managed, reservations, skip, koban, goal_budget,
                                         (flower or {}).get("outlook"))
        details["expedition"].append("收取归来奖励")
        if koban:
            if routes and repeats:
                details["expedition"].append(
                    f"小判远征归来自动收取，首趟之外每队原图最多再派 {repeats} 趟，最后一趟归来也照收。够钱就不续，不刷花、不换队")
            else:
                details["expedition"].append("小判远征只派首趟，收取后按缺口减派，不刷花、不换队" if routes
                                             else "本次不加派小判远征")
        for route in routes:
            if route.get("formation_id"):
                route_team, formation, error = _resolve_team({"team_no": "preset:" + route["formation_id"]})
                if error or route_team != route["team_no"]:
                    raise ValueError(error or "远征预设的目标部队已变化，请检查常用安排")
                identities.append(formation)
            label = (route["map_code"] + " " if koban else "") + route["map_name"]
            details["expedition"].append(f"部队{route['team_no']} · {label}" +
                                          (" · 使用预设编队" if route.get("formation_id") else ""))
        plan.append({"type": "expedition", "params": values})
    if practice_slots:
        pool = sorted({2, 3, 4, 5} - managed - {r["team_no"] for r in routes})
        for position, params in practice_slots:
            params["practice_pool"] = pool
            if matchup:
                params["practice_matchup"] = True
            mode = "选队和阵形" if matchup else "选队"
            details["daily"][position] += (f" · 按对手{mode} · 部队" + "、".join(map(str, pool))
                                           if pool else " · 无空闲队，跳过")
    if daily_yosari and y.get("delegate_fallback"):
        from .formation_preview import _reserved
        reserved = _reserved(plan + battles[1:], False)
        y["delegate_reserved"] = sorted(reserved - {0})
        details["daily"][len(chores)] += " · 原队受阻时自动借队，临时换人后归还"
    if not koban and flower and goal_budget:
        busy = set(reservations) | {r["team_no"] for r in routes}
        if "expedition" in goals:
            busy.update(skip)
        flower["outlook"] = koban_outlook.forecast(
            telemetry.get_telemetry_store(), flower, goal_budget, busy, time.time())
    plan.extend(chores + battles)
    if goals:
        plan.append({"type": "task_rewards", "params": {}})
    plan.extend(finish)
    preset = {"id": ID, "name": "本次委托", "nodes": workflow.normalize_nodes(plan),
              "daily_mode": daily, "after": "none"}
    limits = approved
    if limits is None:
        recorded = daily_chores.recorded() if daily else {}
        if daily_yosari:
            recorded["yosari"] = progress[0]["confirmed"] or 0
        if can_total and (total or daily_event):
            recorded[event[0]] = progress[-1]["confirmed"] or 0
        limits = dict(day=delegation_limits.day_start(time.time()), recorded=recorded,
                      event=list(event) if event and (count or total) else None,
                      eventRuns=count, login=int(scope[1]) if scope and scope[1] else None,
                      extra=number("eventRuns", 6) if not total and "event" in goals else 0,
                      target=target if total else (6 if daily_event and can_total else None))
        if harvest and count and goal["tickets"]:
            limits["flowerBudget"] = goal["budget"]
        if party:
            limits["flowerParty"] = party
    if bool(limits.get("flowerParty")) != bool(party):
        raise ValueError("临时编队已变化，请重新预览")
    signature = _digest([preset, identities, options, limits])
    # 只把实际编入委托的安排放进确认单，原队诊断和控花建议单独展示。
    daily_end = len(details["daily"]) - len(finish)
    training_review = details["training"] if targets else details["training"][:1]
    if training_review and guard_menu and guard_menu.get("reason"):
        route = "王点前撤退。" if guard_menu["retreat"] else ""
        training_review = [*training_review, route + guard_menu["reason"]]
    review = [
        ("远征", details["expedition"]),
        ("日课", details["daily"][:daily_end]),
        ("活动", details["event"][:1] + (["临时编队 · " + "、".join(party_order), party_note] if party_order else [])),
        ("练级", training_review),
        ("收尾", ["检查任务角标，有奖励再领", *details["daily"][daily_end:]] if goals else []),
    ]
    advice = dict(event=details["event"][1:], training=[] if targets else details["training"][1:])
    return preset, dict(signature=signature, details=details, warnings=warnings, advice=advice,
                        review=[dict(title=k, lines=v) for k, v in review if v],
                        guardMenu=guard_menu or None, routeAdvice=route_advice,
                        trainingIssue=training_issue,
                        dispatchChoices=dispatch_choices, dispatchBoard=dispatch_board,
                        trainingMaps=training_maps, floorAdvice=floor_advice,
                        releaseOption=release.get("option"),
                        dailyYosari=daily_yosari, dailyEvent=daily_event,
                        yosariAutoAvailable=yosari_auto,
                        dailyKinds=[n["type"] for n in chores] + (["yosari"] if daily_yosari else []),
                        dailyPractice=any(n["type"] == "practice" for n in chores),
                        progress=progress, canTotal=can_total, todayTarget=target, limits=limits,
                        estimatedEventRuns=estimate, savedFlowerRotation=saved_rotation,
                        canFlowerLineup=can_party, flowerPartyNote=party_note, flowerPartyOrder=party_order,
                        flower=flower, harvest=harvest, eventName=event_name, osaka=bool(event and event[0] == "osaka"),
                        ready=not blocked and bool(goals) and ("event" not in goals or bool(event)))


def verified(params):
    resume = params.get("workflow_resume") or {}
    done = (resume.get("nodes") or [])[:resume.get("next_index", 0)]
    completed = next((node["params"] for node in done if node["type"] == "expedition"), None)
    preset, summary = build(params.get("choices"), approved=params.get("limits"), completed_expedition=completed)
    if not summary["ready"] or params.get("signature") != summary["signature"]:
        raise ValueError("委托内容有变化，请刷新预览再委托")
    return preset
