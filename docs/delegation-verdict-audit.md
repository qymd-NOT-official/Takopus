# K11 · 成绩单误报复核（手入位满 / 锻刀假绿 / 刷花判分真空）

2026-12-23 · 离线静态核对 + 合成输入实跑复核。只新增本文件，不改生产代码、测试、配置、路线图与分工表，不决定哪些情况最终算失败（颜色与归类留给主线拍板）。

## 0. 结论速览

三类 K5 存疑点**全部仍存在，均未被后续提交修复**，且各自都有已通过的测试把现状颜色钉住。K5 主提交 `71151e6` 之后，本单涉及的核心文件（`smith.py`、`sakura.py`、`repair_loop.py`、`report_judge.py`、`panel/worker.py`）没有新的提交改动（`git log 71151e6..HEAD -- <paths>` 为空；`daily.py`/`panel/workflow.py`/`panel/server.py` 后续只改了远征、秘宝、演练、任务奖励等无关段落）。

三条链路有一个**共同放大器**：即便底层节点已经返回了 `Verdict(ok=False, ...)`，面板单跑子进程入口 `panel/worker.py:79-81` 也只是 `for msg in info["fn"](...): print(msg)`——既不接生成器 `StopIteration.value` 里的返回值，也不扫翻车词表，只要不抛异常进程退出码就是 0。`panel/script_runner.py:356-375` 把 `rc == 0` 映射成 `status="completed"` 和末条 `[脚本] 完成`。因此**单跑脚本（repair / forge / sakura）无论节点自报什么 `Verdict`，最终面板运行状态都是「完成」**。

边界说明：

- `touken/flow_engine.py` 的 `STEP_REGISTRY` 只有通用积木（`builtin`、`click_*`、`navigate`、`wait_landmark` 等），没有手入、锻刀、刷花专用节点积木；这三类不走 `_run_step`（`flow_engine.py:1278-1306`）。它们实际走的上层是：独立脚本入口（`panel/server.py` `_SCRIPTS` + `_wrap_inventory` + `panel/worker.py`）、旧一键日课（`daily_stream`，仅手入和锻刀，不含刷花）、`panel/workflow.py` 的自定义任务流与默认日课模板（`daily_repair`、`forge`、`repair`、`sakura` 积木，含 `daily_mode=True` 路径）。
- `flow_engine` 的自定义流程脚本 `custom_flow` 虽与本单三节点无直接积木关系，但同样在 `panel/server.py:2392` 用 `yield from flow_engine.run_flow(...)` 丢弃 `bool` 返回值，受同一 `worker.py` 放大器影响。
- 下文「应有结果」只列**契约一致性要求 + 供主线二选一/拍板的候选口径**，不替主线决定红绿；每类的最小复现断言的都是**当前实测行为**（脚本 exit 0 即代表现状复现成功），未提交任何明知失败的测试。

## 1. 判分层符号地图（为什么「节点红、成绩单行绿、面板状态完成」能同时出现）

| 层 | 位置与符号 | 现行判分规则 |
| --- | --- | --- |
| 节点自报契约 | `touken/flows/report_judge.py:12-27` `Verdict` | docstring 明写「`ok` 定红绿；`status` 是成绩单那行字」；默认 `status=None` 由调用方补 `✓/✗` |
| 词表 | `touken/flows/report_judge.py:31-66` `_PASS_RE` / `_FAIL_RE` / `_is_fail` | `_FAIL_RE` **不含 `✗` 字符**，靠正则词（`失败`、`未确认`、`没打开`、`停止` 等）匹配 |
| 手入专项 | `touken/flows/report_judge.py:141-149` `_repair_report_status` | 只要消息含子串「没有空闲修复槽」就返回 `"✓ 手入位全占用，本步跳过"` |
| 成功行判定（旧日课） | `touken/flows/report_judge.py:69-71` `_is_success_status` | 只认 `lstrip().startswith("✓")` |
| 旧一键日课 | `touken/flows/daily.py:220-255` `DailyMixin.daily_stream` 步骤循环 | 先按 `_is_fail` / 行首 `✗` 扫 `ok`（234 行），再用 `verdict.ok` 覆盖 `ok`、`verdict.status or detail_status` 覆盖 `detail_status`（249-254 行）；`report` 只存 `(name, status)`，**丢弃 `ok`**（255 行）。`all_green` 与「全绿」只看 `status` 是否 `_is_success_status`（276、342-348 行） |
| 任务流节点 | `panel/workflow.py:626-660` `_run_node` | 词表/行首 `✗` 记 `fail_smell`（648 行）；有 `Verdict` 时返回 `(verdict.ok, verdict.status or detail)`（659 行）；无 `Verdict` 时返回 `(fail_smell is None, detail)`（660 行）。仅当 `verdict.ok=True` 且 `fail_smell` 非空时打印 `[判分·质检]`，不改红（656-658 行） |
| 任务流汇总 | `panel/workflow.py:599-673, 917-982, 1031-1049` `run_workflow` / `_flush_report` / `_finale` | 行字 `status = detail or ("✓" if ok else "✗")`（928 行）；`ok=False` 时先尝试回本丸，**回本丸成功就 `continue`，`completed` 仍为 True、`failed_breakpoint` 仍为 None**（959-961 行）。落盘 `all_green`、`_finale` 翻车项、委托 `report_partial` 的 `failed` 全部只看 `status` 行首是否为 `✗` 或 `⚠`（603-604、668-669、1042 行），与 `ok` 脱钩 |
| 单跑包装 | `panel/server.py:347-453` `_wrap_inventory`；`panel/server.py:2172-2187` `_wf_node` | `_wrap_inventory` 原样接力 `runner` 的 `Verdict`（406、452 行）；`_wf_node` 给任务流节点做参数默认值合并并接力 builder 的返回值（2181 行） |
| 工人进程 | `panel/worker.py:79-107` `main` | 只消费 yield 出来的消息字符串；不接生成器 return 值，不判词表；无异常走完退出码 0（抛异常才有非零退出码，如 `WorkflowFailed` → 45） |
| 面板状态与事故/推送 | `panel/script_runner.py:343-398` `ScriptRunner._pump`；`panel/incident_feed.py:70-88`；`touken/notify.py:70-99` `notify_daily_report`；`panel/frontend/src/components/DashboardPanel.vue:109,125` | `rc==0` → `completed` + `[脚本] 完成`；事故检测只在 `script == "daily"` 收到 `[脚本] 完成` 时读 `latest_report.json`，且跳过行首 `✓` 的步骤；推送与仪表盘都吃 `all_green` / `status` 前缀 |

## 2. ① 手入位满：`ok=False` 却配 `✓` 行

### 2.1 节点返回

- 入口：`RepairLoopMixin.repair_stream`（`touken/flows/repair_loop.py:22-73`）。
- 触发条件：`_repair_open_select_screen()` 返回 `False` 时，yield `[手入] 没有空闲修复槽（都在修？）或选人界面没打开，停`（68-69 行），然后：
  `return Verdict(False, _repair_report_status(msg))`（`repair_loop.py:72`）。
  实测返回值固定为：`Verdict(ok=False, status='✓ 手入位全占用，本步跳过')`。
- 为什么 `ok=False`：这句话含「没打开」和句尾「，停」，命中 `_FAIL_RE`（`report_judge.py:55,58`），所以 `_is_fail(msg) is True`。
- 为什么 `status` 是 `✓`：`_repair_report_status`（`report_judge.py:145-146`）只查子串 `"没有空闲修复槽" in msg`，一旦命中就直接返回 `"✓ 手入位全占用，本步跳过"`，不再看「或选人界面没打开」。
- **触发原因混同**：`_repair_open_select_screen`（`touken/flows/repair_cn.py:83-109`）在两个地方返回 `False`——
  1. 第 98-99 行：6 次 OCR 都找不到空闲槽文字 `free`（可能是真位满，也可能 OCR 漏字或页面不在修复状况页）；
  2. 第 103-109 行：找到了空闲槽并点击，但 10 次都没确认到刀剑男士选择界面（点击未生效、弹窗遮挡、画面卡住等，**未必位满**）。
  两种原因走同一句话和同一个 `✓ 手入位全占用` 行字。若真因是第二种，现状还会把它报成「位满跳过」。

### 2.2 上层接力与最终成绩单显示（离线实测结果）

| 路径 | 节点返回 / 中间接力 | 最终成绩单 / 面板状态（实测） |
| --- | --- | --- |
| 节点单跑 `repair_stream` | `Verdict(ok=False, status="✓ 手入位全占用，本步跳过")`，日志末句为 `[手入] 没有空闲修复槽（都在修？）或选人界面没打开，停`（行内无 `✗`） | — |
| 独立脚本 `repair`（`panel/server.py:934-942` `_build_repair` → `_wrap_inventory` → `worker.py`） | `_build_repair` 原样接力 `Verdict`（940-942 行），`_wrap_inventory` 收尾后原样 `return verdict`（`server.py:452`） | `worker.main()` 退出码 **0**；`_pump` 得出 **`completed`**，末条 `[脚本] 完成 — run ...`；`incident_feed` 只处理 `daily`，不为 `repair` 立案。实测 rc=0、`("run-k11", "completed")` |
| 旧一键日课 `daily_stream`（`daily.py:155,373-385` `_daily_repair_step`；独立 `daily` 脚本 `panel/server.py:614,639` 也走这里） | 步骤内 `ok` 先被词表判 False，`verdict.ok` 再覆盖为 False，`detail_status` 被 `verdict.status` 覆盖为 `✓ ...`（`daily.py:234-254`）；`report` 只收 `status`（255 行） | `latest_report.json`：**`all_green: true`**，`steps=[{"name":"手入","status":"✓ 手入位全占用，本步跳过"}]`；日志：`[日课] 全部跑完，全绿`；ntfy `notify_daily_report` 走 `all_green` 分支推 **「全部步骤 ✓，本丸今天也是模范员工。」（tag `tada`）**（`notify.py:82-98`）；`DashboardPanel` 按 `all_green` 显示绿；独立 `daily` 退出码 0，`incident_feed._check_daily_report` 因行首 `✓` 跳过该项，不立案（已存在的 `daily-fail` 还会被销案） |
| 任务流积木 `repair` / `daily_repair`（`panel/server.py:2225`、`panel/daily_workflow.py:121-124,188-191`），回本丸**成功** | `_run_node` 返回 `(False, "✓ 手入位全占用，本步跳过")`（`workflow.py:659`）；`run_workflow` 行字取 `detail`（928 行），因 `not ok` 打日志 `【工作流】这块翻车了，先试着回本丸看看现场……`（945 行），回本丸成功后 `continue`（959-961 行） | `run_workflow` 返回 `True`；`latest_report.json` **`all_green: true`**、行字 `✓ 手入位全占用，本步跳过`；`_finale` 打 **`[工作流] 全部跑完，全绿`**；进程退出码 0、面板 `completed`。同一段日志里先出现「这块翻车了」，结尾却是「全绿 / 完成」。实测 `daily_mode=True` 的 `daily_repair` 节点结果相同（行名「日课手入」） |
| 任务流积木 `repair` / `daily_repair`，回本丸**失败** | `not ok` 且 `recoverable=False` → `completed=False`、记 `failed_breakpoint` 并 `break`（962-982 行） | `latest_report.json` **仍写 `all_green: true`**（因行字 `✓`），且抛 `WorkflowFailed` **之前** `_finale` 已经打出 **`[工作流] 全部跑完，全绿`**（1022-1023 行早于 1031-1039 行抛错）；随后抛 `WorkflowFailed` → `worker` 退出码 45 → 面板 `failed`。形成「成绩单文件与成绩单词条写全绿，但任务状态 failed」的分裂（本单已实测复现） |

### 2.3 应有结果 / 当前结果 / 依据

| 项 | 内容 |
| --- | --- |
| 应有结果 | 依据 `Verdict` 契约「`ok` 定红绿、`status` 是行字」（`report_judge.py:15-16`）与 `AGENTS.md:47`「禁止没跑却标绿」的精神：**`ok` 与 `status` 必须同向，成绩单行、`all_green`、任务状态必须同源一致**，不能靠 `✓` 行首把 `ok=False` 洗掉。具体到颜色留给主线二选一（或细分）：(a) 若位满算正常跳过 → `Verdict(True, "✓ 手入位全占用，本步跳过")`（或明确的 `⏭` 跳过），不触发「翻车回本丸」逻辑；选人页未确认打开与真空位应拆开判断。(b) 若位满或选人页未打开算未完成 → `Verdict(False, "✗ ...")`，行字、`all_green`、退出码/任务状态同步为失败，不写 `all_green=True`。 |
| 当前结果 | 节点返回 `ok=False` 配 `status="✓ 手入位全占用..."`；`daily_stream` 与 `run_workflow` 成绩单行、`all_green`、ntfy 全绿推送、独立单跑 `completed` 全部显示绿/成功；回本丸失败时还会出现「json `all_green=True` + 日志全绿 + 任务 failed」。真实原因「选人界面没打开」也被统一写成「手入位全占用」。 |
| 依据（符号 + 相对路径） | `RepairLoopMixin.repair_stream`（`touken/flows/repair_loop.py:67-72`）；`RepairCnMixin._repair_open_select_screen`（`touken/flows/repair_cn.py:98-109`）；`_repair_report_status`、`_is_fail`、`_is_success_status`（`touken/flows/report_judge.py:54-71,141-149`）；`DailyMixin.daily_stream`（`touken/flows/daily.py:220-255,273-277,332-354`）与 `_daily_repair_step`（373-385 行）；`_run_node`、`run_workflow`、`_flush_report`、`_finale`（`panel/workflow.py:626-673,917-982,1022-1049`）；`_build_repair`（`panel/server.py:934-942`）；`main`（`panel/worker.py:79-81`）；`ScriptRunner._pump`（`panel/script_runner.py:356-375`）；`notify_daily_report`（`touken/notify.py:77-98`）；`_check_daily_report`（`panel/incident_feed.py:70-88`） |

### 2.4 现有测试（均已通过，未修复，不重复报为新发现）

- `tests/test_repair_split.py:267` `test_verdict_full_slot_is_red_with_skip_status`：**直接钉住** `verdict.ok is False` 且 `verdict.status == "✓ 手入位全占用，本步跳过"`（注释写明「两张皮与迁移前完全一致」）。
- `tests/test_daily_repair.py:47` `test_slot_full_message_is_fail_but_detail_skips_green`：钉住 `_is_fail(msg) is True`、`_repair_report_status` 返回 `✓`、`_is_success_status(status)` 为 True。
- `tests/test_daily_repair.py:115` `test_full_slot_reported_as_green_skip`：钉住日课报告行是 `("手入", "✓ 手入位全占用，本步跳过")`。**缺口**：它用 `Mock(return_value=iter([...]))` 模拟 `repair_stream`，生成器不返回 `Verdict`，走的是旧词表兜底分支，没测到真实 `Verdict(False, "✓...")` 下 `ok=False` 被丢弃、`all_green=True` 的行为，也没断言 `all_green` 或 ntfy 推送。
- `tests/test_daily_repair.py:299` `test_daily_repair_step_relays_inner_verdict` 与 `tests/test_daily_workflow.py:176` `test_daily_repair_node_runs_daily_step_without_speedup_params`：只覆盖红 `✗` 行字 Verdict 接力或普通调用，没有覆盖 `ok=False` + `status=✓` 组合在 `_run_node` / `run_workflow` / `worker` 的结果。

### 2.5 最小复现（离线、虚构数据、固定时间、tempfile）

```python
import json, os, tempfile
from pathlib import Path
from unittest.mock import patch

tmp = tempfile.TemporaryDirectory(prefix="k11_min_repair_")
os.environ["MAAMARU_DATA_DIR"] = str(Path(tmp.name) / "data")
os.environ["LOCALAPPDATA"] = str(Path(tmp.name) / "local")

from touken.flows.repair_loop import RepairLoopMixin
from touken.flows.daily import DailyMixin
import touken.flows.daily as daily_mod
import time

class Dev:
    adb_path = None
    adb_address = None
    def screenshot(self, force=False): return None

class Host(RepairLoopMixin, DailyMixin):
    def __init__(self):
        self.config = {"daily": {}}
        self.device = Dev()
    def _repair_config(self): return {"blacklist": [], "speedup_teams": []}
    def _repair_sword_lookup(self, zh): return None
    def _repair_speedup_mark(self, t): return None
    def _repair_goto_room(self):
        yield "[手入] 已到修复状况页"
        return True
    def _repair_open_select_screen(self): return False
    def _daily_update_gate(self):
        yield "[日课] gate ok"
        return True
    def set_progress(self, _): pass

daily_mod.STATUS_DIR = Path(tmp.name) / "status"
h = Host()
try:
    g = h.repair_stream(use_speedup=False)
    while True:
        try: next(g)
        except StopIteration as s:
            v = s.value; break
    assert (v.ok, v.status) == (False, "✓ 手入位全占用，本步跳过")

    with patch.object(time, "sleep", lambda *_: None), \
         patch("touken.notify.notify_daily_report", return_value=True) as push, \
         patch("touken.notify.notify_destination", return_value="test"):
        list(h.daily_stream(only=["手入"], after="none"))
    p = json.loads((daily_mod.STATUS_DIR / "latest_report.json").read_text(encoding="utf-8"))
    assert p["all_green"] is True and p["steps"][0]["status"].startswith("✓")
    assert push.call_args.args[0]["all_green"] is True  # 推送给 ntfy 的就是全绿 payload
    print("最小复现①通过（复现现状）:", repr(v), "| all_green=", p["all_green"], "| steps=", p["steps"])
finally:
    tmp.cleanup()
```

实测输出：`最小复现①通过（复现现状）: Verdict(ok=False, status='✓ 手入位全占用，本步跳过') | all_green= True | steps= [{'name': '手入', 'status': '✓ 手入位全占用，本步跳过'}]`（退出码 0）。

## 3. ② 锻刀系词表假绿失败出口

### 3.1 「6 个」口径核对与完整出口清单

K5 路线图只写了「锻刀系 6 个词表假绿失败出口」，没有逐条列名。对照 `tests/test_smith_ocr.py` 里 K5 新增的 Verdict 测试，能精确对应上的是 **6 条把非正常 / 未达成目标出口断言为 `ok=True` 的测试**：其中 5 条测试名直接叫 `*_stays_green_per_judge`（注释明写「假绿存疑，汇报有记」），第 6 条是 `test_no_slot_action_reports_green`。

但严格按「yield 了带 `✗` 的话术、却因词表不判红而走到 `Verdict(True)` 的失败分支」来数，`smith.py` 流内只有 **5 个失败分支**（F1、L1～L4）；第 6 个（L0）不 yield 任何 `✗` 行就直接收工报绿。另外本单还查出**两类 K5 名单之外的同色 / 变绿问题**（builder 层 4 个无 Verdict 的参数拒绝假绿出口；腾位分支吞掉内层刀解红 Verdict 导致迁移后红变绿）。为避免主线对号歧义，全部列出：

| 编号 | 函数与分支位置（`touken/flows/smith.py` 除非另注） | yield 的关键话术（均带 `✗` 时另注） | 词表 `_is_fail` / 行首 `✗` | 节点返回 `Verdict` | 钉住现状的测试 |
| --- | --- | --- | --- | --- | --- |
| F1 | `forge_stream` 收炉遇刀位满，`_ensure_forge_capacity(1, capacity_action)` 失败 → `break`，`fail_status` 仍为 `None`（201-204、271-273 行） | 来自 `_ensure_forge_capacity` 的 7 种失败话术之一（见下表） | 7 句全部 `False / False` | `Verdict(True, f"✓ 收工：点了 {forged} 炉")`（0 炉时即 `"✓ 收工：点了 0 炉"`） | `test_smith_ocr.py:963` `ForgeVerdictTests.test_capacity_rescue_fail_stays_green_per_judge` |
| L1 | `limited_forge_stream` 委托符或加速符库存读不出来（722-727 行） | `[限锻] ✗ 库存读不出来（委托符/加速符），不敢动手` | `False / False`（`读不出来`、`不敢动手` 不在 `_FAIL_RE`） | `Verdict(True)`（`status=None` → 上层补 `"✓"`） | `test_smith_ocr.py:1055` `test_unreadable_counts_stay_green_per_judge` |
| L2 | `limited_forge_stream` 库存不够（729-733 行） | `[限锻] ✗ 库存不够：需要委托符 45、加速符 50，差得远呢，收摊`（示例为十连 5 组） | `False / False`（`库存不够`、`收摊` 不在 `_FAIL_RE`） | `Verdict(True)`（`status=None` → 上层补 `"✓"`） | `test_smith_ocr.py:1062` `test_short_stock_stays_green_per_judge` |
| L3 | `limited_forge_stream` `_ensure_forge_capacity` 返回 None → `break`（746-750 行 → 861-863 行） | 同 F1 的 7 种话术之一 | 7 句全部 `False / False` | `Verdict(True, "✓ 收工：锻了 0 把（0 发十连），认出 0 把")`（按 `done` 计） | `test_smith_ocr.py:1081` `LimitedForgeVerdictTests.test_capacity_rescue_fail_stays_green_per_judge` |
| L4 | `limited_forge_stream` `_enter_fast_forge` 返回 False → `break`（751-754 行 → 861-863 行） | `[限锻] ✗ 没有确认空闲炉和锻刀方式（炉子都在烧？），收摊` | `False / False`（`没有确认`、`收摊` 不在 `_FAIL_RE`） | `Verdict(True, "✓ 收工：锻了 0 把（0 发十连），认出 0 把")` | `test_smith_ocr.py:1087` `test_no_idle_furnace_stays_green_per_judge` |
| L0（第 6 条钉绿测试） | `forge_stream` `_scan_slots()` 返回 `None` → 直接 `break`（182-184 行 → 273 行） | **不 yield 任何失败话术**，直接 yield `[锻刀] 收工：点了 0 炉`；`_scan_slots`（275-286 行）在三炉都在「锻造中」或 OCR 全没认出「完成/空闲」时都返回 `None` | 无失败行可判红 | `Verdict(True, "✓ 收工：点了 0 炉")`（`times=3` 目标未达成也绿） | `test_smith_ocr.py:983` `test_no_slot_action_reports_green` |

`_ensure_forge_capacity`（`smith.py:625-674`）的 **7 句失败话术**全部满足「行首是 `[限锻]` 而非 `✗`，且 `_is_fail` 为 False」（本单逐句用真实正则核过）：

1. `[限锻] ✗ 刀位数量读不出来，不敢点火，收摊`（631 行）
2. `[限锻] ✗ 刀位只剩 {n} 个，一发需要 {size} 个；按设定停下，不自动处理刀剑`（637-638 行，`停下` 不是 `停止`）
3. `[限锻] ✗ 刀解后回不到锻刀状况，收摊`（647 行）
4. `[限锻] ✗ 当前流程没有习合能力，收摊`（653 行）
5. `[限锻] ✗ 习合后回不到锻刀状况，收摊`（660 行）
6. `[限锻] ✗ 处理后仍读不出刀位，不敢点火，收摊`（666 行，`读不出` 不是 `没读到`）
7. `[限锻] ✗ 处理后仍只有 {n} 个空位，没有继续点火`（670-671 行）

因此按「话术」去重：F1/L3 共用 7 句 + L1、L2、L4 各 1 句 = **10 句带 `✗` 却 `_is_fail=False` 的话术**，落在 5 个失败 return/break 分支（F1、L1、L2、L3、L4）里。若按测试计，再加 L0 正好是 6 个绿断言测试。

**测试 mock 的一个偏差**：`test_smith_ocr.py:923-925` 和 `1011-1015` 里 mock 的 `_ensure_forge_capacity` yield 的是 `"[限锻] 刀位数量读不出来，不敢点火，收摊"`（**漏了真实代码里的 `✗`**）。由于 `_run_node` / `daily_stream` 有「行首 `✗` 判红」双保险，若 mock 写上真实位置的 `[限锻] ` 前缀，这两个 mock 在行首检测下同样不会判红（前缀仍是 `[限锻]`），结论不变，但 mock 与生产话术不完全一致。

### 3.2 名单外新查出的两类同色 / 变绿出口（锻刀系，供主线一并看）

1. **builder 参数拒绝层 4 个假绿出口（无 `Verdict`，违反 K5 自定的全出口规则）**：`panel/server.py:888-902` `_build_forge` 在参数不合法时只 `yield "[锻刀] ✗ ..."` 后裸 `return`（返回 `None`）。四句分别是：
   - `[锻刀] ✗ 锻刀方式不明确，未点火`（889 行）
   - `[锻刀] ✗ 请检查十连组数（1～20）或单锻炉数（1～200）`（894 行）
   - `[锻刀] ✗ 配方模式不明确，未点火`（897 行）
   - `[锻刀] ✗ 加速符设置不明确，未点火`（901 行）
   实测四句 `_is_fail` 全 False、`lstrip().startswith("✗")` 全 False，builder 返回 `None` 而非 `Verdict`；经真实 `wf._run_node(wf.NODE_REGISTRY["forge"], ...)` 跑 4 个样例，**返回值全部是 `(True, None)`**（工作流成绩单行会变成 `"✓"`，面板显示全绿）。`_build_forge_limited` 本身无这 4 个分支（`int()` 转换异常会抛错，反而变红）。
2. **腾位失败吞掉内层刀解红 `Verdict`（K5 迁移后新变绿，非原色保留）**：`smith.py:643-645` `_ensure_forge_capacity` 执行 `for msg in self.dismantle_stream(...): yield msg` 时只转发 yield、**不接内层 `Verdict`**。实测内层 `dismantle_stream` yield `"[刀解] 确认弹窗没出现，放弃"`（`_is_fail=True`）并返回 `Verdict(False, ...)` 后：
   - `limited_forge_stream` 仍返回 `Verdict(True, "✓ 收工：锻了 0 把（0 发十连），认出 0 把")`（`forge_stream` F1 同理返回 `Verdict(True, "✓ 收工：点了 0 炉")`）。
   - 经 `wf._run_node` 跑 `_build_forge`（带 `capacity_action="dismantle"`）：`fail_smell` 明明捕到了内层红句，但 `verdict.ok=True` 优先（`panel/workflow.py:655-659`），只打一条 `[判分·质检] 锻刀自报成功，但话术带翻车词……以自报为准` 日志，最终仍返回 **`(True, "✓ 收工：...")`**。
   - 对照迁移前（`git show 71151e6^:touken/flows/smith.py`）：当时 `forge_stream`/`limited_forge_stream` 不返回 `Verdict`，词表捕到 `确认弹窗没出现`（含 `没出现`）会判红。**这一条是 K5 用 `Verdict(True)` 覆盖词表红后从红变绿的**，不能算「照原色迁移」。同理 `_ensure_forge_capacity` 里 `dismantle_stream` 返回 False 后若重新读刀位意外满足条件，流程还会继续点火。

### 3.3 上层接力与最终成绩单显示

| 路径 | 表现（以 L2 库存不够为例，其余 F1/L1/L3/L4/L0 同理） |
| --- | --- |
| 节点返回 | 流里 yield `[限锻] ✗ 库存不够：...`（带 `✗` 但位置在 `[限锻] ` 之后），随后返回 `Verdict(True, None)`；`_is_fail` 与「行首 `✗`」都不抓，外层 `_run_node` 的 `fail_smell` 保持 `None`，所以连 `[判分·质检]` 日志都不会打（内层红 Verdict 被吞那条除外，它因内层红句带 `没出现` 才会触发质检日志，但仍判绿） |
| 独立单跑 `forge` 脚本（`panel/server.py:885-915` `_build_forge` / `918-931` `_build_forge_limited` → `_wrap_inventory`） | 实测 `worker.main()` 退出码 **0**，日志里同时有 `[限锻] ✗ 库存不够...` 和 `✓` 收工类行；`_pump` 把 `rc=0` 映成 **`completed`**，末条 `[脚本] 完成 — run ...`；`incident_feed` 不为 `forge` 立案。注：`_wrap_inventory` 末尾对 `锻刀` 标签会跑一次 `sync_receipts`（`server.py:431-437`），账房只按实际回执记账，不会虚增刀，但任务状态仍报完成 |
| 旧一键日课 `daily_stream` 锻刀步（`daily.py:151-152`） | 日课只调 `forge_stream(times=..., recipe=...)`，`capacity_action` 固定默认 `"stop"`，也不调 `limited_forge_stream`。所以 **F1、L1～L4 在旧 `daily_stream` 锻刀步里走不到**；旧日课里能碰到的是 L0（`_scan_slots` 为 None → `Verdict(True, "✓ 收工：点了 0 炉")`） |
| 任务流 `forge` 积木（`panel/server.py:2224` `_wf_node("forge", _build_forge, ...)`，无 `detail` 专项函数）及 `daily_forge`（`panel/daily_workflow.py:126-133`，当 `forge_limited="true"`、`capacity_action` 非空等条件满足时转发到 `forge` 积木） | `_run_node` 拿到 `Verdict(True, None)` → 返回 `(True, None)`；`run_workflow` 用 `"✓"` 兜底（928 行），`report` 记 `("锻刀", "✓")`。实测 `run_workflow` 返回 `True`、`latest_report.json` `all_green=True`、steps 为 `[{"name": "锻刀", "status": "✓"}]`、`_finale` 打 `[工作流] 全部跑完，全绿`，ntfy 推全绿，worker 退出码 0 |
| `flow_engine` | 无锻刀/限锻节点积木，不经 `_run_step`；`custom_flow` 脚本本身仍受 `worker.py` 忽略返回值影响（见第 1 节） |

### 3.4 应有结果 / 当前结果 / 依据

| 项 | 内容 |
| --- | --- |
| 应有结果 | 不替主线定「库存不够 / 刀位腾不出 / 炉子都在烧 / 参数不合法」各自算失败还是正常收工，但每条出口必须满足：节点 `ok`、`status` 行字、yield 出的 `✗` 话术三者不自相矛盾；`all_green` 与最终任务状态不得把节点已宣告中止（`✗`）且零产出的运行展示成无瑕疵全绿。若主线定某条为失败 → `Verdict(False, "✗ ...")` 且 status 进红行；若定某条为安全跳过/正常收工（例如 L0 三炉都在烧、L4 炉子在烧属预期内停手）→ 不应再 yield 带 `✗` 的失败句式，宜用明确的成功/跳过文案。内层 `dismantle_stream` 返回 `Verdict(False)` 应显式接力或检查刀位后按明确口径处理，不应被静默吞掉再覆盖词表红；`_build_forge` 4 个参数拒绝出口按 K5 规则补自报或统一走校验异常。 |
| 当前结果 | F1/L3/L4 报 `✓ 收工：...`，L1/L2 报 `Verdict(True)`（上层补 `"✓"`），L0 零炉点火也报 `✓ 收工：点了 0 炉`；工作流 `all_green=True`、成绩单行 `✓`、推送全绿；单跑全部 `worker rc=0` → 面板 `completed`（即便日志里有 `✗` 句）。内层刀解红 `Verdict` 被外层 `Verdict(True)` 覆盖属迁移后新增变绿；`_build_forge` 4 个参数拒绝出口连 `Verdict` 都没自报。 |
| 依据（符号 + 相对路径） | `SmithMixin.forge_stream`（`touken/flows/smith.py:141-273`）与 `SmithMixin.limited_forge_stream`（676-863 行）；`_ensure_forge_capacity`（625-674 行，内层 `dismantle_stream` 转发 643-645 行）；`_scan_slots`（275-286 行）；`_is_fail`/`_FAIL_RE`（`touken/flows/report_judge.py:54-66`）；`_build_forge`/`_build_forge_limited`（`panel/server.py:885-931`）及 `_wf_node`（2172-2187、2224 行）；`daily_forge`（`panel/daily_workflow.py:126-133`）；`DailyMixin.daily_stream`（`touken/flows/daily.py:151-152`）；`_run_node`/`run_workflow`（`panel/workflow.py:626-660,917-936`）；`main`（`panel/worker.py:79-81`）与 `_pump`（`panel/script_runner.py:356-375`） |

### 3.5 现有测试（均已通过，未修复）

上面表格已逐行列出 6 条钉绿测试（`tests/test_smith_ocr.py:963,983,1055,1062,1081,1087`），复跑全部通过。它们都只断言节点生成器的 `Verdict`，**没有任何测试**把这 5～6 个出口往上接到 `panel/workflow.py` 的 `all_green` / `_finale`，或接到 `worker.main()` 的退出码与 `ScriptRunner._pump` 的 `completed`。`_build_forge` 的 4 个参数拒绝出口和内层刀解红 Verdict 被吞的场景，在现有 Verdict 测试里完全没有覆盖。

### 3.6 最小复现（离线、虚构数据、固定时间、tempfile）

```python
import os, tempfile, time
from pathlib import Path
from unittest.mock import patch

tmp = tempfile.TemporaryDirectory(prefix="k11_min_forge_")
os.environ["MAAMARU_DATA_DIR"] = str(Path(tmp.name) / "data")
os.environ["LOCALAPPDATA"] = str(Path(tmp.name) / "local")

from touken.flows.smith import SmithMixin
from touken.flows.report_judge import _is_fail
import panel.workflow as wf
import panel.server  # 注册 forge 积木

def drain(gen):
    msgs = []
    while True:
        try: msgs.append(next(gen))
        except StopIteration as s: return msgs, s.value

class Dev:
    def screenshot(self, force=False): return None

class Host(SmithMixin):
    def __init__(self, counts):
        self.device = Dev()
        self.current_location = "锻刀"
        self.counts = counts
    def navigate_to_stream(self, loc):
        self.current_location = loc
        if False: yield None
    def _read_sidebar_counts(self): return self.counts
    def _capture_inventory(self, phase=""):
        if False: yield None
    def _forge_events(self): return []

params = {"forge_limited": "true", "ten_speedup": True, "ten_batches": 5}
try:
    with patch.object(time, "sleep", lambda *_: None):
        # 库存不足出口 L2：total=50 十连需委托符45、加速符50，实际只有 5/3
        msgs, v = drain(Host({"委托符": 5, "加速符": 3}).limited_forge_stream(total=50))
        ok, detail = drain(wf._run_node(wf.NODE_REGISTRY["forge"], Host({"委托符": 5, "加速符": 3}),
                                        params, "unused.json"))[1]
    red_line = next(m for m in msgs if "库存不够" in m)
    assert "✗" in red_line and not _is_fail(red_line) and not red_line.lstrip().startswith("✗")
    assert (v.ok, v.status) == (True, None)
    assert (ok, detail) == (True, None)
    print("最小复现②通过（复现现状）:", repr(red_line), "-> node Verdict=", repr(v), "| _run_node=", (ok, detail))
finally:
    tmp.cleanup()
```

实测输出：`最小复现②通过（复现现状）: '[限锻] ✗ 库存不够：需要委托符 45、加速符 50，差得远呢，收摊' -> node Verdict= Verdict(ok=True, status=None) | _run_node= (True, None)`（退出码 0）。

## 4. ③ 刷花「远征补花队伍尚未恢复」判分真空

### 4.1 节点返回：为什么叫「判分真空」

- 入口：`SakuraMixin.sakura_stream` → 内部生成器 `_sakura_stream_impl`（`touken/flows/sakura.py:95-153`）。
- 触发：`touken/flows/sakura.py:150-153` 动态导入 `expedition_sakura.pending_restore()`，只要存在未恢复的远征补花记录（`touken/expedition_sakura.py:180-202`，状态非 `restored`、未超 `PENDING_MAX_AGE = 24h` 且文件结构可解析），就：
  ```python
  yield '[刷花] ✗ 远征补花队伍尚未恢复，请先执行远征管理恢复队伍'
  return None
  ```
  注意此时**安全拦截本身是生效的**：在清队、换刀、出阵之前直接返回，原队伍未动，`pending` 文件也保留（本单实测确认 `pending.exists() == True`）。问题只出在结果上报。
- 「真空」由三个条件叠加出来（本单全部实测）：
  1. `✗` 夹在 `[刷花] ` 标签之后，所以 `msg.lstrip().startswith("✗")` 为 **False**；而 `_FAIL_RE` 里根本不含 `✗` 字符，也没有「尚未恢复」「恢复」等词，所以 `_is_fail(msg)` 也是 **False**。
  2. `_sakura_stream_impl` 返回裸 `None`（违反 K5 提交说明「每个出口 return Verdict，不许默默 None」的字面约定，只是被外层 wrapper 兜成了 `Verdict`）。
  3. 外层 `sakura_stream` wrapper（`sakura.py:104-130`）累计 `fail_smell` 时只用 `_is_fail(msg) or str(msg).lstrip().startswith("✗")`（119-120 行）——两者皆 False，于是 `fail_smell=None` → `ok = fail_smell is None` = **True**（127 行）。随后 128-129 行做 `ok` 与 `status` 行首一致性检查：内部返回的 `status=None` 不以 `✓` 开头，`ok=True` 与它不一致，于是把 `status` 置回 `None`，最终返回 **`Verdict(ok=True, status=None)`**。
  4. 因为 `fail_smell` 是 None，`sakura.py` 外层（130 行）以及上层 `_run_node`（`panel/workflow.py:656` 要求 `fail_smell is not None`）**都不会打印 `[判分·质检]` 提示**。这句带 `✗` 的安全拒刷就像掉进了词表盲区，静悄悄变成绿。

### 4.2 上层接力与最终成绩单显示（离线实测结果）

刷花不在旧一键日课 `daily_stream` 步骤列表里（`daily.py:142-159`），也不在 `delegation.py` 的后勤积木集合里；实际路径是独立 `sakura` 脚本（含 `panel/agent.py:228` `run_sakura` 工具映射到的脚本 `sakura`）与任务流 `sakura` 积木：

| 路径 | 节点/积木接力 | 最终成绩单 / 面板状态（实测） |
| --- | --- | --- |
| 节点 `sakura_stream` | yield `[刷花] ✗ 远征补花队伍尚未恢复...` 后返回 `Verdict(True, None)`；pending 文件保留 | — |
| 独立 `sakura` 脚本（`panel/server.py:871-878` `_build_sakura` → `_wrap_inventory` → `worker.py`） | builder 原样 `yield from agent.sakura_stream`（875-878 行），`_wrap_inventory` 原样返回 Verdict | `worker.main()` 退出码 **0**（stdout 含 `[刷花] ✗ 远征补花队伍尚未恢复...`，随后是回本丸收尾行）；`ScriptRunner._pump` 给 **`status="completed"`** 和末条 **`[脚本] 完成 — run ...`**；不写 `latest_report.json`（非日课/任务流）；`incident_feed` 不立案；`panel/agent.py` AI 工具若查结果也只看运行状态/日志 |
| 任务流 `sakura` 积木（`panel/server.py:2196-2199` `_wf_node` → `_build_sakura`；`detail` 只挂了 `_equip_warning_status`） | `_run_node` 收到 `Verdict(True, None)` → 返回 `(True, None)`（`workflow.py:659`）；`run_workflow` 用 `"✓"` 兜底（928 行） | 实测 `run_workflow` 返回 `True`，`latest_report.json`：`all_green=True`、`steps=[{"name": "刷花", "status": "✓"}]`，日志含 `  刷花: ✓` 与 `[工作流] 全部跑完，全绿`，无 `[判分·质检]`，ntfy 走 `all_green` 全绿推送，worker `rc=0` → `completed`。玩家先看到日志里的 `✗ 尚未恢复`，紧跟着看到成绩单「刷花: ✓ / 全绿 / 完成」 |

顺带一个同入口 builder 假绿：`_build_sakura` 对非法队号（`panel/server.py:872-874`）yield `"[刷花] 请先选择部队一到五；全本丸轮刷不使用预设名单，未清队"` 后裸 `return`（返回 `None`），实测 `_is_fail=False`，经 `wf._run_node` 返回 **`(True, None)`**（同样无 Verdict、无 `fail_smell`）。

### 4.3 应有结果 / 当前结果 / 依据

| 项 | 内容 |
| --- | --- |
| 应有结果 | 安全拒刷、不动队伍和 pending 记录的行为应保持；要修的是**结果上报**。上报颜色交主线定：若「远征补花未恢复所以本次刷花没跑成」算未完成 → 节点返回 `Verdict(False, "✗ 远征补花队伍尚未恢复...")`，成绩单行、`all_green`、任务状态同步非全绿；若算「按保护规矩主动让位/跳过」→ 返回明确的跳过型 `Verdict`（`status` 用 `⏭` 或明确的跳过文案，并与工作流/日课对跳过前缀的判定对齐），不要发 `✗` 话术再配全绿。关键是消息语义、`Verdict.ok`、成绩单行、`all_green` 和任务最终状态五者一致，且能被质检或判分明确覆盖，不留词表真空。 |
| 当前结果 | 节点发 `✗` 话术却返回 `Verdict(True, None)`；工作流成绩单行变成 `"✓"`、`all_green=True`、`_finale` 报「全绿」、ntfy 推全绿；独立单跑 `worker rc=0` → `completed` + `[脚本] 完成`；全程无质检日志。pending 记录本身仍在，下次刷花还会继续被同一句拒刷并继续报绿，形成「永远被拒刷、每次都报全绿完成」的循环。 |
| 依据（符号 + 相对路径） | `SakuraMixin.sakura_stream` 与 `_sakura_stream_impl`（`touken/flows/sakura.py:95-153`，尤其 119-130、150-153 行）；`pending_restore`（`touken/expedition_sakura.py:180-202`）；`_is_fail` / `_FAIL_RE`（`touken/flows/report_judge.py:54-66`）；`_build_sakura`（`panel/server.py:871-878`）及 `sakura` 节点注册（`panel/server.py:2190-2199`）；`_run_node` / `run_workflow` / `_flush_report` / `_finale`（`panel/workflow.py:599-673,917-929`）；`_wrap_inventory`（`panel/server.py:347-453`）；`main`（`panel/worker.py:79-81`）与 `ScriptRunner._pump`（`panel/script_runner.py:356-375`）；`notify_daily_report`（`touken/notify.py:70-99`） |

### 4.4 现有测试（均已通过，未修复）

- `tests/test_sakura_batch.py:346` `test_verdict_pending_restore_is_green_by_wordtable`：测试名与注释直接写明「口径存疑守卫：『✗ 远征补花队伍尚未恢复』夹在 `[刷花]` 前缀后面，现行的词表与『✗ 开头』判定都抓不到它（判绿），迁移保持原色」。断言 `verdict.ok is True` 且 `verdict.status is None`（用 `Batch` 宿主 + `monkeypatch` 让 `pending_restore` 返回 True）。
- `tests/test_sakura_batch.py:419` 另有刷花「安全上限收工」词表判绿的守卫测试（属刷花另一出口，非本类，仅说明刷花词表口径守卫都在节点层）。
- **缺口**：没有任何测试覆盖该出口经过 `panel/server.py` `_build_sakura`、`_run_node`、`run_workflow` 的 `all_green` 或 `worker.main()` / `_pump` 后的状态；`test_sakura_batch.py` 里的 `Batch` 也没有走真实 `pending_restore()` 文件读取（本单最小复现补上了真实 `PENDING` JSON 文件 + 固定时间读取）。

### 4.5 最小复现（离线、虚构数据、固定时间、tempfile）

```python
import json, os, tempfile, time
from pathlib import Path
from unittest.mock import patch

tmp = tempfile.TemporaryDirectory(prefix="k11_min_sakura_")
os.environ["MAAMARU_DATA_DIR"] = str(Path(tmp.name) / "data")
os.environ["LOCALAPPDATA"] = str(Path(tmp.name) / "local")

T = 1800000000  # 固定时间
import touken.expedition_sakura as es
from touken.flows.sakura import SakuraMixin
from touken.flows.report_judge import _is_fail

es.PENDING = Path(tmp.name) / "expedition_sakura_pending.json"
snap = {str(i): {"serial_id": str(910000 + i), "sword_id": 100 + i} for i in range(1, 7)}
es.PENDING.write_text(json.dumps({
    "version": 1, "team_no": 3, "snapshot": snap,
    "status": "training", "started_at": T - 60,
}), encoding="utf-8")

try:
    with patch.object(time, "time", return_value=T):
        assert es.pending_restore() is not None  # 走真实 pending_restore 读临时 JSON
        g = SakuraMixin().sakura_stream(team_no=5)
        msgs = []
        while True:
            try: msgs.append(next(g))
            except StopIteration as s:
                v = s.value; break
    assert msgs == ["[刷花] ✗ 远征补花队伍尚未恢复，请先执行远征管理恢复队伍"]
    assert _is_fail(msgs[0]) is False and not msgs[0].lstrip().startswith("✗")
    assert (v.ok, v.status) == (True, None)
    assert es.PENDING.exists()  # 安全拦截生效：队伍记录未动
    print("最小复现③通过（复现现状）: msg=", msgs[0], "| Verdict=", repr(v))
finally:
    tmp.cleanup()
```

实测输出：`最小复现③通过（复现现状）: msg= [刷花] ✗ 远征补花队伍尚未恢复，请先执行远征管理恢复队伍 | Verdict= Verdict(ok=True, status=None)`（退出码 0）。

## 5. 跨三类共性的上层放大器（主线若修颜色需一并知道）

这三类里有两类（手入、锻刀 F1/L3/L4 在部分上层）即便底层改成 `Verdict(False)`，单靠改节点仍未必能让面板任务状态变红：

1. **`panel/worker.py:79-81` 不接返回值、不扫词表**：普通单跑（`repair`、`forge`、`sakura`、`daily` 以及多数非工作流脚本）只要不抛异常就退出 0 → `completed` + `[脚本] 完成`。现有的运行状态测试 `tests/test_workflow_run_status.py:13` `test_failed_recovery_reaches_panel_as_incomplete_run` 只测了抛 `FlowAborted` → `EXIT_FLOW_ABORTED` 的分支，没测「返回 `Verdict(False)` 但不抛异常」的情况。
2. **`panel/workflow.py` 的 `ok` 与 `status` 两套判据并行**：
   - 是否触发翻车恢复/断点看 `ok`（936 行），但回本丸一成功就 `continue` 且不改 `completed`/`failed_breakpoint`（959-961 行）；
   - 成绩单行字、`all_green`、`_finale` 翻车列表、`report_partial` 的 `failed` 全看 `status` 行首 `✗/⚠`（603-604、668-669、928-929、1042 行）。于是 `ok=False` + `status="✓..."` 能在恢复成功时拿到完全全绿，在恢复失败时拿到「json 全绿 + 任务 failed」。
   - 普通自定义工作流在 `_build_workflow`（`panel/server.py:2333-2334`）里只有时间表/委托/内置日课预设才会把 `completed=False` 转成 `FlowAborted`，普通自定义工作流 `completed=False` 走到这一层也不会额外抛错（虽然 `failed_breakpoint` 非 None 时会先抛 `WorkflowFailed`）。

本单只陈述链路与实测结果，不建议具体修法（留给主线拆单）。

## 6. 未验证项

1. 全部结论均来自离线合成输入 + 真实生成器 / 真实 `_run_node` / 真实 `run_workflow` / 真实 `worker.main()` / 真实 `pending_restore` 实跑，以及静态代码核对；**未开游戏、未连模拟器、未跑真实 OCR/模板识别**，不声称实机表现已验证。
2. `worker.main()` 的退出码是在进程内捕获 `SystemExit` 验证的（无异常正常走完即 rc=0）；`ScriptRunner._pump` 的 `completed` 状态与 `[脚本] 完成` 文案是用伪 `proc`（`wait() -> 0`）同步调用真实 `_pump` 验证的，未起真实子进程管道。
3. 手入 `_repair_open_select_screen` 返回 False 时「真空位」与「选人界面没打开」各自在真机上的出现频率未统计；只核实了代码两个 False 出口共用同一句话。
4. 日服路径未纳入本三类复核（K5 存疑点本身为国服迁移批；日服 `jp_repair.py`、`jp_expedition_sakura.py` 等有独立的 `SallyStop` 机制，不在本单展开）。

## 7. 需要主线决定的问题

1. **手入位满的颜色与原因拆分**：手入位满算「正常跳过（绿 / `⏭`）」还是「未完成（红）」？若位满算跳过，`repair_loop.py:72` 的 `ok` 是否改 True 并把「选人界面没打开（真未打开）」从「位满」话术里拆出来判红？在定之前，`ok=False` + `✓` 行字的组合本身是否需要先统一契约？
2. **锻刀 5 个词表假绿失败分支 + L0 + builder 4 出口的分类**：库存读不出 / 库存不够、刀位腾位失败、进不了十连/单锻页（炉子都在烧）、三炉都在烧或炉况扫描空导致 0 点火、参数校验拒绝——分别算红失败还是正常停手/跳过？若算正常停手，是否同意把带 `✗` 的话术改成不带 `✗` 的正常收工/跳过话术（涉及日志文案变动）？`_ensure_forge_capacity` 内层 `dismantle_stream` 的红 Verdict 被吞导致「迁移后由红变绿」那一条，是否按 K5 红线优先改回失败？
3. **刷花「远征补花队伍尚未恢复」算红还是算安全让位跳过**：若算让位跳过，`status` 前缀用 `⏭` 还是 `✓`（`⏭` 在 `workflow._finale`/`all_green` 下不进 fails，但旧 `daily._is_success_status` 只认 `✓`，跨层标记需要统一）？
4. **是否单独立项修两个共性放大器**：(a) `worker.py` 是否接生成器返回的 `Verdict` / `bool` 并转成非零退出码（影响面是所有不抛异常的单跑脚本，需回归确认哪些老节点靠「只 yield 不抛错」）； (b) `workflow.py` / `daily.py` 的 `all_green` 与成绩单行是否改为同时参考 `ok` 和 `status`，以及 `ok=False` 恢复成功时 `completed` 仍保持 True 是否符合「翻车即停 / 部分完成」的委托语义（与 K12 验收也有关）。

## 8. 现有测试复跑命令与结果

在仓库根目录执行（离线通过）：

```bash
.venv/Scripts/python.exe -X utf8 -m pytest -q tests/test_smith_ocr.py tests/test_daily_repair.py tests/test_repair_split.py tests/test_sakura_batch.py tests/test_workflow.py tests/test_daily_workflow.py tests/test_workflow_run_status.py tests/test_incidents.py
```

实测结果：`292 passed, 1 warning, 13 subtests passed in 8.18s`（唯一 warning 为 StarletteDeprecationWarning，与测试内容无关）。

## 9. 附录：一键离线复核全部现状断言（供 K3 / 主线独立复跑）

下面脚本只使用 `tempfile.TemporaryDirectory()`（退出自动清理）和虚构 ID、固定时间 `T=1800000000`，在任何 `touken` / `panel` import 之前把 `MAAMARU_DATA_DIR` 和 `LOCALAPPDATA` 指到临时目录；禁掉 `time.sleep` 与 ntfy 网络推送，不碰真实 ADB（`read_events`、`sync_receipts` 在打桩列表里）。所有断言描述**当前行为**，因此退出码 0 且打印 `passed` 即证明现状全部复现；不用 `rm -rf`。

```bash
.venv/Scripts/python.exe -B -X utf8 - <<'PY'
import io
import json
import os
import sys
import tempfile
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

T = 1800000000  # 固定时间：2027-01-15 06:40:00 UTC
tmp = tempfile.TemporaryDirectory(prefix="k11_audit_")
td = Path(tmp.name)
os.environ["MAAMARU_DATA_DIR"] = str(td / "data")
os.environ["LOCALAPPDATA"] = str(td / "local")


def drain(gen):
    msgs = []
    while True:
        try:
            msgs.append(next(gen))
        except StopIteration as s:
            return msgs, s.value


from touken.flows.report_judge import Verdict, _is_fail
import touken.expedition_sakura as es
import touken.flows.smith as smith_mod
import touken.flows.daily as daily_mod
from touken.flows.daily import DailyMixin
from touken.flows.repair_loop import RepairLoopMixin
from touken.flows.smith import SmithMixin
from touken.flows.sakura import SakuraMixin
import panel.workflow as wf
import panel.script_runner as sr
import panel.server as server
from panel import worker

wf.STATUS_DIR = td / "wf_state"
daily_mod.STATUS_DIR = td / "daily_state"


class FakeDevice:
    adb_path = None
    adb_address = None

    def screenshot(self, force=False):
        return None


class BaseAgent:
    def __init__(self):
        self.device = FakeDevice()
        self.current_location = "本丸"
        self.config = {"repair": {}}
        self.nav_ok = True

    def navigate_to_stream(self, loc):
        self.current_location = loc if self.nav_ok else "半路"
        if False:
            yield None

    def _popup_sweep(self, *a, **kw):
        return True

    def quick_peek(self, **kw):
        pass

    def set_progress(self, _):
        pass

    def _daily_update_gate(self):
        yield "[日课] 更新门卫通过（虚构）"
        return True


class RepairAgent(RepairLoopMixin, BaseAgent):
    def _repair_config(self):
        return {"blacklist": [], "speedup_teams": []}

    def _repair_sword_lookup(self, zh):
        return None

    def _repair_speedup_mark(self, t):
        return None

    def _repair_goto_room(self):
        yield "[手入] 已到修复状况页（虚构）"
        return True

    def _repair_open_select_screen(self):
        return False


class DailyRepairHost(DailyMixin):
    def __init__(self, r_ag):
        self.r_ag = r_ag
        self.config = {"daily": {}}
        self.device = FakeDevice()

    def _daily_update_gate(self):
        yield "[日课] 更新门卫通过（虚构）"
        return True

    def set_progress(self, _):
        pass

    def _repair_config(self):
        return {"blacklist": [], "speedup_teams": []}

    def repair_stream(self, **kw):
        return self.r_ag.repair_stream(**kw)


class ForgeAgent(SmithMixin, BaseAgent):
    def __init__(self, **kw):
        super().__init__()
        self.current_location = "锻刀"
        self.slot_action = kw.get("slot_action")
        self.collect = kw.get("collect", (True, None))
        self.counts = kw.get("counts", {"委托符": 90, "加速符": 90})
        self.caps = list(kw.get("caps", [(190, 200)]))
        self.enter_ok = kw.get("enter_ok", True)
        self.back_ok = kw.get("back_ok", True)

    def _scan_slots(self):
        return self.slot_action

    def _collect_slot(self, cy):
        return self.collect

    def _read_sidebar_counts(self):
        return self.counts

    def _read_capacity(self):
        return self.caps.pop(0) if len(self.caps) > 1 else self.caps[0]

    def _enter_fast_forge(self, size):
        return self.enter_ok

    def _back_to_status(self):
        return self.back_ok

    def _capture_inventory(self, phase=""):
        if False:
            yield None

    def dismantle_stream(self, **kw):
        yield "[刀解] 虚构刀解未成功（返回红 Verdict）"
        return Verdict(False, "✗ 虚构刀解失败")

    def _shugo_loop_stream(self, flag):
        yield "[习合] 虚构习合"
        return 0

    def _forge_events(self):
        return []


class SakuraAgent(SakuraMixin, BaseAgent):
    pass


def run_worker_script(script_key, agent, params):
    with patch.object(server, "_make_agent", return_value=agent), \
         patch("touken.game_state.read_events", return_value=[]), \
         patch("touken.sword_receipts.sync_receipts", return_value={"written": 0, "reconciled": 0}):
        old_argv = sys.argv[:]
        sys.argv = ["worker.py", script_key, str(td / "touken.json")]
        os.environ["MAAMARU_WORKER_PARAMS"] = json.dumps(params, ensure_ascii=False)
        out = io.StringIO()
        try:
            with redirect_stdout(out):
                try:
                    worker.main()
                except SystemExit as e:
                    rc = e.code
                else:
                    rc = 0
        finally:
            sys.argv = old_argv
            os.environ.pop("MAAMARU_WORKER_PARAMS", None)
    return rc, out.getvalue().splitlines()


def pump_status(rc_code, script_key):
    p = type("P", (), {"stdout": [], "wait": lambda self: rc_code,
                       "poll": lambda self: rc_code})()
    appended = []

    class Store:
        def append(self, run_id, script, msg):
            appended.append(msg)

    class Tele:
        def finish_run(self, *a):
            pass

        def run_summary(self, *a):
            return {}

    r = sr.ScriptRunner(server="cn")
    r._proc = p
    with patch.object(sr, "get_store", return_value=Store()), \
         patch.object(sr, "_telemetry_for_script", return_value=Tele()), \
         redirect_stdout(io.StringIO()):
        r._pump(p, "run-k11", script_key)
    return r.last_run_result, [m for m in appended if m.startswith("[脚本]")]


def run_wf_case(node, agent, wf_dir):
    wf.STATUS_DIR = wf_dir
    msgs = []
    ret = None
    exc = None
    try:
        gen = wf.run_workflow(str(td / "c.json"), [node], make_agent=lambda _: agent,
                              after="none", notify_report=False)
        while True:
            try:
                msgs.append(next(gen))
            except StopIteration as s:
                ret = s.value
                break
    except Exception as e:
        exc = type(e).__name__
    payload = json.loads((wf_dir / "latest_report.json").read_text(encoding="utf-8"))
    return ret, exc, payload, msgs


try:
    # ---------- ① 手入位满 ok=False 配 ✓ 行 ----------
    r_msgs, r_v = drain(RepairAgent().repair_stream(use_speedup=False))
    assert (r_v.ok, r_v.status) == (False, "✓ 手入位全占用，本步跳过")
    assert _is_fail(r_msgs[-1]) is True

    with patch("time.sleep", lambda *_: None), \
         patch("touken.notify.notify_daily_report", return_value=True), \
         patch("touken.notify.notify_destination", return_value="test-channel"):
        d_msgs, _ = drain(DailyRepairHost(RepairAgent()).daily_stream(only=["手入"], after="none"))
    d_payload = json.loads((daily_mod.STATUS_DIR / "latest_report.json").read_text(encoding="utf-8"))
    assert d_payload["all_green"] is True and d_payload["steps"] == [{"name": "手入", "status": "✓ 手入位全占用，本步跳过"}]
    assert "[日课] 全部跑完，全绿" in d_msgs

    ret_a, exc_a, p_a, msgs_a = run_wf_case({"type": "repair", "params": {}}, RepairAgent(), td / "wf_r_a")
    assert ret_a is True and exc_a is None and p_a["all_green"] is True
    assert p_a["steps"] == [{"name": "手入", "status": "✓ 手入位全占用，本步跳过"}]
    assert "【工作流】这块翻车了，先试着回本丸看看现场……" in msgs_a and "[工作流] 全部跑完，全绿" in msgs_a

    wb_agent = RepairAgent()
    wb_agent.nav_ok = False
    ret_b, exc_b, p_b, msgs_b = run_wf_case({"type": "repair", "params": {}}, wb_agent, td / "wf_r_b")
    assert exc_b == "WorkflowFailed" and p_b["all_green"] is True and "[工作流] 全部跑完，全绿" in msgs_b

    rc_r, out_r = run_worker_script("repair", RepairAgent(), {})
    st_r = pump_status(rc_r, "repair")
    assert rc_r == 0 and st_r[0] == ("run-k11", "completed") and st_r[1][-1].startswith("[脚本] 完成")
    print("① repair_stream:", repr(r_v))
    print("  daily_stream all_green=True, 成绩单行:", d_payload["steps"][0])
    print("  run_workflow(回本丸成功) ret=True / all_green=True / 行:", p_a["steps"][0])
    print("  run_workflow(回本丸失败) exc=WorkflowFailed，但 json all_green 仍为:", p_b["all_green"])
    print("  单跑 repair: worker rc=", rc_r, "面板最终状态=", st_r[0][1], "末条=", st_r[1][-1])

    # ---------- ② 锻刀系假绿 ----------
    with patch.object(smith_mod.time, "sleep", lambda *_: None):
        f1_msgs, f1_v = drain(ForgeAgent(slot_action=("完成", 205), collect=(False, None), caps=[(200, 200)], back_ok=False)
                              .forge_stream(times=3, capacity_action="dismantle"))
        l1_msgs, l1_v = drain(ForgeAgent(counts={"委托符": None, "加速符": None}).limited_forge_stream(total=10))
        l2_msgs, l2_v = drain(ForgeAgent(counts={"委托符": 5, "加速符": 3}).limited_forge_stream(total=50))
        l3_msgs, l3_v = drain(ForgeAgent(caps=[None]).limited_forge_stream(total=10, capacity_action="stop"))
        l4_msgs, l4_v = drain(ForgeAgent(enter_ok=False).limited_forge_stream(total=10))
        l0_msgs, l0_v = drain(ForgeAgent(slot_action=None).forge_stream(times=3))

    five_fail_green = [("F1 普通锻腾位失败", f1_v, f1_msgs), ("L1 库存读不出", l1_v, l1_msgs),
                       ("L2 库存不够", l2_v, l2_msgs), ("L3 限锻刀位失败", l3_v, l3_msgs),
                       ("L4 进不了配比页", l4_v, l4_msgs)]
    for name, v, ms in five_fail_green:
        red_lines = [m for m in ms if "✗" in m]
        assert v.ok is True, (name, v)
        assert red_lines and all(not _is_fail(m) and not m.lstrip().startswith("✗") for m in red_lines), (name, red_lines)
    assert l0_v.ok is True and l0_v.status == "✓ 收工：点了 0 炉" and not any("✗" in m for m in l0_msgs)

    class InnerDismantleFailAgent(ForgeAgent):
        def _back_to_status(self):
            return True

        def dismantle_stream(self, **kw):
            yield "[刀解] 确认弹窗没出现，放弃"
            return Verdict(False, "✗ 确认弹窗没出现，放弃")

    with patch.object(smith_mod.time, "sleep", lambda *_: None):
        ok_id, det_id = drain(wf._run_node(
            wf.NODE_REGISTRY["forge"], InnerDismantleFailAgent(caps=[(200, 200)]),
            {"forge_limited": "true", "ten_speedup": True, "capacity_action": "dismantle", "ten_batches": 1},
            str(td / "c.json")))[1]
    assert (ok_id, det_id) == (True, "✓ 收工：锻了 0 把（0 发十连），认出 0 把")

    ok_l1, det_l1 = drain(wf._run_node(wf.NODE_REGISTRY["forge"], ForgeAgent(counts={"委托符": None, "加速符": None}),
                                      {"forge_limited": "true", "ten_speedup": True, "ten_batches": 1}, str(td / "c.json")))[1]
    assert (ok_l1, det_l1) == (True, None)

    with patch.object(smith_mod.time, "sleep", lambda *_: None):
        ret_f, exc_f, p_f, msgs_f = run_wf_case(
            {"type": "forge", "params": {"forge_limited": "true", "ten_speedup": True, "ten_batches": 5}},
            ForgeAgent(counts={"委托符": 0, "加速符": 0}), td / "wf_f_l2")
        assert ret_f is True and p_f["all_green"] is True and p_f["steps"] == [{"name": "锻刀", "status": "✓"}]
        assert not any("判分·质检" in m for m in msgs_f)

    rc_f, out_f = run_worker_script("forge", ForgeAgent(counts={"委托符": 0, "加速符": 0}),
                                    {"forge_limited": "true", "ten_speedup": True, "ten_batches": 5})
    assert rc_f == 0 and any("✗ 库存不够" in l for l in out_f)

    for bp in ({"forge_limited": "bad"}, {"forge_limited": "false", "times": 999},
               {"forge_limited": "false", "event_recipe": "yes"}, {"forge_limited": "false", "single_speedup": "yes"}):
        assert drain(wf._run_node(wf.NODE_REGISTRY["forge"], ForgeAgent(), bp, str(td / "c.json")))[1] == (True, None)

    for label, v, ms in five_fail_green:
        print("②", label, "->", repr(v), "| 节点带✗行被_is_fail判红数=0")
    print("② L0 炉况扫描空(无✗行直接收工) ->", repr(l0_v))
    print("  内层刀解红Verdict被外层覆盖: _run_node=", (ok_id, det_id), "（旧词表该行_is_fail=True）")
    print("  _run_node(L1)=", (ok_l1, det_l1), "工作流 L2 成绩单行=", p_f["steps"][0], "all_green=True 且无质检日志")
    print("  单跑 forge(库存不够) worker rc=", rc_f, "但日志含 ✗ 库存不够；4 个 builder 参数拒绝出口 _run_node 全返回 (True, None)")

    # ---------- ③ 刷花远征补花队伍尚未恢复 ----------
    pending_file = td / "pending.json"
    es.PENDING = pending_file
    snap = {str(i): {"serial_id": f"91000{i}", "sword_id": 100 + i} for i in range(1, 7)}
    pending_file.write_text(json.dumps({"version": 1, "team_no": 3, "snapshot": snap,
                                        "status": "training", "started_at": T - 60}), encoding="utf-8")
    with patch("time.time", return_value=T):
        s_msgs, s_v = drain(SakuraAgent().sakura_stream(team_no=5))
        assert (s_v.ok, s_v.status) == (True, None) and pending_file.exists()
        assert _is_fail(s_msgs[0]) is False and not s_msgs[0].lstrip().startswith("✗")
        node_s = wf.NODE_REGISTRY["sakura"]
        ok_s, det_s = drain(wf._run_node(node_s, SakuraAgent(), {"team_no": "5"}, str(td / "c.json")))[1]
        assert (ok_s, det_s) == (True, None)
        ret_s, exc_s, p_s, msgs_s = run_wf_case({"type": "sakura", "params": {"team_no": "5"}}, SakuraAgent(), td / "wf_s")
        assert ret_s is True and p_s["all_green"] is True and p_s["steps"] == [{"name": "刷花", "status": "✓"}]
        assert not any("判分·质检" in m for m in msgs_s)
        rc_s, out_s = run_worker_script("sakura", SakuraAgent(), {"team_no": "5"})
        st_s = pump_status(rc_s, "sakura")
        assert rc_s == 0 and st_s[0] == ("run-k11", "completed") and any("✗ 远征补花队伍尚未恢复" in l for l in out_s)
    print("③ sakura_stream:", repr(s_v), "pending 记录保留:", pending_file.exists(), "_is_fail=False 且行首不是✗")
    print("  _run_node=", (ok_s, det_s), "工作流 steps=", p_s["steps"], "all_green=True 且无质检日志")
    print("  单跑 sakura worker rc=", rc_s, "面板状态=", st_s[0][1], "末条=", st_s[1][-1])

    print("K11 audit repro checks passed (all assertions describe current behavior)")
finally:
    tmp.cleanup()
PY
```

本次在仓库根目录实测运行结果（退出码 0）：

```text
① repair_stream: Verdict(ok=False, status='✓ 手入位全占用，本步跳过')
  daily_stream all_green=True, 成绩单行: {'name': '手入', 'status': '✓ 手入位全占用，本步跳过'}
  run_workflow(回本丸成功) ret=True / all_green=True / 行: {'name': '手入', 'status': '✓ 手入位全占用，本步跳过'}
  run_workflow(回本丸失败) exc=WorkflowFailed，但 json all_green 仍为: True
  单跑 repair: worker rc= 0 面板最终状态= completed 末条= [脚本] 完成 — run run-k11
② F1 普通锻腾位失败 -> Verdict(ok=True, status='✓ 收工：点了 0 炉') | 节点带✗行被_is_fail判红数=0
② L1 库存读不出 -> Verdict(ok=True, status=None) | 节点带✗行被_is_fail判红数=0
② L2 库存不够 -> Verdict(ok=True, status=None) | 节点带✗行被_is_fail判红数=0
② L3 限锻刀位失败 -> Verdict(ok=True, status='✓ 收工：锻了 0 把（0 发十连），认出 0 把') | 节点带✗行被_is_fail判红数=0
② L4 进不了配比页 -> Verdict(ok=True, status='✓ 收工：锻了 0 把（0 发十连），认出 0 把') | 节点带✗行被_is_fail判红数=0
② L0 炉况扫描空(无✗行直接收工) -> Verdict(ok=True, status='✓ 收工：点了 0 炉')
  内层刀解红Verdict被外层覆盖: _run_node= (True, '✓ 收工：锻了 0 把（0 发十连），认出 0 把') （旧词表该行_is_fail=True）
  _run_node(L1)= (True, None) 工作流 L2 成绩单行= {'name': '锻刀', 'status': '✓'} all_green=True 且无质检日志
  单跑 forge(库存不够) worker rc= 0 但日志含 ✗ 库存不够；4 个 builder 参数拒绝出口 _run_node 全返回 (True, None)
③ sakura_stream: Verdict(ok=True, status=None) pending 记录保留: True _is_fail=False 且行首不是✗
  _run_node= (True, None) 工作流 steps= [{'name': '刷花', 'status': '✓'}] all_green=True 且无质检日志
  单跑 sakura worker rc= 0 面板状态= completed 末条= [脚本] 完成 — run run-k11
K11 audit repro checks passed (all assertions describe current behavior)
```
