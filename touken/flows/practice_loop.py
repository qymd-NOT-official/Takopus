# -*- coding: utf-8 -*-
"""演练（演习场）的公共循环（与服务器无关）。

循环只负责编排与决策：导航 → 已有胜场统计 → 获取扫描顺序 →
逐个认对手 → _judge 判定 → 软弱评分排序 → 挑软的捏。两服共用避战偏好，
刀种名「短刀」等汉字与游戏内部 ID 两服通用，留在本层。

画面识别、点击、导航、配置和数据通道全是宿主画面适配层的钩子（国服
实现见 practice_cn.py）；本层不碰 device、config、OCR 词和像素坐标。
"""
from __future__ import annotations

from .report_judge import Verdict
from ..practice_outlook import compare

_HEISHI_ID = "touken_208_heishi_shourinken"  # 丙子椒林剑
_HAKUSAN_ID = "touken_164_hakusan_yoshimitsu"


class PracticeLoopMixin:
    """演练公共循环；UI 与数据触点全部是钩子。"""

    def practice_stream(self, dry_run: bool = True, max_wins: int = None,
                        team_no: int = None, formation_mode: str = None,
                        formation: str = None, *, confirmed_wins: int | None = None,
                        practice_pool: tuple[int, ...] | None = None,
                        practice_matchup: bool = False):
        """
        流式演练：扫描 5 个对手，逐个读取阵容，挑软柿子打

        Args:
            dry_run: True=只认人报决策，不动手（认人考试模式）
            max_wins: 赢够几场收工，默认读配置 practice.max_wins（3）
            team_no: 用部队几打，默认读配置 practice.team_no（2）
            practice_pool: 本次委托可用的现成队，逐场复核；None 沿用指定队。

        Yields:
            str: 执行状态消息
        """
        vcfg = self._practice_view_config(team_no, formation_mode, formation)
        if max_wins is None:
            max_wins = vcfg.get("max_wins", 3)

        yield f"[演练] {'认人演习' if dry_run else '真打'} 模式，目标赢 {max_wins} 场"

        commissioned = confirmed_wins is not None
        adviser = getattr(self, "_practice_adviser", None)
        auto = practice_pool is not None
        if auto and (not adviser or team_no is not None or not (commissioned or dry_run)
                     or not practice_pool or any(type(n) is not int or n not in range(2, 6)
                                                 for n in practice_pool)):
            yield "[演练] 自动选队范围无效，未开战"
            return Verdict(False, "✗ 演练选队范围无效")
        prepare = getattr(self, "_practice_prepare_team", None)
        if (commissioned or auto) and prepare:
            yield from prepare()

        # ========== 1. 导航到演练 ==========
        yield "[演练] 正在导航到演练..."
        reached = yield from self._practice_goto()
        if not reached:
            yield "[演练] 到达演练失败"
            return Verdict(False, "✗ 到达演练失败")

        # 游戏会把本轮已经打过的结果章一直留在五名对手的行末。它比本地
        # 时间/进程记录更可靠：换一批对手时，章也会自然清空。
        # 先把已有胜场算进去，避免同一刷新周期内二次触发又从 0 开始打。
        self._practice_rows = self._practice_fetch_rows()
        existing_results = self._scan_existing_results()
        existing_wins = sum(result.startswith("win")
                            for result in existing_results.values())
        if existing_results:
            yield (f"[演练] 当前刷新场已打 {len(existing_results)} 场，"
                   f"其中胜利 {existing_wins} 场")
        if commissioned and confirmed_wins > existing_wins:
            existing_wins = confirmed_wins
            yield f"[演练] 本批已确认 {existing_wins} 胜，胜章不重复计数"
        if not dry_run and existing_wins >= max_wins:
            yield f"[演练] 已有胜场 {existing_wins}/{max_wins}，无需重复挑战，收工"
            return Verdict(True, "✓ 已有胜场够数")

        # ========== 2. 列表扫描 ==========
        order = self._scan_list_order()
        yield f"[演练] 扫描顺序: {[i + 1 for i in order]}"

        # ========== 3. 先看完所有对手，再从弱到强挑选 ==========
        candidates = []
        explained_opening = False
        failed = False
        fixed_team = vcfg.get("team_no", 2) if commissioned and not auto else team_no

        def refresh_adviser():
            return adviser(pool=practice_pool) if auto else adviser(fixed_team)

        advise = refresh_adviser() if adviser and (dry_run or commissioned) else None

        def assess(members, *, recheck=False):
            verdict, reasons = self._judge(members)
            decision = None
            if (commissioned or (dry_run and advise)) and self._strength_key(members)[1] == 6 and all(
                    (m.get("level") or 0) >= 99 for m in members):
                return "躲", ["满级六极短，委托优先保胜率"], None
            if verdict == "打" and advise:
                evaluate = refresh_adviser() if recheck else advise
                decision = evaluate(members)
                if decision.team is None:
                    return "躲", [decision.reason], None
                if fixed_team is not None and decision.team != fixed_team:
                    return "躲", [f"推荐队与指定部队{fixed_team}不符"], None
                if auto and decision.team not in practice_pool:
                    return "躲", ["推荐队不在本次委托范围"], None
                reasons.append(decision.reason)
                if practice_matchup and auto:
                    reasons.append(decision.formation or "沿用日课阵形")
            return verdict, reasons, decision

        def evaluate_opponent(opponent, *, recheck=False):
            verdict, reasons, decision = assess(opponent["members"], recheck=recheck)
            team = decision.team if decision else (fixed_team or vcfg.get("team_no"))
            outlook = None
            if verdict == "打" and team and opponent.get("lineup"):
                selected = None
                if auto and practice_matchup and decision and decision.formation:
                    selected = decision.formation
                elif vcfg.get("formation_mode") != "auto":
                    selected = vcfg.get("formation")
                outlook = compare(opponent["lineup"], team, opponent["server"], selected)
                if outlook and outlook.label == "各阵吃亏":
                    verdict, reasons = "躲", [f"部队{team}在所有阵形组合下首击都吃亏"]
            return verdict, reasons, decision, team, outlook

        for row_idx in order:
            opponent = self._inspect_opponent(row_idx)
            if opponent is None:
                failed = True
                yield f"[演练] 对手{row_idx + 1}: 进情报界面失败，跳过"
                continue

            members = opponent["members"]
            verdict, reasons, _, team, outlook = evaluate_opponent(opponent)
            roster = "、".join(
                f"{m['name']}({m['type']} Lv.{m.get('level') or '?'}"
                f"{' 机动' + str(m['mobility']) if m.get('mobility') else ''})"
                for m in members
            ) or "（空）"
            yield f"[演练] 对手{row_idx + 1} [{opponent['title']}]: {verdict} —— {'；'.join(reasons)}"
            if opponent.get("source") == "screen":
                yield f"[演练]   画面读取（未取得本次完整阵容，空位尚未确认）: {roster}"
            else:
                yield f"[演练]   阵容({len(members)}/6): {roster}"

            if outlook:
                if not explained_opening:
                    yield ("[演练] 首击参考：我方在前，只有我方计飘花。先手指快过对面全队，"
                           "破装按打空至少一格算。不含远战和特殊技能，不代表胜率。")
                    explained_opening = True
                yield f"[演练]   {outlook.describe(team)}"
            if verdict == "打":
                score = self._strength_key(members)
                # 只抢得到先手、破装人数始终落后的队伍，不能靠少一人排在前面。
                priority = self._priority(score)
                disadvantaged = outlook is not None and outlook.always_behind_on_breaks
                if disadvantaged:
                    yield "[演练]   各阵破装人数都落后，降低挑战顺序"
                elif not outlook:
                    yield "[演练]   资料不足，无法试算首击，沿用阵容评分"
                preferred = outlook is not None and outlook.label == "各阵占优"
                tier = 2 if not outlook else 1 if disadvantaged else 0
                key = (min(priority[0], 5), tier, *priority[:2], not preferred, *priority[2:])
                candidates.append((key, score, row_idx, opponent, outlook is not None))
                yield f"[演练]   软弱评分：{self._score_text(score)}"
            self._back_to_list()

        candidates.sort(key=lambda item: item[0])
        yield "[演练] 推荐挑战顺序：" + (", ".join(
            f"对手{row + 1}({self._score_text(score)})"
            for _, score, row, _, _ in candidates
        ) or "没有适合挑战的对手")

        if dry_run:
            yield f"[演练] 收工：候选 {len(candidates)} 队（演习模式，未真打）"
            return Verdict(True, f"✓ 认人演习收工：候选 {len(candidates)} 队")

        wins = existing_wins
        new_wins = 0
        for _, _, row_idx, scanned, predicted in candidates:
            if wins >= max_wins:
                break
            # 扫描阶段已经退回列表；开战前重新进入该对手情报页。
            current = self._inspect_opponent(row_idx)
            if current is None:
                failed = True
                yield f"[演练] 对手{row_idx + 1}: 再次进入失败，跳过"
                continue
            if scanned.get("source") == "data" and current.get("source") == "screen":
                yield f"[演练] 对手{row_idx + 1}: 开战前未同步到完整阵容，跳过"
                self._back_to_list()
                continue
            verdict, reasons, decision, _, outlook = evaluate_opponent(current, recheck=True)
            if verdict == "打" and predicted and not outlook:
                verdict, reasons = "躲", ["开战前无法复核首击试算"]
            if verdict != "打":
                yield f"[演练] 对手{row_idx + 1}: 当前阵容不适合挑战，跳过（{'；'.join(reasons)}）"
                self._back_to_list()
                continue
            cfg = vcfg
            if auto:
                cfg = dict(vcfg, team_no=decision.team, practice_auto=True)
                if practice_matchup and decision.formation:
                    cfg.update(formation=decision.formation, formation_mode="manual")
                yield f"[演练] 对手{row_idx + 1} · 复核通过，派部队{decision.team}"
            result = yield from self._fight_one(cfg, row_idx)
            if result == "team_unconfirmed":
                return Verdict(False, "✗ 未确认演练队伍，未开战")
            won = result.startswith("win")
            failed |= not won
            if hasattr(self, "record_event"):
                self.record_event("practice.result", result=result,
                                  won=won, wins=wins + int(won),
                                  target=max_wins, dry_run=dry_run)
            if won:
                wins += 1
                new_wins += 1
                yield f"[演练] 胜场 {wins}/{max_wins}（{result}）"
            else:
                yield f"[演练] 这场结果: {result}"
            # 打完回到列表（结算后一般自动回，保险起见导航校验）
            if not self._ensure_on_list():
                yield "[演练] 打完没回到对手列表，重新导航"
                yield from self._practice_goto()

        yield (f"[演练] 收工：本次新赢 {new_wins} 场，当前刷新场累计 {wins} 场"
               + ("（演习模式，未真打）" if dry_run else ""))
        if commissioned and wins < max_wins:
            yield f"[演练] 日课还差 {max_wins - wins} 胜，等下次刷新"
            return Verdict(not failed, f"⚠ 演练还差 {max_wins - wins} 胜")
        if new_wins > 0:
            return Verdict(True, f"✓ 本次新赢 {new_wins} 场")
        return Verdict(False, "✗ 一场没赢")

    # ========== 决策 ==========

    def _judge(self, members: list):
        """
        返回 (verdict, reasons)，verdict ∈ {"打", "躲"}
        """
        if not members:
            return "躲", ["一个人都没认出来，怂"]

        dodge = []
        for m in members:
            if m["id"] == _HEISHI_ID:
                dodge.append("有丙子椒林剑，避开")
            if m["id"] == _HAKUSAN_ID and m.get("extreme") is not False:
                dodge.append("有白山吉光·极，避开" if m.get("extreme")
                             else "白山吉光形态未确认，避开")
            if m["type"] == "短刀":
                mob = m.get("mobility")
                if mob is None and "extreme" not in m:
                    dodge.append(f"{m['name']}是短刀但机动读不出，当极短处理")
            if m["type"] == "未知":
                dodge.append(f"{m['name']}身份未确认")

        if dodge:
            return "躲", list(dict.fromkeys(dodge))

        reasons = []
        extreme_count = self._strength_key(members)[1]
        if extreme_count:
            reasons.append(f"{len(members)}人，检测到{extreme_count}把极短，加入候选后统一比强度")
        elif len(members) < 6:
            reasons.append(f"对方上阵{len(members)}人")
        else:
            reasons.append("满编，无极短无丙子")
        return "打", reasons

    def _strength_key(self, members: list):
        """供日志展示的原始人数、极短威胁和全队平均等级。"""
        levels = [m["level"] for m in members if m.get("level") is not None]
        average_level = (sum(levels) / len(levels)) if levels else 999.0
        extreme = [m for m in members
                   if m.get("type") == "短刀" and m.get("extreme", (m.get("mobility") or 0) >= 100)]
        strongest_mobility = max((m.get("mobility") or 999 for m in extreme), default=0)
        strongest_level = max((m.get("level") or 999 for m in extreme), default=0)
        return (len(members), len(extreme), strongest_mobility,
                strongest_level, round(average_level, 1))

    @staticmethod
    def _priority(score):
        # 排序经验值：每振极短额外算一人，同分优先极短少的队。
        # 保留单骑优先于普通满队，同时避免五极短因缺一人排在六普刀前。
        count, extreme, mobility, level, average = score
        return (count + extreme, extreme, mobility, level, average)

    @staticmethod
    def _score_text(score) -> str:
        count, extreme_count, mobility, level, average = score
        extreme = (f"极短{extreme_count}把/最高机动{mobility}/最高Lv.{level}"
                   if extreme_count else "无极短")
        average_text = "等级读取不足" if average >= 999 else f"平均Lv.{average:g}"
        return f"{count}人，{extreme}，{average_text}"
