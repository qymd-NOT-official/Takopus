# K12 · 小判续派验收用例

2026-12-23 · k3.2-flash-G · 只覆盖**国服**「委托 → 远征 → 这次为秘宝攒小判 → 归来后自动续派」。日服未接入该续派入口，不在本单范围。
格式沿用[委托验收清单](delegation-acceptance.md)六栏；来源依据为[委托路线图](delegation-roadmap.md) M4 小判远征条目（含 2026-12-22 实机记录）及当前代码静态核对。

**填写纪律**：各条「实际结果」按要求**留空待实测**；跑过才回填时间、环境（本机实机 / 隔离离线回放）、提交号、run_id 与证据路径。未回填一律视同未验，模拟通过不等于实机通过。

## 通用口径（九项共用，先读再测）

以下结论来自静态阅读（基线提交 `eb8a025`），尚未在本单做实机验证：

- **开关与次数**：
  - `kobanDispatch` 默认 `False`；不勾「这次为秘宝攒小判」时不走小判预算模式（[delegation.py](../panel/delegation.py) `koban` 判定）。前端切走远征目标或取消勾选会自动把 `kobanRepeats` 归零（[DelegatePanel.vue](../panel/frontend/src/components/report/DelegatePanel.vue)）。
  - `kobanRepeats = N` 合法值为整数 `0~3`，非法值（`True/-1/4/1.5` 等）抛 `ValueError("每队最多续派 0 到 3 趟")`。`N` 的含义是**首趟之外最多再派 N 趟**，因此每队出发总上限 = **首趟 1 次 + 续派 N 次 = 1+N 趟**；`N=0` 是「只派首趟，归来自己收」。
  - `N >= 1` 且首趟至少派出一队时，小判任务每队维护一个剩余续派额度 `left`（初值 = `N`），每续派一次减 1；`left` 减到 0 的那一趟回来后**只收不派**，收完不再挂新等待。界面选项写「每队最多再派 n 趟」，核对单写「每队原图最多再派 N 趟，含末趟收取」——「含末趟收取」指**末趟归来也会去收**，不是「总共只派 N 趟」。
- **归来计时**：只认本次实际派出且写进远征记录（`expedition_records`）的新记录（与派出前快照不同、地图一致、字段可解析）。`due = dispatched_at + duration_min*60 + 5`（出发时刻 + 远征时长 + **5 秒**余量）；只有 `due < goal.end`（秘宝结束时间戳）才进 `pending`。每次 `park` 对 `reason == "koban"` 会把参数收敛为 `{"workflow_id": "builtin-koban-return", ...}`，名称固定「秘宝小判远征」，同一逻辑根 `workflow_wait_root` 只保留**一条**等待记录，后续唤醒滚动更新 `wake_at` 和 `pending`。
- **「够钱」与减派口径**：收取后 `dispatch_stream` 的 `recheck` 重算 `forecast`：缺口 `gap = max(0, reserve - (stock - cost))`，即**扣除预计票费 `cost` 后仍达到保留小判 `reserveCash`** 就算够钱。只有 `allowed.get(team) == 原地图 code` 的候选队才留下，所以续派**只能少派或不派，不能加派首趟没派的队、不能换地图、不能突破 `left` 上限**。
- **收取范围 ≠ 重派范围**：共用 `_daily_expedition_step` 先跑 `collect_expedition_stream(redispatch=None)` 收取当前已归来的奖励（可能连带收掉刚被玩家或其他安排送回来的其他队奖励），再对过滤后的 `routes` 重派。因此「队2 的奖励在队4 那一轮被收了」本身不算抢派，要看**有没有派队2 出发**。
- **通用「哪些队不能动」**：
  - 首趟：独立排班负责队（`scheduler.managed_teams()`）、本次委托预留队（演练/出阵/日课 `reservations`）、`skipDispatch` 指定不派队，全部强制 `enabled=False`；不刷花（`sakura_before_dispatch=False`）、不套编队预设。
  - 续派段：`owned = managed_teams() | workflow_waits.waiting_teams()` 在 `expedition_routes` 直接剔除；玩家已另行派遣（记录时间戳或地图不符）的队剔除；远征仍在外未归（`remain > 0`）的队跳过；独立排班有临近派遣（`has_pending_dispatch`）时 `resume_due` 整批顺延不启动；runner 正忙时顺延。
  - 玩家接管：`player_control.held()` 为真时，`resume_due` 开头直接返回不启动，worker 内 `resume` 与 `recheck` 也各有拦截。
- **通用证明物**（每条实测都建议留存）：
  1. 核对单文本/截图与「今日时间表」中「秘宝小判远征」卡片截图（卡片文案来自 `public_records`：正常为「部队X 图 MM/DD HH:MM 归来，最多再派 k 趟 / 只收取」，接管中为「你在操作，交还后再继续」）。
  2. 隔离的 `workflow_waits.json`（及 `.bak`）或接口 `/api/day-timeline` 返回的 `workflow_waits` 快照（记录 `status` / `wake_at` / `reason` / `workflow_resume.pending` 的 `left`）。
  3. 运行日志全文与成绩单 `latest_report.json`：关键行包括 `[远征] 按小判委托派部队X去 …`、`[远征] 重新核对预算和队伍后无需或无法加派，本次只收取归来奖励`、`[小判远征] …已另行派遣，尊重新安排`、`[小判远征] 本次收派结束`、`[小判远征] 秘宝已结束，不再自动收派`。
  4. `expeditions.json` 各队 `dispatched_at` / `map_code` 前后快照（证明某队到底出没出发）+ 游戏内远征列表画面截图。
  5. 小判余额/结算依据：游戏内 `/home` 或同步资源事件里的 `money`、账房远征奖励入账记录（同一趟奖励只入一次）。

## 验收用例

九项实机均需**秘宝之里开放中**且小判首趟能真实派出（B 组性质）；离线部分可用虚构秘宝卡（固定 `end`）、虚构地图时长、`tmp_path` 隔离 `waits.json` / 状态文件回放。建议离线回放先行筛逻辑，再在活动期做实机确认。

### K12-01 默认不续（`kobanDispatch` 关闭；以及 `kobanRepeats=0` 只派首趟）

- [ ] **前置状态**：秘宝之里开放且票费有缺口。对照组 A：不勾「这次为秘宝攒小判」（`kobanDispatch=False`）。主测组 B：勾上 `kobanDispatch=True`，续派下拉保持默认「只派首趟，归来自己收」（`kobanRepeats=0`），部队2→D4、部队4→B1 可派，部队3 勾选「这次哪些队不派远征」（`skipDispatch=[3]`）。独立排班对部队2、4 关闭（避免独立排班自己收派干扰归因）。默认勾选状态确认：`kobanDispatch` 默认 False，`kobanRepeats` 默认 0。
- **操作**：两组分别开工委托；等首趟派出后推进到首趟归来时刻（实机等到点，离线把时钟拨过 `due`），再观察一个巡检周期。
- **预期画面**：主测组 B 核对单写「小判远征只派首趟，收取后按缺口减派，不刷花、不换队」；前端下拉显示「只派首趟，归来自己收」。**允许派几次**：每队首趟最多 1 次（首趟 `recheck` 发现够钱或队忙可减到 0 次），自动续派 **0 次**。首趟派出后不生成小判归来计时，`public_records()` 里没有 `name == "秘宝小判远征"` 的卡片；首趟归来后脚本不自动回来收，也不自动派第 2 趟。对照组 A 按常用远征安排走，同样无小判归来卡。**哪些队不能动**：部队3（`skipDispatch`）、独立排班接管队、本次预留队全程不动；任何队不刷花、不换预设编队。
- **预期消耗**：只发生首趟实际派出队伍的远征消耗；没有第 2 趟远征的出发与时间消耗；不消耗刷花资源；远征收益不在首趟归来后被小判脚本自动收取入账（对照组 A 若由常用/独立排班规则收取，需单独记清归属，不与本脚本混淆）。
- **如何确认**：拿什么证明——①核对单与下拉截图；②首趟出发后及拨过 `due` 后两份 `workflow_waits.json`（或时间表数据）均无 `builtin-koban-return` / `秘宝小判远征` 记录，运行日志无 `[小判远征] 预计 … 收取，等待期间可做其他事`；③`expeditions.json` 中各队只有首趟那 1 次新 `dispatched_at`，拨过 `due` 后不再变化；④部队3 的 `expeditions.json` 全程无变化。离线断言建议补：`agent._koban_watch` 为 `None`（未设置）。
- **实际结果**：

**对照与缺口**：`test_delegation.py:274 test_koban_dispatch_is_opt_in_and_only_uses_spare_teams` 已覆盖 `kobanDispatch=True` 默认 `repeats=0` 时的选队、`skipDispatch=[4]`、独立排班开启时不加派、无 `preset`、关闭 `sakura` 且不改动排班配置。**缺口**：未断言「不传 `kobanDispatch`（默认 False）时节点无 `koban_goal`」；未跑完首趟 `dispatch_stream` 断言 `repeats=0` 时不写 `_koban_watch`、不触发 `WorkflowPaused`、不 `park`（端到端首趟后无计时未在离线测试中锁死）。

### K12-02 两队错峰（短图先归先续、长图后归后续，互不抢派）

- [ ] **前置状态**：部队2 派 D4（时长 360 分钟），部队4 派 B1（时长 90 分钟），`kobanRepeats=1`（每队最多续派 1 趟，即每队总出发上限 2 次）；活动结束时间 `goal.end` 足够晚（晚于 T0+720 分钟）；独立排班关闭或不含 2、4。两队首趟都在 T0 实际出发成功。另备一队部队5 不派远征作为旁观对照队。
- **操作**：T0 首趟派出后进入等待，保持面板开启、不接管，依次经过 4 个唤醒点：①T0+90 分 5 秒（队4 首趟 `due`）；②队4 第 2 趟 `due`（约 T0+180 分）；③T0+360 分 5 秒（队2 首趟 `due`）；④队2 第 2 趟 `due`（约 T0+720 分）。每次唤醒记录实际日志与记录变化。
- **预期画面**：时间表只有**一张**「秘宝小判远征」卡片，文案逐轮体现各队 `left`（第①轮前两队都显示「最多再派 1 趟」；第①轮后队4 变「只收取」、队2 仍「最多再派 1 趟」；第②轮后只剩队2 的条目）。四次唤醒的重派序列（对应测试里的 `calls` 队号部分）依次为：**①派 `[4]`；②派 `[]`（只收不派）；③派 `[2]`；④派 `[]`（只收不派）**。每次唤醒都先执行收取，所以第②、④轮日志有收取动作是正常的（收的是当时已归来的奖励），判定「只收不派」看有没有新的派遣出发。结束后输出 `[小判远征] 本次收派结束`，卡片消失，根等待记录 `status == "completed"`。**允许派几次**：队4 共出发 2 次、队2 共出发 2 次；任何时刻队2 的续派都不会在第①、②轮提前触发，队4 第 2 趟回来后也不再派第 3 次。**哪些队不能动**：未到 `due` 的队不进入本轮 `routes` 触发重派（队4 第①轮续派时队2 仍在远征中，不能派队2）；`left=0` 的队不再派；旁观队部队5、独立排班/`waiting_teams` 占用队、`remain > 0` 在途队均不能动。
- **预期消耗**：队2、队4 各最多 2 趟远征的时间/士气消耗；每趟归来奖励只入账一次（第①~④轮收取各只收一次当时可归奖励，无重复结算）；不刷花、无刀装预设变更。
- **如何确认**：拿什么证明——①四个唤醒点的日志段，用 `\[远征\] 按小判委托派部队(\d)去 (\S+)` 统计每队出现次数恰好为 2（含首趟则各 2 次，首趟日志前缀可能按入口不同需与 `expedition_stream` 调用合并核对，最稳是看 `expeditions.json` 的 `dispatched_at` 变更次数各为 2 次且第二次变更只发生在对应轮次）；②第①轮结束后 `expeditions.json` 中队2 的 `dispatched_at` 与首趟完全相同、队4 已更新为新时间，且 `pending` 中队4 `left=0`、队2 `left=1`；③四轮 `workflow_waits.json` 中根记录始终同一条 `id`，`wake_at` 依次等于队4①due、队4②due、队2①due、队2②due，最终 `status="completed"` 且 `public_records()` 为空；④四次小判奖励结算记录与游戏内远征归来弹窗/收入一致。注意离线参考序列对应 `test_koban_returns_end_to_end` 的 `([4], [], [2], [])`。
- **实际结果**：

**对照与缺口**：`test_delegation.py:366 test_koban_returns_end_to_end` 已覆盖离线端到端的 `([4], [], [2], [])` 四轮动作序列、同一根记录 `waits.park("child", ...)` 滚动、最终 `status="completed"` 且 `public_records()` 清空。**缺口**：①测试 mock 的 `collect_expedition_stream` 只记 `"collect"`，未在「队4 归、队2 未归」时断言收取实现不触碰在途队（需实机画面核对）；②`repeats=2` 或 `3` 的 `left` 多级递减（2→1→0）未跑完整循环（现有只测了 N=1）；③两队**同一时刻**到点且 `left` 不同（一队 `left=1`、一队 `left=0` 同轮 `ready`）时只派前者未覆盖（N=1 错峰值恰好分开，见 K12-09）；④唤醒时 runner 正被其他任务占用导致顺延、稍后补触发（`resume_due` 的 `runner.is_running` 分支）未用小判记录测过。

### K12-03 收完够钱（收取后缺口闭合或部分闭合，只减派不硬派）

- [ ] **前置状态**：`kobanDispatch=True, kobanRepeats=2`（每队首趟外最多再派 2 趟，总上限 3 次出发）；首趟已派队2→D4、队4→B1。沿用测试预算参数：预计票费 `cost=1000`、保留小判 `reserveCash=30000`（故「够钱」线是 `stock - 1000 >= 30000`，即 `stock >= 31000`）。准备两种续派到点场景：A. 全部够钱——队4 归来收取后最新余额事件 `money=31000`（或更高）；B. 部分够钱/部分减派——收取后 `money=30900`（`balance=29900`，缺口 100，按现有试算只留 B1 短图队4、减掉 D4 队2，以 `forecast` 实际 `departures` 输出为准）。
- **操作**：在队4（或两队同到点）续派唤醒点触发 `koban_returns.resume`（或离线直接驱动 `dispatch_stream(..., returning=True)` + `resume` 后续挂逻辑），观察收取后的 `recheck` 结果与下一轮 `pending`。
- **预期画面**：收取照常完成；场景 A 日志出现 `[远征] 重新核对预算和队伍后无需或无法加派，本次只收取归来奖励`（若所有到点队都不派且没有其他未到期 `later` 队，紧接着输出 `[小判远征] 本次收派结束` 并收尾，卡片消失、根记录 `completed`；若还有别的队未到点，则只为未到期队保留等待，够钱队从 `pending` 中消失）。场景 B 只派仍被 `forecast` 选中的队（按现有参数示例只派队4、地图仍为 B1），队2 不派且不再出现在后续 `pending` 里。**允许派几次**：本次续派段，够钱队允许重派 **0 次**（哪怕它原本 `left=1` 或 `2`，剩余额度直接作废、绝不保留到下次补派）；仍缺钱且地图匹配队本次允许最多 **1 次** 重派；全任务全程任何队出发不超过 `1 + N` 次且只能来自首趟候选 `routes`。**哪些队不能动**：被 `recheck` 排除（够钱、余额读不出导致不派、不在 `allowed` 或地图不符）的队不能派；首趟 `routes` 之外的任何队（包括现在看起来闲着的其他队）不能新增进来；`left=0` 队不派；`player_control.held()` 时不派。
- **预期消耗**：只增加本次收取的远征归来小判（余额 `stock` 增加），够钱队不发生新一轮远征出发；无刷花消耗；未开箱箱子不因本流程被自动开启（代码只把箱子当试算信息展示，不开箱）。
- **如何确认**：拿什么证明——①收取前后两笔余额事件（`game_state.available_events` 的 `currency.money` 或同步库存事实，含 `observed_at` 时间戳）与手算 `balance = stock - cost`；②`expeditions.json` 对比：场景 A 队2、队4 的 `dispatched_at` 在续派唤醒后**都保持首趟时间不变**；场景 B 只有队4 的 `dispatched_at` 更新且 `map_code` 仍为 `B1`，队2 不变；③日志含「重新核对预算和队伍后无需或无法加派」与「本次收派结束」（场景 A 无 later 时）；④结束后 `pending` 不再包含被减派的队，最终根记录 `status="completed"`；⑤成绩单该项远征步骤为绿（`Verdict(True)`，只收不派不是失败）。
- **实际结果**：

**对照与缺口**：`test_delegation.py:299 test_koban_dispatch_rechecks_after_collection`（`daily` 取 False/True 两组）已覆盖**首趟**收取后 `money=31000 → 两队都不派`、`30900 → 只派 [4]`、`1000 → [2,4]`，以及 `owned`（排班变动）和 `failed`（结算未确认不加派）和 `expired`（活动卡消失不加派）。`test_koban_returns_end_to_end` 覆盖了 `resume` 的续派挂起链路。**缺口**：余额减派参数化测试只跑在首趟（`repeats=0`、`returning=False`），**没有**以 `returning=True` 且断点 `left>0` 直接测「续派途中收完够钱」：未断言 `resume` 里被减派队不进入新 `pending`（靠 `row == before` 跳过的逻辑只在续派段生效）、未断言全减派时不抛 `WorkflowPaused` 而直接结束；「一队够钱减派、另一队继续派」的混合场景在续派段无专门断言。

### K12-04 手动改派（玩家改了队伍去向，脚本尊重现状）

- [ ] **前置状态**：小判等待中，断点 `pending` 含队4（`code="B1"`, `stamp="S1"`, `left=1`, `due` 即将到点）与队2（`code="D4"`, `stamp="S2"`, `left=1` 或只设队4 单队便于观察；本项主测单队4 + 另一未改派队2 到点组合）。在 `due` 到达前，玩家在游戏里手动收掉队4 并改派去 **C1**（或仍去 B1 但时间变为 `S3`），使 `expeditions.json` 中队4 变为 `map_code="C1"` 或 `dispatched_at != "S1"`。补充子场景 C：改派后本地 `expeditions.json` 里队4 记录缺失（`record is None`）但游戏内队4 实际在外远征。
- **操作**：①只改派队4，队2 不到 `due`（在 `later`）；等到队4 原 `wake_at` 触发续跑。②队4 被改派、队2 同时到点且未改派，触发续跑。③子场景 C 到点触发（观察用，若出异常如实记录）。
- **预期画面**：日志输出 `[小判远征] 部队4已另行派遣，尊重新安排`，队4 从 `pending` 剔除。场景①若没有其他 `ready` 队：`ready` 为空直接重新 `wait`（`later` 非空时继续等队2，不建 agent、不截图、不收菜；`later` 为空则直接输出 `[小判远征] 本次收派结束`）。场景②队2 照常收取并按 `recheck` 续派原图 D4（或按缺口减派），队4 不碰。**允许派几次**：被改派的队4 本次脚本重派 **0 次**（玩家改派那一趟算玩家的，不计入脚本 `left`、不扣除也不补回 B1）；未改派且到点的队2 最多按原 `left` 派 1 次。**哪些队不能动**：队4 不能动——不重派、不换回 B1、不套用预设、不因「帮玩家收 C1」而改写它的地图；`later` 里未到点的队不派；`owned`（独立排班/远征等待占用）队不动。
- **预期消耗**：脚本对被改派队零新增远征消耗；玩家自己改派那趟的消耗归玩家操作；队2 按实际重派计 1 次消耗。脚本不对队4 重复收取已领奖励、不重复记收入。
- **如何确认**：拿什么证明——①改派后至触发后 `expeditions.json` 队4 的 `dispatched_at` 与 `map_code` 两次快照完全一致（仍是玩家的 C1 / 新时间）；②游戏内远征列表截图证明队4 一直挂在玩家派的地图与倒计时上；③日志有「部队4已另行派遣，尊重新安排」，无 `按小判委托派部队4`；④子场景 C 记录实际行为（静态代码上 `if record and ...` 在 `record=None` 时不进「另行派遣」分支，会落入 `ready`，依赖 `_daily_expedition_step` 的 `reconcile_records_with_game` 和 `remain > 0` 跳过兜底——若实机出现对在外队伍尝试重派或误操作，记下完整复现交主线，不边测边改）。
- **实际结果**：

**对照与缺口**：`test_workflow_waits.py:418 test_koban_manual_replacement_cancel_and_expiry` 前半段已覆盖 `dispatched_at` 变为 `"manual"` 时输出「另行派遣」且 `factory.assert_not_called()`（不建 agent、不截图、不收取）。**缺口**：①未测 `dispatched_at` 相同而 `map_code` 不同（`or` 右支）；②未测「部分队改派剔除 + 另一队同轮正常收派」混合场景（现有只测全部被剔除后 `factory` 不调用）；③未测 `record is None`（记录缺失）时的兜底分支与 `reconcile_records_with_game` 交互；④未断言剔除后剩余 `later` 为空时的最终 `status` / 日志收尾。

### K12-05 玩家接手与交还（「我要玩」期间不抢，交还后看现状再动）

- [ ] **前置状态**：小判等待记录为 `waiting`，队4 `due` 已到或即将到点。玩家点击面板右上「我要玩」接管（`player_control.held()` 为 True）。准备三种子情形：A. 玩家在接管期间不动远征，跨过 `due` 后交还；B. 玩家在接管期间自己手动收了队4 奖励**但没有再派**；C. 玩家在接管期间手动收了队4 并派去别的图（接 K12-04），或自己一直玩过了 `wake_at` 很久才交还。另设交叉子情形 D：接管期间跨过了活动结束时间 `goal.end`（与 K12-08 交叉）。
- **操作**：①`due` 到达时保持接管，观察 1~2 个巡检周期（大总管 `tick` 每 5 秒一次）及手动触发 `resume_due`；②观察「今日时间表」卡片文案；③点击「交还麻麻露」（`held()` 变 False），不重新点委托，观察下一次 `tick` 自动唤醒与执行。
- **预期画面**：接管期间时间表卡片文案变为「**你在操作，交还后再继续**」（`public_records` 在 `held()` 时覆盖 `reason`），卡片仍在（`status="waiting"`）。**接管期间脚本不启动 worker、不收菜、不派遣**。交还后无需玩家重新开工：因为原 `wake_at <= now`，下一次 `resume_due`（5 秒内，且 `runner` 空闲、无临近独立派遣）立即自动启动「秘宝小判远征」段；日志出现 `[小判远征] 预计 …` 或直接开始本丸收取核对。交还后处理：A 按原断点正常收派（仍受 `recheck` 与 `_daily_expedition_step` 的 `reconcile_records_with_game` 对账约束）；B 玩家只收了菜时，对账若发现本地旧记录与游戏不符，日志出现 `部队…的记录与游戏现状不符（你已手动收菜？），以游戏为准继续安排`，随后按缺口对 `ready` 队补派；C 玩家已改派的队按 K12-04 输出「尊重新安排」不碰。子情形 D：接管期间即使已过 `goal.end` 也不收派，但记录保持 `waiting` 直到交还；交还后下一轮 `resume_due` 才把它标为 `completed`（`reason="秘宝已结束，不再自动收派"`），日志/界面不再自动收派。**允许派几次**：接管期间所有队脚本派出 **0 次**；交还后每队仍不超过断点 `left` 且只派 1 次当轮重派（累计不超 `1+N`），玩家手动派的那次不由脚本重派。**哪些队不能动**：接管期间**所有队伍**都不能动（含收取也不动）；交还后玩家已改派的队、独立排班/`managed_teams`/`waiting_teams` 队、在途未归队不动。
- **预期消耗**：接管期间脚本远征消耗为 0、脚本收取入账为 0（玩家手动收的菜归玩家，账房只记一次实际奖励）；交还后不重复收玩家已领的奖励，只对脚本负责的缺口补派出差；无刷花消耗。
- **如何确认**：拿什么证明——①接管期间 worker/run 列表无新「秘宝小判远征」子进程启动（离线看 `runner.start` 调用次数为 0），无 `[远征] 按小判委托派部队` 日志；②接管中卡片 `reason` 精确等于「你在操作，交还后再继续」的截图/接口快照；③交还时刻与下一次启动时刻的时间差（正常约一个 tick 内，若 runner 忙或 `has_pending_dispatch` 为真则记录顺延说明）；④交还后日志（「以游戏为准继续安排」或「已另行派遣，尊重新安排」）与 `expeditions.json` 最终状态一致，无重复派遣；⑤若验证 worker 运行中途接管（`held()` 在 worker 启动后变 True），还需确认 `koban_returns.resume` 第 64/70 行或 `recheck` 第 251 行拦截生效、重新 `wait` 挂起而不是继续派。
- **实际结果**：

**对照与缺口**：`test_delegation.py:366 test_koban_returns_end_to_end` 在每一轮唤醒前都设 `held[0]=True` 调 `resume_due` 并断言 `not launched`，再放行后启动成功（覆盖「到期时正接管不启动、交还后启动」），且每轮之间调了 `waits.recover()`。**缺口**：①未测接管期间卡片 `reason` 为「你在操作，交还后再继续」（`public_records` 的 `manual` 分支无小判断言）；②未测 worker 已启动后玩家中途接管（`resume` 第 64 行 / 截图后第 70 行 `held()` 复查 → 重新 `wait` 不派，`recheck` 内 `held()` → 只收不派）——注意「`recheck` 内 `held()` 返回空」走的是 `_daily_expedition_step` 的「本次只收取归来奖励」分支，收菜发生在 `held()` 复查之前还是之后要实机留意（`resume` 第 69~70 行在收菜前有复查，但 `dispatch_stream` 进 `_daily_expedition_step` 后先收菜再 `recheck`，若恰在收菜途中接管，收菜是否已执行需实测确认并回报）；③未测子情形 B（玩家只手动收菜未再派，交还后补派且对账翻篇）和子情形 D（接管跨过活动结束时间的挂起与交还后关闭）。

### K12-06 取消后重启（取消不复活；重启不误跑已取消项、不盲目重跑执行中段）

- [ ] **前置状态**：秘宝小判远征正在等待（根 `root`，`status="waiting"`，卡片显示「部队4 … 归来，最多再派 …」）。另备一条无关等待记录（避免误伤核对）。分三组操作：A. **取消后重启面板**；B. **取消后 worker 迟到发来暂停消息**（取消与重启/停止竞争窗口）；C. **未取消直接重启面板**的两种重启时点（C1 重启时处于 `waiting`；C2 重启时正处于续派执行中 `launching`/`running`）。
- **操作**：A：在「今日时间表」点击该卡片的「取消后续步骤」按钮（调 `POST /api/workflows/waits/{root}/cancel`），随后关闭并重开面板（触发大总管启动 `start_conductor` → `workflow_waits.recover()`），等时钟走过原 `wake_at` 至少 2 个巡检周期。B：取消后手动调用 `park` 同 root（模拟旧子进程迟到的 `@@MAAMARU_WORKFLOW_WAIT@@`）。C1/C2：直接重启面板，观察恢复状态与后续是否自动开工。注意区分按钮：这里只点单张卡片的「取消后续步骤」（`cancel(root)`），不要点全局停止（`runner.stop()` 会取消所有等待）。
- **预期画面**：A：取消后提示「已取消这份任务流的后续步骤。」，该「秘宝小判远征」卡片立即从今日时间表消失；面板重启后**不会重新出现**，跨过 `wake_at` 也不会自动收派，日志无小判续派动作。B：`park` 返回 `False`，存储里该 root 状态仍为 `cancelled`（日志/行为上不允许取消状态被迟到暂停复活）；若迟到暂停来自正在收尾的子进程，`script_runner` 按手动停止口径收尾。C1（重启时 `waiting`）：重启后仍是 `waiting`，卡片仍在，到点正常续跑一次（安全等待可跨重启恢复）。C2（重启时 `launching`/`running`）：`recover()` 把它标为 `interrupted`，`reason` 为「面板重启时正在执行，请核对后重新安排」，**不会自动重跑**（防止重复收派/重复出发）；卡片仍显示在时间表（`status="interrupted"`）且带「取消后续步骤」按钮，等玩家核对游戏现场后手动处理（取消或重新委托）。**允许派几次**：A/B 取消后由该等待发起的续派 **0 次**；重启本身新增派出 **0 次**；取消/重启前已经确认派出的远征保持在外正常跑完（不撤回、不重复派）。**哪些队不能动**：被取消 root 名下的所有队在取消后不再被该 root 触碰（玩家在取消后自己手动收派的不受干扰）；`interrupted` 未核对的队不自动派；无关等待记录对应队不受误伤。
- **预期消耗**：取消后该 root 脚本远征消耗为 0、收取入账为 0；重启前后无重复收菜入账、无重复派遣出发；已在外队伍的远征奖励留在游戏内等玩家自行处理（脚本不再替它收）。
- **如何确认**：拿什么证明——①取消按钮返回值 `{ok: true}` 与提示文案截图，取消后和面板重启后两次 `/api/day-timeline`（或 `workflow_waits.json`）中该 root 均为 `status="cancelled"`（或重启后仍不在 `public_records()` 里）；②跨过原 `wake_at` 后 `runner.start` 未被该 root 调用（实机看运行历史无新的「秘宝小判远征」run），`expeditions.json` 无任何新 `dispatched_at`；③子场景 B 的 `park` 返回 `False` 且磁盘状态未变 `cancelled`；④C2 的 `recover()` 后 `status="interrupted"` 且 `resume_due` 后 `runner.start` 调用为 0；⑤无关对照等待记录状态未被改动。
- **实际结果**：

**对照与缺口**：通用层在 `test_workflow_waits.py` 已有覆盖：`169 test_wait_survives_restart_backs_up_and_resumes_once`（C1：`waiting` 经 `recover()` 不变、只恢复一次、`.bak` 备份）、`198 test_restart_does_not_replay_in_progress_steps`（C2：`launching` → `interrupted` 不启动）、`210 test_cancel_cannot_be_revived_by_late_pause_message`（B：取消后迟到 `park` 不复活）、`219 test_second_wait_keeps_same_logical_flow`（同 root 滚动一条记录）。小判专属 `418 test_koban_manual_replacement_cancel_and_expiry` 也断言了 `waits.cancel(root)` 后 `park` 同 root 返回 `False`。**缺口**：①小判链路没把「`cancel` → `recover()`（模拟面板重启）→ 跨过 `wake_at` 的 `resume_due`」串起来跑一遍并断言 `koban_returns.resume` 从未进入（通用层覆盖了零件，组合链路未直接断言）；②C2 的 `running` 状态（现有只测 `launching`）与小判参数组合未测；③从 `DayTimeline.vue`「取消后续步骤」按钮 → `api_cancel_workflow_wait` → 面板重启的完整 UI/实机链路未测（小判卡片取消后 `plan_control` 的 `remember=True` 场景与普通取消的差异——API 单条取消走 `cancel(root)` 不带 `remember`，若 root 已不在文件里返回 `False` 且 `ok=False`，实测留意卡片存在时 `cancel` 返回 True）。

### K12-07 领任务奖励失败但远征已出发（保留计时、报部分完成）

- [ ] **前置状态**：小判首趟（`kobanRepeats >= 1`）已**实际派出成功**并写好 `pending`（`agent._koban_watch` 已生成），随后委托流程走到「领任务奖励」（`task_rewards`）积木且领取未确认（返回 `Verdict(False, "✗ 未确认领取结果：日常")`）。前置条件按 `run_workflow` 逻辑需满足：任务奖励失败后能安全回本丸（`recoverable=True` 且导航后 `current_location == "本丸"`），使工作流循环 `completed` 仍为 True；并且首趟各队 `due < goal.end`、`pending` 非空。运行环境为正式 worker 子进程（`MAAMARU_WORKER=1` 使 `defer_wait=True`，`delegation_limits` 非 None，`report_partial=True`）。记录路线图 2026-12-22 实机背景：旧版首趟曾因领奖未确认丢失小判计时，后修复并在隔离测试通过，**尚未从首趟重新实跑**，本项是补该实机证据的核心条目。
- **操作**：首趟连跑委托（远征 + 日课/其他目标 + 末尾领任务奖励），人为或自然造成任务奖励未确认；观察首段 worker 退出码、面板运行结果、成绩单和 `workflow_waits.json`；随后到第一个 `due` 观察小判续派段是否正常接管收派；另对照一个「任务奖励失败后没能回本丸（`recoverable=False`）」场景，确认其走失败断点而非小判等待。
- **预期画面**：①首段不因任务奖励翻车丢弃远征计时：worker 打印 `[委托] 部分完成，未完成项目：<任务奖励积木 label>` 并发出 `@@MAAMARU_WORKFLOW_WAIT@@`（含 `resume.reason="koban"`、`resume.partial=[任务奖励 label]`、`pending` 保留首趟各队与 `left`），以退出码 **46（`EXIT_PARTIAL`）** 退出（不是 44 普通等待、也不是 45 失败断点/1 失败）。②`script_runner` 先保存等待（`pause_saved=True`），输出汇总日志 `[脚本] 部分完成，小判远征已保留归来安排，请查看成绩单 — run …`；运行结果 `runner.last_run_result` 为 `(run_id, "partial")`。③`workflow_waits.json` 中根记录保持 `status="waiting"`（不被 `finish` 覆盖掉，`park` 写入的是 `"waiting"` 而 `finish` 只改 `"running"`），名称「秘宝小判远征」，参数只剩 `workflow_id="builtin-koban-return"` 等（原 `choices`/剩余积木不保留），`workflow_resume.partial` 记录失败项。④成绩单 `latest_report.json` 为 `finished=True`、**`all_green=False`**，`steps` 中保留「未确认领取结果」等失败描述——**绝不因小判计时保留而把成绩单报绿**。⑤到 `due` 后小判计时照常唤醒收派（按 `left` 与缺口减派规则）。⑥后续计时续跑**只收派远征、不会自动重跑失败的任务奖励积木**（玩家需自行在游戏里领或之后另跑日课/委托）。对照场景（未能回本丸、`completed=False`）：不进入小判 `wait`，走 `WorkflowFailed` 断点或失败收尾，不报「已保留归来安排」。**允许派几次**：首趟已派 1 次（已发生）；归来段每队仍最多按 `left` 续派（累计不超 `1+N`），不因首段是「部分完成」而额外加派或重置 `left`。**哪些队不能动**：与通用规则一致——独立排班/`waiting_teams`/`managed_teams`、玩家改派、未到期与 `left=0` 队不动；部分失败不授权脚本去动其他队补日常任务。
- **预期消耗**：首趟远征消耗已发生且只计一次；失败的任务奖励对应奖励**未入账**（如实记 0，不在账房虚记一笔奖励，也不重复扣任务成本）；后续小判续派按实际收派计远征消耗与远征奖励入账；因任务奖励里若含小判未到账，`recheck` 重算时账面 `stock` 不含该笔，缺口不会被虚增（即不会误以为钱已够而少派）。
- **如何确认**：拿什么证明——①首段 worker 退出码 46、stdout 中 `[委托] 部分完成，未完成项目：` 与 `[脚本] 部分完成，小判远征已保留归来安排` 两行同时存在；②`latest_report.json` 的 `finished`/`all_green`/`steps` 原文（证明成绩单红绿如实）；③`workflow_waits.json` 中 `status == "waiting"`、`workflow_resume.partial` 非空、`pending` 与首趟实际派出记录（`stamp`/`code`/`left`）一致；④到 `due` 后新一轮的 worker run 能正常跑 `koban_returns.resume` 并推进 `pending`（或按缺口只收不派）；⑤任务奖励页游戏内截图（证明哪些奖励确实没领到、脚本没有谎报已领）；⑥玩家手动补领任务奖励后再观察后续小判计时不受影响。离线核对依据：`workflow.py:936-961`（回本丸成功则 `continue`，`completed` 保持 True）与 `:1040-1048`、`worker.py:85-91`、`script_runner.py:345-378`。
- **实际结果**：

**对照与缺口**：`test_workflow_waits.py:451 test_partial_rewards_preserve_koban_wait_and_report` 已覆盖模拟 `expedition` 成功写 `_koban_watch` + `task_rewards` 失败返回 `Verdict(False)` 后：`WorkflowPaused` 的 `resume["partial"]` 正确、`waits.park` 后 `waits.finish("partial","partial")` 状态仍为 `"waiting"`、`latest_report.json` 为 `finished=True, all_green=False` 且含失败原因。`test_koban_worker_reports_partial_separately_from_timer`（`:483`）已覆盖 worker 退出码 `EXIT_PARTIAL`、输出「未完成项目：领任务奖励」、`runner._pump` 后 `last_run_result` 为 partial、等待仍为 `waiting` 且打印「小判远征已保留归来安排」。`test_delegation.py:349` 覆盖了带 `workflow_resume` 时 `delegation.verified` 跳过对 `choices` 变化的部分限制（`next_index=3` 已完成远征步骤）。**缺口**：①两个 partial 测试的首段都是**直接替换 `NODE_REGISTRY` 的桩函数**且 `task_rewards` 桩返回 `Verdict` 的路径，未覆盖「真实 `task_rewards` 流程未确认 → 触发 `recoverable` 导航回本丸 → 继续后续积木/收尾扫地 → 才挂起小判」的完整真实节点序列，尤其要核对**收尾扫地 `_popup_sweep` 和 `quick_peek` 会不会把任务奖励页顺带处理掉或改变现场**；②现有测试里 `pending` 的 `stamp` 是 `"sample"`、`due` 是手填值，首段未验证 `pending` 来自真实 `expedition` 派出记录（`test_delegation.py` 端到端里任务奖励全部成功）；③`partial` 非空后的**下一段定时唤醒**（读回 `workflow_waits.json` 后跑 `_build_workflow` → `koban_returns.resume`）未与 partial 场景串起来测；④「任务奖励失败且回本丸失败 → 不挂小判计时而报断点」未测；⑤2026-12-22 真实 B1 首趟场景尚未实机重跑。

### K12-08 活动到期（结束后不再自动收派；含换期与接管跨过结束点）

- [ ] **前置状态**：秘宝之里小判等待中，`goal.end` 为秘宝结束时间戳，`pending` 里有队（`left` 有 >0 也有 =0 更好）。准备四个子场景：A. **到点前最后一次续派跨越结束边界**——首趟/续派出发后预计归来 `due` 恰好等于或晚于 `goal.end`（以及 `due = end - 1` 的贴边对照）；B. **到期时无人接管**——`now` 到达 `goal.end`，记录仍是 `waiting`，`due` 早于或晚于 `now` 的队都有；C. **worker 已启动或收菜途中跨过期**——进入 `resume` 时 `now < end`，收菜过程中时间走过 `end`；D. **换期/卡片时间变化**——`advisor.load_event_cards` 里秘宝卡还在但 `hanafuda_goal.window(card)[1].timestamp() != goal["end"]`；另加 E. **接管跨过 `goal.end`**（接 K12-05 子情形 D）。
- **操作**：A 在首趟 `dispatch_stream` 派出时即观察 `pending` 是否收录该队；B 直接调 `resume_due(now >= end, runner)` 观察调度层；C 在 `dispatch_stream.recheck` 前把时钟拨到 `end` 之后；D 调 `dispatch_stream` 触发 `recheck`；E 先设 `held()=True` 调 `resume_due(now >= end)` 再交还（`held()=False`）再调一次 `resume_due`。
- **预期画面**：A：`departures` 只收 `due < goal.end` 的项（严格小于，且 `due` 已含 5 秒余量），`due >= end` 的队**从一开始就不进 `pending`**；若所有队都因此不进 `pending`，则不生成 `_koban_watch`、不挂小判计时（意味着这趟跨结束线的远征回来后脚本也不自动收）。B：`resume_due` 不调 `runner.start`，直接把记录更新为 `status="completed"`、`reason="秘宝已结束，不再自动收派"` 落盘，卡片从时间表消失；若有人绕过调度直接跑 `koban_returns.resume` 且 `now >= goal["end"]`，第一行就输出 `[小判远征] 秘宝已结束，不再自动收派` 并返回，不截图、不收菜、不派遣。C：收菜途中跨过 `end` 时，`recheck` 返回空 → 本轮只把已经归来的奖励收掉、**不加派**（输出「本次只收取归来奖励」），随后 `departures` 因 `due < end` 无新增、`wait` 因 `time.time() >= goal["end"]` 直接返回，不再挂下一段等待。D（换期/卡片结束时间不符）：`recheck` 直接返回 `[]` → 只收不派。E：因 `resume_due` 的 `held()` 检查在到期检查之前，接管期间记录维持 `waiting` 且卡片显示「你在操作，交还后再继续」，但绝不启动收派；交还后下一轮 `resume_due` 立刻标为 `completed`（`秘宝已结束，不再自动收派`）关闭。**允许派几次**：`now >= goal.end` 之后自动派出 **0 次**；除 C 在到期前已进入收菜流程外，到期后自动收取也是 **0 次**。**哪些队不能动**：到期后**所有队伍（2~5）**都不再被小判任务触碰——既不召回在外远征队、不改派，也不替玩家收已经归来但未收的队；换期场景同样不换图、不加派新队。
- **预期消耗**：到期后脚本远征消耗与收取操作均为 0；已在到期前派出的远征若在外跑到活动结束后才归，奖励留在游戏内由玩家自行收取（游戏是否照常发跨期远征奖励属游戏机制观察项，可截图记录，但不强写成脚本断言）；不误扣下一期活动资源（本脚本只读小判预算，无开箱动作）。
- **如何确认**：拿什么证明——①B/E 后 `workflow_waits.json` 原文：`status == "completed"`、`reason == "秘宝已结束，不再自动收派"`，且 `public_records()` 不含该 id，`runner.start` 未被调用；②A 中构造两组 `duration_min` 或出发时刻使 `due` 分别为 `end - 1`（或 `end - 6` 保证秒级整除）与 `end`，断言前者进 `pending`、后者不进；③C/D 日志含 `[远征] 重新核对预算和队伍后无需或无法加派，本次只收取归来奖励`（C 过点场景若 `later` 已空会直接收尾，无下一次 `WorkflowPaused`），`expeditions.json` 无任何新 `dispatched_at`；④B/C/D 直接调用 `koban_returns.resume` 时 `make_agent` 是否被调用（B 到期早退分支应完全不调用 `make_agent`）。
- **实际结果**：

**对照与缺口**：`test_workflow_waits.py:418 test_koban_manual_replacement_cancel_and_expiry` 已覆盖 `resume_due(now+3600, runner)`（等于 `goal.end`）时 `runner.start.assert_not_called()` 且 `not waits.public_records()`。`test_delegation.py:299 test_koban_dispatch_rechecks_after_collection` 的 `expired` 参数（`load_event_cards` 返回 `{}`）覆盖了首趟 `recheck` 不加派。**缺口**：①B 未断言落盘的 `status == "completed"` 与 `reason == "秘宝已结束，不再自动收派"` 文案；②未直接测 `koban_returns.resume` 第 53~55 行 `now >= goal["end"]` 早退（不调用 `make_agent`）分支；③A 的 `due < end` 贴边（`due == end` 不收录）与「`pending` 为空时不写 `_koban_watch`」未测；④C（收菜途中过 `end`）与 D（卡片存在但 `window(card)[1] != goal["end"]` 的换期，而非返回 `{}`）在续派段未测；⑤E（`held()` 拦截早于到期检查导致 `waiting` 延后到交还才关闭）未测，需确认产品是否接受卡片在接管跨过结束后继续挂着。

### K12-09 末趟只收（`left=0` 的那趟回来只收不派，收完彻底结束）

- [ ] **前置状态**：`kobanRepeats=N`（建议分别验 `N=1` 和 `N=2`）。首趟派出队2、队4；经过 `N` 次续派后（或直接在隔离断点构造），两队都已完成了「首趟 + N 次续派」共 `N+1` 趟出发，当前等待 `pending` 中对应项为 **`left=0`**（这是最后一次派出的归来计时）。另准备混合子场景 M：同一 `wake_at` 到点的两队里，队4 `left=0`、队2 `left=1`（同轮 `ready` 中两队额度不同）；以及部分减派子场景 P：队4 `left=1` 到点但 `recheck` 算出无需加派（本轮只收不派后，队伍未再派出，`later` 也不含队4）。
- **操作**：①到最后一趟 `due`（卡片此时应显示该队「只收取」）触发自动收派，观察收菜、重派、`pending` 变化、返回本丸与根记录收尾。②跑子场景 M（同轮一收一派）与 P（有 `left` 但本轮被减派成只收）及 `N=2` 的完整末趟。
- **预期画面**：末趟唤醒时仍走 `_daily_expedition_step` 正常收取已归来奖励（输出收取相关日志），**绝不出现该队的 `[远征] 按小判委托派部队X去 …`**，也不调用 `expedition_stream` 派该队；`left=0` 的队不进 `routes`（`resume` 只对 `item["left"] > 0` 设 `enabled_{team}`），因此即使 `recheck` 里预算还想加派，也没有这队的 route 可派。末趟收完后若 `agent.current_location != "本丸"` 会导航回本丸（`dispatch_stream` 后 `resume` 第 90~91 行），随后日志输出 `[小判远征] 本次收派结束`；worker 正常退出码 **0**（不是 44 或 46），根等待记录 `status="completed"`，时间表「秘宝小判远征」卡片消失（`public_records()` 为空），此后经过多少巡检周期都不再自动收派。子场景 M：队4 只收不派、队2 正常收并最多派 1 次（若 `recheck` 放行），随后只为队2 新生成的 `left=0` 记录挂最后一次「只收取」计时（时间表队4 条目从 `pending` 消失）。子场景 P：队4 本轮只收不派后，因其旧记录 `dispatched_at` 未变（`row == before`），`departures` 不会把它再加回 `pending`——即「本轮被减派不派」与「末趟只收」一样会让这队的计时到此为止（这是当前代码语义，见下方主线确认 Q4）。**允许派几次**：`left=0` 队本轮派出 **0 次**、历史总出发恰好 `N+1` 次（若中途曾被减派，则总出发少于 `N+1` 且不事后补齐）；全任务结束后追加派出永远为 0。**哪些队不能动**：末趟队本身不再派（但共享收菜流程会收取本丸已归来奖励，属正常收取）；不在本轮 `ready`/`routes` 里的队不因末趟收尾被顺带重派；独立排班/`managed_teams`/`waiting_teams` 队与玩家改派队不动。
- **预期消耗**：最后一次远征的归来奖励正常收进账（小判增加一次，无遗漏）；不产生第 `N+2` 趟远征的任何消耗；不刷花；无重复收取记账。
- **如何确认**：拿什么证明——①末趟前后 `expeditions.json`：末趟队 `dispatched_at` 与上一趟（最后一次派出）完全相同，未生成新记录；②本段日志只有收取与收尾（`[小判远征] 本次收派结束`），无 `按小判委托派部队` 指向该队；③时间表卡片在末趟前显示该队 `只收取` 字样（截图/`public_records()[i]["reason"]`），末趟后卡片消失且 `workflow_waits.json` 根记录 `status="completed"`；④再手动触发一次 `resume_due(now+3600, runner)` 无反应（记录已非 `waiting`），证明不会阴魂不散；⑤小判余额增量与最后一次远征结算实收（大成功/普通成功差异不影响「只收不派」判断——2026-12-22 实机记录里大成功 200 小判、普通成功无小判都只是单次结算样本）一致；⑥子场景 M 的日志同时证明「队4 没派、队2 派了且只派 1 次」，随后下一轮队2 也只收不派。
- **实际结果**：

**对照与缺口**：`test_delegation.py:366 test_koban_returns_end_to_end` 已覆盖 `N=1` 下两队各自的末趟只收（四轮期望 `([4], [], [2], [])` 中第 2、4 轮的 `[]` 即末趟只收）以及最终 `status == "completed"`、`not waits.public_records()`（这是覆盖最足的一项离线链路）。**缺口**：①未直接断言 `public_records()` 在 `left=0` 时 `reason` 含「只收取」文案；②未测 `N=2`/`N=3` 完整多轮递减到末趟（`left` 从 2→1→0 过程中每一轮的 `pending` 值）；③未测子场景 M（同一轮 `ready` 里 `left=0` 与 `left=1` 混合：只给后者设 `enabled`、前者只被收菜不派，且收尾只为后者挂下一轮）——这是现有 `test_koban_returns_end_to_end` 因为两队错开唤醒而漏掉的分支；④未测子场景 P（`left>0` 但被 `recheck` 减派后该队计时直接终止、不再补派）；⑤worker 正常退出码 0 与 `script_runner._pump` 把 `child` 段 `finish` 成 `completed` 的进程级收尾组合（现有测试直接调 `_build_workflow` 并手动 `waits.finish`）。

## 两份指定测试的覆盖对照汇总

基线复跑（仅跑测试，非本单九情形实机结果）：

```powershell
.venv\Scripts\python.exe -X utf8 -m pytest -q tests/test_workflow_waits.py tests/test_delegation.py
# 2026-12-23 本机离线结果：78 passed（提交 eb8a025，MAAMARU_DATA_DIR 由 conftest 指向临时隔离目录）
```

| 情形 | `tests/test_workflow_waits.py` 已有覆盖 | `tests/test_delegation.py` 已有覆盖 | 主要缺口（离线可补 / 必须实机） |
| --- | --- | --- | --- |
| 01 默认不续 | 无直接针对 | `test_koban_dispatch_is_opt_in_and_only_uses_spare_teams`（选队/不派/无预设/无刷花/不改排班） | 离线可补：默认不传 `kobanDispatch` 无 `koban_goal`；`repeats=0` 跑完不写 `_koban_watch`、不 `park`。实机：首趟归后确实不自动收派。 |
| 02 两队错峰 | 无（通用 `park` 有测） | `test_koban_returns_end_to_end`（N=1 四轮 `([4],[],[2],[])`、同 root 滚动、最终 completed） | 离线可补：N=2/3 递减；同轮混合 `left`；`runner.is_running` 顺延。实机：收菜不碰在途队、跨轮奖励只入一次账。 |
| 03 收完够钱 | 无 | `test_koban_dispatch_rechecks_after_collection`（仅首趟 `returning=False` 的 31000/30900/owned/failed/expired） | 离线可补：`returning=True` 且 `left>0` 时够钱减派、`pending` 剔除、无 later 直接结束；部分队够钱混合。实机：真实余额事件刷新时延下 `recheck` 读到新钱。 |
| 04 手动改派 | `test_koban_manual_replacement_cancel_and_expiry`（`dispatched_at` 不同 → 跳过且不建 agent） | 无 | 离线可补：`map_code` 变化分支；部分改派+部分正常；`record=None` 兜底。实机：玩家改 C1 后游戏画面不被改回 B1。 |
| 05 玩家接手与交还 | 无（其他 takeover 测试针对远征接班/联队战，非小判） | `test_koban_returns_end_to_end`（每轮 `held=True` 时 `resume_due` 不启动，交还后启动） | 离线可补：`public_records`「你在操作，交还后再继续」；worker 启动后 `held` 复查；玩家只手动收未派的对账补派。实机：交还后自动唤醒时延、收菜途中接管的拦截边界。 |
| 06 取消后重启 | 通用层：`test_wait_survives_restart_backs_up_and_resumes_once`、`test_restart_does_not_replay_in_progress_steps`、`test_cancel_cannot_be_revived_by_late_pause_message`；小判专属：cancel 后同 root `park` 为 False | `test_koban_returns_end_to_end` 循环里调了 `waits.recover()`（但都在 `waiting` 态） | 离线可补：`cancel → recover → resume_due` 组合下 koban 不启动；`running` 态重启转 `interrupted` 不重跑。实机/界面：时间表「取消后续步骤」→ 关开面板 → 过 `wake_at` 不复活。 |
| 07 领奖失败但已出发 | `test_partial_rewards_preserve_koban_wait_and_report`、`test_koban_worker_reports_partial_separately_from_timer` | `test_koban_wait_resume_keeps_completed_dispatch`（verified 签名与 repeats 校验） | 离线可补：真实节点序列（含失败回本丸 recoverable 分支与收尾 `_popup_sweep`）；partial 记录跨到下一段定时唤醒；回本丸失败不挂小判计时。实机：**2026-12-22 遗留项——B1 首趟重跑验证领奖失败仍保计时，且成绩单不全绿**。 |
| 08 活动到期 | `test_koban_manual_replacement_cancel_and_expiry`（`resume_due` 到 `end` 不启动、不展示） | `test_koban_dispatch_rechecks_after_collection` 的 `expired`（卡消失首趟不加派） | 离线可补：`status=completed` + reason 断言；`resume` 早退不建 agent；`due < end` 贴边；换期时间戳不等分支；收菜途中过期；`held` 跨期延后关闭。实机：活动临结束时段不自动收派。 |
| 09 末趟只收 | 无（由 delegation 端到端覆盖） | `test_koban_returns_end_to_end`（N=1 两队末趟只收 + completed） | 离线可补：「只收取」reason 文案；N=2/3；同轮混合 `left`（M）；`left>0` 被减派后计时终止（P）；退出码 0 链路。实机：末趟归来奖励实收与卡片消失。 |

## 需要主线定夺的问题（只提问与摆依据，本单不改代码）

1. **「最多再派 N 趟，含末趟收取」的次数表述**：代码语义是首趟之外再派 N 趟（每队最多出发 `N+1` 次），末趟「只收」靠 `left=0` 再挂一次计时完成。核对单文案 `delegation.py:336`「每队原图最多再派 N 趟，含末趟收取」是否会让玩家误读成「包括末趟在内一共 N 趟」？建议主线确认口径，必要时只调文案。
2. **跨结束线（`due >= goal.end`）的末趟不自动收**：`departures` 只收 `due < end`（`koban_returns.py:29`）。若第 N 趟出发偏晚导致预计归来晚于活动结束（甚至只差几分钟），这一趟直接不进 `pending`——不仅不续派，连「末趟只收」的自动收取也不会触发，要玩家自己记挂收菜。而 UI 小字写的是「末趟也收」。这是设计上有意「活动结束后完全不碰」，还是漏了「结束前最后一收」？验收 K12-08 前请先定预期。
3. **活动到期后连「已归来未收」也不收**：`koban_returns.resume:53` 与 `resume_due:181` 到期直接收尾，不执行收菜。若某趟在到期前已回村但玩家接管/调度繁忙拖到过期后，脚本交还后也不会帮忙收这笔归来奖励。是否符合「活动结束后不再自动收派」的原意（字面含「收」）？
4. **续派段两个现状保护的边界**（静态阅读发现，未实机复现）：
   - `koban_returns.resume:60` 的改派判断是 `if record and (...)`：本地记录缺失（`record is None`）时不算「另行派遣」而会进入 `ready`，依赖 `_daily_expedition_step` 里的 `reconcile_records_with_game` 和 `remain > 0` 兜底（若记录缺失且游戏对账未清干净，理论上有对非断点状态队伍尝试动作的风险，需 K12-04 子场景 C 实测确认）。
   - 玩家中途把某队 `left` 对应那一趟派得太晚导致 `due >= end` 未进 `pending` 后，该队后续计时终止；另外若某轮 `left > 0` 但被 `recheck` 减派（够钱/暂时算不出），该队也不会留在 `later` 里「等下次有钱再派」，而是本轮就收工。`dispatch_stream` 的 docstring 说「只能减项」，但减项同时丢掉了该队剩余 `left` 的后续追踪——请确认「本轮减派 = 该队永久退出本次续派」是否符合预期（K12-03、K12-09 已按此现状写预期，若主线定不同再改预期）。
5. **续派段候选队的占用口径**：`koban_returns.resume:83-84` 只用 `managed_teams() | waiting_teams()` 过滤 `owned`；`dispatch_stream.recheck` 的 `busy` 是 `set(range(2,6)) - {routes 里的队}`。也就是说首趟时避开的日课/演练 `reservations` 预留队，在续派段若被排进即将执行的日课计划但尚未进入 `waiting` 状态，过滤与 `recheck` 都不查这份 `reservations`（只有 `has_pending_dispatch` 在调度启动前看独立排班槽位）。是否接受「小判续派只看自动远征排班和已在等的任务，不避让其他委托预留队」？（首趟已避开，主要风险是等待数小时后续派撞上后来安排的日课。）
6. **部分完成后任务奖励不重试且卡片不再提示 partial**：K12-07 中小判等待段只跑 `koban_returns.resume`，不会重试失败的 `task_rewards`；且 `public_records`（`workflow_waits.py:268-272`）把卡片 `reason` 固定写成「部队…归来，最多再派…」，玩家看今日时间表看不到「首段还有任务奖励没领成」。是否需要在主线另行提示或补一次手动领取入口？（本单只记录现状，不建议小判 worker 私自重跑任务积木。）
7. **收菜途中玩家接管的窗口**：`koban_returns.resume` 在收菜前查了两次 `held()`（`:64`、`:70`），但 `dispatch_stream` → `_daily_expedition_step` 是先 `collect_expedition_stream` 再 `recheck`（`recheck` 才查 `held()`）。若玩家在 worker 通过第 70 行检查后、收菜执行途中点「我要玩」，当轮收菜可能已经执行，`recheck` 会挡住派遣。收菜本身算不算「接管期间脚本抢操作」需要主线定口径；K12-05 已把该交叉点列为实机观察项。
