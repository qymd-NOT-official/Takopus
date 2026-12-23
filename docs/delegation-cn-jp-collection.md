# K10 · 双服远征收取与任务奖励领取差异表

2026-12-23 · 纯静态代码核对 · 核对基准：工作区 HEAD `eb8a025`

本单只读仓库代码、测试、配置模板与 git 提交记录，未开游戏、未连真实本丸、未读 `%LOCALAPPDATA%\Maamaru*`、无外网请求。文中的「实机记录」只指仓库内明确写到「实机 / 实测 / 实跑 / 真实报文 / 同源运行帧」的代码注释或提交说明，或同源模板素材来源注释；**本次核对没有复跑实机**，也不把单元测试通过当成实机成功。

## 三档判定口径

每个维度对国服、日服分别标三档，互不替代：

- **有实现**：循环或本服务器适配层里存在对应代码逻辑。
- **入口已接**：面板脚本、一键日课、工作流、排班/定时或导航钩子等正式入口能走到这段逻辑（只存在于内部参数、但正式入口固定传别的值时单独写明）。
- **已有实机记录**：仓库里有明确的实测/实跑/真实报文记录，或对应识别素材注明来自日服/国服同源运行帧。只注「按比例迁移、待标定」的写「缺实机标定记录」。

数据链路措辞沿用仓库约定，统一称「数据同步记录 / 游戏结果 / 连接」。文中路径均相对仓库根目录，行号对应 `eb8a025`。

---

## 一、正式入口接线总表

### 远征收取

| 入口 | 国服 | 日服 |
| --- | --- | --- |
| 独立面板脚本 | `expedition`「远征」（`panel/server.py:1498` 注册 → `_build_expedition_manager` `panel/server.py:1065`）。只调 `agent.collect_expedition_stream(redispatch=None)`（`panel/server.py:1076`），随后 `recover_stream` 再按「常用安排」派遣；自动排班管理的队伍只收不在这里续派（`panel/server.py:1071-1074`）。智能助手工具 `run_collect_expedition` 也映射到 `expedition`（`panel/agent.py:91,230`）。 | `jp-expedition-collect`「日服收远征」（`panel/server.py:2133-2139` 注册，`hidden=True, server="jp"`；`panel/script_runner.py:71-76` 的 `list_scripts("jp")` 仍包含 JP 的 hidden 脚本）→ `_build_jp_expedition_collect` → `touken.flows.expedition_collect_jp.run_script`（`touken/flows/expedition_collect_jp.py:297-318`）。面板参数 `redispatch` 是布尔开关，默认 `False`。 |
| 一键日课 | `daily`「一键日课」（`panel/server.py:1142`）→ `DailyMixin` 第⑤步「远征」`_daily_expedition_step`（`touken/flows/daily.py:147-149,395-499`）。面板路径固定先 `collect_expedition_stream(redispatch=None)`（`daily.py:425`），再做 `recover_stream`、按常用安排 `routes` 派遣。仅非面板兼容分支（`routes is None`）把 `fallback_redispatch`（默认 `"same"`）直接传给 `collect_expedition_stream`（`daily.py:149,399-400`）。 | `jp-daily`「日服一键日课」（`panel/server.py:2059` → `touken/jp_daily.py:run`）。`STEPS` 含 `('收远征', 'jp-expedition-collect')` 且在默认勾选内（`touken/jp_daily.py:13,27`）。`jp_daily.run` 把 `expedition_redispatch` 布尔值映射成 `redispatch`（`jp_daily.py:115-118`），经 `_build_jp_daily` 的 `dispatch` 调 `_SCRIPTS[script]["fn"]`（`panel/server.py:2048-2054`）。 |
| 自定义工作流 | `expedition` 积木（`panel/server.py:2226-2236` `_build_workflow_expedition`）：无 `koban_goal` 时走 `_build_expedition_manager`（即先只收再按常用安排派）；有 `koban_goal` 时走 `panel.koban_outlook.dispatch_stream` → `agent._daily_expedition_step`（`panel/koban_outlook.py:233-258`）。 | `jp-workflow`（`panel/server.py:2147-2152` → `panel/jp_workflow.py`）。`panel/jp_workflow.py:22-24` 的 `available` 只排除 `jp-workflow`、`jp-daily`，因此 `jp-expedition-collect` 与 `jp-task-rewards` 都是可选积木；积木前后用 `jp_daily._home(..., collecting=...)` 处理归来画面（`jp_workflow.py:117,124-125`）。 |
| 排班 / 定时 | 远征排班 `scheduler` 到点 `runner.start("dispatch", ...)`（`panel/scheduler.py:870`）→ `_build_dispatch`（`panel/server.py:964`）先调 `agent.collect_expedition_stream(redispatch=None)`（`panel/server.py:986`），再 `recover_stream`、派本班指定地图。另有「时间表玩法」`scheduled_gameplay`（`panel/server.py:2368`）按已保存玩法参数启动上述脚本。 | `panel/jp_daily_schedule.py`（日服独立面板模式下由 `panel/server.py:90-96` 启动 `run_clock` 协程，配置接口 `GET/PUT /api/jp-daily-schedule` `panel/server.py:2640-2657`）：支持固定时刻 `times` 收远征与可选 `on_return`（按数据同步得到的队伍 `finished_at` 触发，默认均关，`jp_daily_schedule.py:24-38,109-139`）。触发时 `open_game()` 并 `runner.start("jp-daily", ..., {"steps": ["收远征"], "expedition_redispatch": plan["redispatch"], "_scheduled_start": True})`（`jp_daily_schedule.py:163-172`）；若与日课同时到点，日课包含收远征则不重复收（`jp_daily_schedule.py:159-161`）。 |
| 导航 / 回城途中顺带处理 | 日课清弹窗 `_popup_sweep` 遇远征结算屏先 `observe_expedition_settlement(via="popup_sweep", ...)` 记账再点过（`touken/flows/daily.py:934-941`），开目录 `_open_menu` 也有观察记账（测试 `tests/test_expedition.py` 的 `test_open_menu_records_settlement_before_skipping`、`test_sweep_records_settlement_before_tapping_through`）。 | `JpNavigator._handle_expedition_return` → `clear_return`（`touken/jp_sally.py:179-181`，`touken/flows/expedition_collect_jp.py:321-339`）：在 `_wait` 目标含 `'home'` 时（`jp_sally.py:193`）及回城/启动路径（`jp_sally.py:331,422`）发现结算屏或归来横幅，就直接跑一趟 `collect_expedition_stream()` **只收不派**；`defer=True` 时只确认存在、留给后面的显式收取步骤。`jp_daily._home` 在收取步骤前设 `defer_expedition_return = True`（`touken/jp_daily.py:58-60,147`），避免提前吃掉归来画面。 |

### 任务奖励领取

| 入口 | 国服 | 日服 |
| --- | --- | --- |
| 独立面板脚本 | **没有独立的 `task_rewards` 脚本注册**（`panel/server.py` 的 `register_script` 列表中无此项），只能经日课、工作流或委托跑到。 | `jp-task-rewards`「日服任务奖励」（`panel/server.py:1878-1885` 注册，`hidden=True, server="jp"`，同受 `list_scripts("jp")` 放行）→ `jp_task_rewards.run_script`（`touken/jp_task_rewards.py:202-210`）。 |
| 一键日课 | `daily` 第⑭步「任务奖励」`self.claim_task_rewards_stream()`（`touken/flows/daily.py:157`）。`ToukenAgent` 继承 `RewardsMixin`（`touken/agent.py:21`），走的是带角标预检的 `RewardsMixin.claim_task_rewards_stream`（`touken/flows/rewards.py:24-34`）。日课逐条消费消息并用 `Verdict`（若有）覆盖词表判分（`daily.py:223-255`）。 | `jp-daily` 默认步骤含「任务奖励」→ `jp-task-rewards`（`touken/jp_daily.py:21,27`）。失败靠 `run_script` 把 `SallyStop` 转成 `FlowAborted` 抛出；`jp_daily.run` 捕获后记该项失败，全部跑完若有失败项再统一抛 `FlowAborted`（`jp_daily.py:145-189`）。 |
| 自定义工作流 / 委托 | `task_rewards` 积木（`panel/workflow.py:341-342` `_stream_node`）调 `agent.claim_task_rewards_stream()` 并接力 `Verdict`（`panel/workflow.py:79-83`）。智能委托 `delegation.py` 在有目标时把 `{"type": "task_rewards"}` 追加进收尾计划（`panel/delegation.py:371-372`），确认单文案写「检查任务角标，有奖励再领」（`panel/delegation.py:402`）。 | `jp-workflow` 可直接放 `jp-task-rewards` 积木（`jp_workflow.available` 放行），`run` 中逐步调注册脚本并在异常时停止工作流（`panel/jp_workflow.py:114-128`）。日服无对应智能委托计划器接线。 |

---

## 二、六项差异速览

三档简写：**实现** = 有实现，**入口** = 入口已接，**实机** = 已有实机记录（「帧标定」表示只有同源运行帧素材标定记录、缺该流程实跑记录，「无」表示无实机记录或代码自述待标定）。

| 维度 | 国服（实现 / 入口 / 实机） | 日服（实现 / 入口 / 实机） | 一句话差异 |
| --- | --- | --- | --- |
| 触发归来 | 是 / 是 / 有（收菜与扫地记账代码注释含实测口径，导航换场景勾动画为既有稳定流程） | 是 / 是 / **部分缺**：`home/catalog` 已标定；结算标题与横幅词代码自述「待日服归来实机标定」 | 国服主动绕「远征→本丸」勾归来动画；日服靠游戏自动归来 + 当前页/导航途中直接接续，不需要绕远征勾动画。 |
| 领取确认 | 是 / 是 / 有（2026-08-20、2026-08-22 实测注释；2026-09-28 真实报文口径） | 是 / 是 / 帧标定（模板与坐标注明 2026-12-11 同源运行帧；缺完整领取仲裁实跑记录，且 JP 数据确认钩子恒 `None`） | 远征：国服收据优先、视觉兜底；日服无收据、字段全 `unknown` 写本地流水账。领奖：国服三路确认 + 数据结果；日服只靠报酬窗 OCR 或按钮变灰。 |
| 已手动收取 | 是 / 是 / 有（玩家优先对账规则与注释，`reconcile_records_with_game`） | 是 / 是 / 帧标定（定时触发侧有「手动收取覆盖旧归期」逻辑与测试，全流程实跑记录缺） | 国服靠收据基线排除 + 手动残留记录对账翻篇；日服靠无结算即 `collected=0` 不再派、`2→1` 队伍变化核对、同步数据归期刷新。 |
| 续派 | 循环内 `same`/资源时薪有实现；**正式入口普遍改走「先 `redispatch=None` 只收，再按常用安排/排班派」**（仅 `routes is None` 兼容分支直传 `redispatch`） | 是 / 是（开关默认关）/ 无再派实跑成功记录（`_confirmed_original_routes` 纯函数与跳过路径有单测，真正派出循环无测试） | 国服常用安排支持多图与收益配置、排班队交排班；日服只支持「核对原图后派回原图」，且 `clear_return` 导航接续永远只收不派。 |
| 任务角标 | 是 / 是 / 有变更与回归记录（`b85d1df`、`80ae514`，2026-12-18） | **无角标早退实现**（每次进任务页逐 tab 判按钮）/ 入口即「无角标逻辑」/ 无角标实机记录 | 国服无角标双帧确认后不进任务页；日服完全不读角标，也不做数据预检。 |
| 空奖励页 | 是 / 是 / 有（报文口径与按钮底色同源实测注释） | 是 / 是 / 帧标定（按钮颜色与标签逻辑有纯色 mock 测试；空页全流程实跑记录无） | 国服 `/mission/index` 预检可全局拦空页；日服恒回退逐页按钮取色，空页按钮认不出会判「未确认」红而非跳过。远征空道具栏国服能判 `none`，日服恒 `unknown`。 |

---

## 三、逐项行为、证据与缺失测试

### 1. 触发归来

#### 国服

- **行为**：
  - 共用循环先 `_collection_facts(0)` 记基线收据集合与 `started_at`，再调 `_collect_trigger_return_animation()`（`touken/flows/expedition_collect.py:44-52`）。
  - 国服钩子 `_collect_trigger_return_animation` **强制先导航到「远征」、再导航到「本丸」换场景**，以此勾出归来动画/横幅；两步任一到不了就 yield 提示并 `return False`（`touken/flows/expedition_collect_cn.py:38-51`）。
  - 随后最多 30 轮翻页：结算屏走 `observe_expedition_settlement`（连看两帧「远征结果」标题防翻页半途误读）+ 像素指纹去重；横幅按配置 OCR（`return_banner_ocr`）点过；本丸模板连续命中 2 次且无横幅/结算判收工；认不出画面 `_collect_skip_transition=True`（默认）会点 `_TAP` 安全区快进，连续超过 5 次认不出置 `screen_unresolved=True` 停止（`touken/flows/expedition_collect.py:54-113`、`touken/flows/expedition_collect_cn.py:56-71,75-107`）。
  - 结束前先尝试用收据仲裁（见「领取确认」）；若 `screen_unresolved` 为真，保留结算记录、yield「⚠️ 当前页面未确认回到本丸……暂不再派」并 `return False`（`expedition_collect.py:114-127`）。该话术含「未确认」，会被 `_is_fail` 判红（`touken/flows/report_judge.py:54-66`）。
- **三档**：有实现 = 是；入口已接 = 是（日课、`expedition` 脚本、`dispatch` 排班、工作流 `expedition` 积木均接到）；已有实机记录 = 有（结算同屏像素稳定性注释「2026-09 实测同屏三帧 meanabs=0.0」见 `expedition_collect_cn.py:230-233`，结算编号 OCR 易漏注释「实测会漏」见 `expedition_collect_cn.py:423-424`；本轮未复核实机）。

#### 日服

- **行为**：
  - **日服游戏自动播放归来**，适配层 `_collect_skip_transition = False`，认不出的过场只等待、**不点未识别的弹窗或画面**（`expedition_collect_jp.py:87-88`；测试 `test_unrecognized_transition_is_not_tapped`）。
  - `_collect_trigger_return_animation`（`expedition_collect_jp.py:95-152`）分支：
    1. `_return_on_screen=True`（`clear_return` 已确认当前屏就是归来画面并交棒）→ 直接接续，日志「接续自动归来的远征」。
    2. 当前帧 `_return_visible(scene)` 成立（`scene ∈ {home, unknown, dialog}` 且看到结算屏，或非 dialog 屏同时看到横幅）→ 直接接续结算；若有 `watch` 且最新队伍数据在 `PARTY_DATA_MAX_AGE` 内，记为收取前快照 `_before_collection`（`expedition_collect_jp.py:90-93,105-111`）。
    3. 当前已在 `home` 且不满足 `verify_route`（`watch is not None` 且存在 `JP_DATA_DIR/state/expeditions.json` 原图记录文件时才为真）→ **直接在本丸等归来，不去远征列表页**（`expedition_collect_jp.py:112-115`；测试 `test_idle_home_never_visits_expedition`、`test_no_route_record_never_triggers_detour`）。
    4. 其余情况按画面分类退回/导航：开再派且 `verify_route` 时才可能经「远征」列表核对原图记录再点返回箭头（`common/back`）回城；`formation` 点返回偏移；`era/map/team` 先开目録再回目录本丸瓦；未确认回本丸入口或归来画面则抛 `SallyStop`（`expedition_collect_jp.py:117-152`）。
  - 归来横幅识别要求 ROI 内**同时** OCR 到「帰」和「遠征」且**不含**「強制」（防把「強制帰還」类提示当归来点掉，`expedition_collect_jp.py:39-40,161-165`；测试 `test_unrelated_return_text_is_not_a_banner`）。本丸用模板 `home/catalog`（`expedition_collect_jp.py:42,167-168`）。
  - **导航途中自动接续**：`clear_return(nav, scene, defer=False)` 只在 `scene ∈ {home, unknown, dialog}` 且 `_return_visible` 为真时触发；`defer=False` 时置 `_return_on_screen=True` 并跑公共收取循环，若循环返回假则抛 `SallyStop("远征归来后没能确认回到本丸")`（`expedition_collect_jp.py:321-339`）。该路径**不做再派**。
- **三档**：有实现 = 是；入口已接 = 是（独立脚本、`jp-daily`、`jp-workflow`、定时/归来排程 `jp_daily_schedule`、导航 `clear_return`）；已有实机记录 = **部分**：`home/catalog` 注明「已标定（来自运行帧）」，但结算标题「遠征結果」与横幅「遠征」「帰」在模块 docstring 明确写「**待日服归来实机标定**」（`expedition_collect_jp.py:8-12`，自 `9085fe8` 起保留至 `21538be` 后仍未标完成），ROI 与点击点注明「从国服配置按比例迁移」。

#### 缺失测试（触发归来）

- 国服 `_collect_trigger_return_animation` 本身的单测缺失：`tests/test_expedition_collect.py` 用通用假宿主测共用循环（含 `test_not_reaching_home_stops_early`），`tests/test_game_facts_flows.py` 的 `CollectionHost` 直接替换 `navigate_to_stream`；没有针对 `CnExpeditionCollectViewMixin._collect_trigger_return_animation` 在导航中途弹出归来横幅/结算屏时与 `navigate_to_stream` 配合的测试。
- 日服 `clear_return` 在 `scene == 'dialog'` 且 `defer=False` 时「只认结算屏、不点横幅」的分支缺直接测试（现有 `test_defer_to_explicit_collection` 测的是 `defer=True` 不点击；`test_navigation_resumes_automatic_return` 里 `nav.classify` 恒返回 `"unknown"`）。
- 日服「遠征結果」「帰」「遠征」在真实归来运行帧上的 OCR 命中率无自动化样本回归测试，代码也自述待实机标定。

### 2. 领取确认

#### 2a. 远征结算确认与记账

- **国服**：
  - 共用循环无收据（`_collection_facts` 返回 `None` 或 `[]`）时回退视觉流水记账 `_record_visual_settlement`；有收据时用 `_collection_facts(started_at, excluded)` 的新收据覆盖结算列表，并调 `_forget_collected_records(receipts)` 销派遣记录（`expedition_collect.py:114-124`）。
  - 视觉观察 `observe_expedition_settlement` 读「第X部队」、`era/slot/map_name`（读不全时按图名反查 `_MAPS_TABLE`）、四基础资源（逐行 `ok/zero/unknown`，0 不入 `rewards`）、结果（`成功/大成功/失败/unknown`）、特殊道具栏（`special_status ∈ ok/none/unknown`）；认不出一律 `unknown` 不猜（`expedition_collect_cn.py:75-135,262-433`）。
  - 收据来自 `read_events` + `expedition_settlements`（`/conquest/complete` 类游戏结果记录）并经 `link_execution` 关联执行记录；`_record_visual_settlement` 内若 `_settlement_receipt_for(obs)` 找到同部队、同图、10 分钟内的收据，只写核对日志不重复入账，否则记 `expedition.settled` 与 `resource.change`（`evidence="settlement_ocr"`）（`expedition_collect_cn.py:137-227,488-507`）。
  - **三档**：有实现 = 是；入口已接 = 是；已有实机记录 = 有（`game_state` / 收据口径相关测试 `tests/test_game_facts_flows.py:129-153` 覆盖「收据优先于视觉、排除历史收据、页面未确认不派」；同源实测注释见 `expedition_collect_cn.py:232`）。
- **日服**：
  - `_collection_facts` **恒返回 `[]`**，docstring 注明「日服收据通道（JSON 收据仲裁）未建（/conquest 归来报文未样本化）」（`expedition_collect_jp.py:13-15,175-178`）。
  - 结算确认只认「遠征結果」标题连看两帧（间隔 0.4s）+ 中部画面 64×48 灰度缩略 MD5 指纹去重；**v1 不读队伍/地图/奖励字段**，返回 `team_no/era/slot/map_name=None`、`result="unknown"`、`rewards="unknown"`（`expedition_collect_jp.py:185-214,277-287`）。
  - 因公共循环收到空收据列表走 `else` 分支，逐份调 `_record_visual_settlement` 追加写本地 `JP_DATA_DIR/collect_journal.jsonl`（`server="jp"`、字段照实 `unknown`），并更新 `_settlement_count` 供后续再派核对；即使随后 `screen_unresolved=True` 返回 `False`，前面翻到的流水账也已写入（`expedition_collect_jp.py:216-228`、`expedition_collect.py:122-127`）。**不写 `resource.change` 资源入账，也不销任何派遣记录文件**（`_forget_collected_records` 为空函数，`expedition_collect_jp.py:180-181`）。
  - **三档**：有实现 = 是；入口已接 = 是；已有实机记录 = 缺（结算标题/横幅自述待标定；无收据数据确认通道）。

#### 2b. 任务奖励领取确认

两服共用 `TaskRewardsLoopMixin.claim_task_rewards_stream`（`touken/flows/task_rewards_loop.py:21-165`）：导航 → 逐 tab 数据预检（若钩子非 `None`）→ 标签存在性检查 → 按钮三态（`active/inactive/None`）→ 点击后 `_task_reward_confirm(boundary)` 游戏结果仲裁、报酬弹窗读取与关闭、`_task_reward_dismiss_stale` 失效弹窗补点、`_task_reward_wait_confirmation` 等按钮变灰或迟来弹窗 → 有明确证据才记成功，否则进 `unconfirmed` 并返回 `Verdict(False, "✗ 未确认领取结果：…")`；全部确认才返回 `Verdict(True, "✓ 所有任务奖励领取完毕")`。只领日常/月常/活动标签，**活动标签不存在时不点**（防坐标落到「主线」，`task_rewards_loop.py:23-24,59-62`）。

- **国服差异点**：
  - `_task_reward_confirm` 调 `confirm_operation(self.device, boundary, "task_rewards")` 拿游戏结果（`True/False/None`）；按钮 `active` 判定除模板（阈值 0.95）外还要求按钮中心区域底色超半数接近 `(8,116,211)`，`inactive` 要求接近 `(128,128,128)`（`touken/flows/task_rewards_cn.py:151-187`）。
  - `_task_reward_dismiss_stale` 用模板 `通用_确定.png` 点掉「任务信息已失效」并最多 8 次（每次隔 0.5s）等一键领取按钮恢复后补点一次（`task_rewards_cn.py:189-204`、`task_rewards_loop.py:85-108`）。
  - 报酬弹窗「任务达成报酬一览」由 `_read_reward_popup` 逐格（最多 8 格）模板认资源图标 + OCR 读数量，撞图标或读不出数量会跳过并在账本说明；`_task_reward_record_claimed` 优先按数据结果奖励清单、否则按弹窗 OCR 发 `resource.change`（`task_rewards_cn.py:221-231,295-399`）。
  - 收尾 `_task_reward_close_list` 识别 `popup_close` 模板关闭任务列表并清 `current_location = None`（`task_rewards_cn.py:233-249`）。失败出口通过 `Verdict` 接力给日课/工作流判红。
  - **三档**：有实现 = 是；入口已接 = 是；已有实机记录 = 有——「任务信息已失效吞点击」手动实测与 `2026-08-20 日课血泪`（`task_rewards_loop.py:85-87`）、日常 tab 弹窗 5 秒才弹的 `2026-08-22 安装版实测`（`task_rewards_loop.py:110-113`）、按钮底色「同源实测 BGR」（`task_rewards_cn.py:166`）、`/mission/index` status=2 口径来源 `2026-09-28 真实报文`（`task_rewards_cn.py:45-49`）、弹窗格子几何 1280×720 实测（`task_rewards_cn.py:10-14`）。
- **日服差异点**：
  - 类签名 `JpTaskRewards(JpNavigator, TaskRewardsLoopMixin)`（`touken/jp_task_rewards.py:43`），直接复用共用循环，不经 `RewardsMixin`。
  - 数据确认与预检全缺：`_task_reward_claimable` 恒 `None`（`jp_task_rewards.py:70-71`）、`_task_reward_confirm` 恒 `None`（`jp_task_rewards.py:130-131`）。因此永远只靠画面两路证据：按钮变灰（`inactive`）或报酬弹窗（`popup`）。
  - 报酬弹窗判定 `_is_receipt`：画面分类为 `mission_receipt` 且固定区域 OCR 含 `'受け取りました'`（`jp_task_rewards.py:141-144`）。`_close_reward_popup` 只有确认当前是 `mission_receipt` 才调 `_close_receipt`（先找 `mission/close` 模板，找不到抛 `SallyStop` 不盲点，关窗后等回 `mission_list`）；`_receipt_seen` 记录关掉的收据，使「弹窗在两次轮询之间被关掉」仍能作为领取证据（`jp_task_rewards.py:133-162,167-178`；测试 `test_reward_popup_closed_between_polls_remains_evidence`）。
  - 按钮状态 `_claim_state`：先确认当前在 `mission_list` 且选中标签文案未变，再在固定框 `_CLAIM_BOX=(1236,685,1402,823)` 找 `mission/claim` 模板（阈值 0.92），取按钮附近像素 `(point.x-56, point.y-46)`：橙红判据 `r>=160 and r-g>=45 and g-b>=45` → `active`；灰色判据 `min>=130 and max-min<=12` → `inactive`；其余 → `None`（不点）（`jp_task_rewards.py:25,106-120`）。点击前 `_task_reward_click_claim` 再复查一次按钮状态与坐标，变了就抛 `SallyStop`（`jp_task_rewards.py:122-128`）。
  - `_task_reward_dismiss_stale` **恒返回 `False`**：日服没有「任务信息已失效」识别与补点逻辑（`jp_task_rewards.py:164-165`）。若点击被某确认弹窗吞掉，只能等 8 秒确认窗口超时后判未确认，不会主动点「确定」。
  - `_task_reward_record_claimed` 只发 `task_rewards.claimed` 事件（`evidence='reward_popup'` 或 `'claim_button_inactive'`），**不解析奖励物品和数量、不发 `resource.change`**（`jp_task_rewards.py:180-182`）。
  - 入口成败判定：`JpTaskRewards.run_script` `yield from rewards.claim_task_rewards_stream()` **丢弃返回的 `Verdict`**，改看实例旗标 `self.unconfirmed`（由 `record_event('task_rewards.unconfirmed', ...)` 置 `True`）抛 `SallyStop`，再由外层统一转成 `FlowAborted`（`jp_task_rewards.py:50,184-199,202-210`）。当前共用循环每次把 tab 放进 `unconfirmed` 前都会发该事件，旗标路径与 `Verdict(False)` 等价，但属于靠副作用旗标的隐式耦合。
  - **三档**：有实现 = 是（视觉两路确认实现完整）；入口已接 = 是；已有实机记录 = **帧标定级**：`_TABS` 注释注明 `2026-12-11 日服浏览器同源运行帧`、模板 `mission/list`、`mission/receipt`、`mission/claim`、`mission/close` 于 `6e249ad`（2026-12-11）加入，`jp_vision.py:4-5` 规定 JP 模板从实跑帧裁剪；但未见任务奖励完整仲裁链路的实跑成功记录，且弹窗读取不记明细。

#### 缺失测试（领取确认）

- 日服缺少把 `JpTaskRewards` 放进 `claim_task_rewards_stream()` 跑完整流程的测试：`tests/test_jp_task_rewards.py` 只有 3 个测试（按钮取色三参数、活动标签被「主要」顶替时拒绝、`_receipt_seen` 保留弹窗证据），共用循环的 21 个分支测试（`tests/test_task_rewards_split.py`）全用 mock 钩子宿主。因此 JP 特有的「`_is_receipt` 关窗 → 回 `mission_list` → `_task_reward_close_list` → `unconfirmed` 旗标 → `run_script` 抛 `FlowAborted`」链路无测试。
- 日服 `_task_reward_confirm` 恒 `None` 下，若出现非 `mission_receipt` 的弹窗挡住按钮且按钮状态读成 `None`，会走 `before_click` 未确认跳过而非 `after_click`；点击后弹窗遮挡导致 `_claim_state` 为 `None`、8 秒后判 `after_click` 未确认的组合无测试。
- 日服 `_task_reward_dismiss_stale=False` 时「出现带确定按钮的提示弹窗 → 脚本不点确定 → 判未确认并抛 `FlowAborted`」无测试。
- 日服 `run_script` 未直接断言返回 `Verdict`（只测内部 `_task_reward_record_claimed` 与旗标间接关系）：若将来有人改了共用循环新增一个「进 `unconfirmed` 列表但漏发 `task_rewards.unconfirmed` 事件」的出口，`JpTaskRewards.run_script` 会漏抛 `FlowAborted`；现有测试没有守护这条不变量。

### 3. 已手动收取

#### 国服

- **远征**：
  - 收取开始时用 `_collection_facts(0)` 的全部历史收据 key 建 `excluded`，再按 `started_at` 之后的新收据确认本次结算（`expedition_collect.py:44-46,114`；`tests/test_game_facts_flows.py:129-143` 验证历史收据不触发再派）。玩家此前手动收掉的远征不会作为新收据重复入账或触发循环内再派。
  - 玩家已手动收完、画面上没有横幅/结算时，公共循环回本丸连看两次后 `collected == 0`，输出「[收菜] ✓ 没有远征回来，本丸风平浪静～」并 `return True`（`expedition_collect.py:129-133`）；「没有远征回来」在 `report_judge._PASS_RE` 白名单内，不会被词表误判红（`report_judge.py:34`）。
  - 外层日课面板路径 `_daily_expedition_step` 在只收之后仍按「常用安排」派空闲队，并先用 `reconcile_records_with_game` 按 `/party/list`（队伍状态 status=1 待命）对账删除玩家手动收菜后残留的派遣倒计时记录（`touken/flows/daily.py:424-456`、`touken/flows/expedition.py:74-103`），日志明示「你已手动收菜？以游戏为准继续安排」。数据缺失或对账异常时回退旧记录不硬删（`test_expedition_reconcile.py` 覆盖）。
- **任务奖励**：
  - 第一道：角标预检确认无角标（双帧一致 False）→ 不进任务页，直接 `Verdict(True, "✓ 任务没有角标，无需领取")`（`rewards.py:27-33`）。
  - 第二道：进页后每 tab 前 `_task_reward_claimable()` 读 `/mission/index` 最新未过期记录，没有任何 `status==2`（达成待领）任务 → 直接跳过该 tab 不发点击，记 `task_rewards.none`（`task_rewards_cn.py:42-64,128-130`、`task_rewards_loop.py:49-58`）。报文缺失/过期/坏包返回 `None` 回退按钮模板。
  - 第三道：按钮已灰 `inactive` → 跳过记 `task_rewards.none`（`task_rewards_loop.py:144-147`）。
  - 注意：若脚本预检通过后、点击前后玩家又手动领走，导致游戏结果确认 `outcome is False`，共用循环会输出「游戏拒绝本次领取，本次不计成绩」并计入 `unconfirmed` 判红（`task_rewards_loop.py:137-143`），不会特判成「其实是玩家刚领过」。

#### 日服

- **远征**：
  - 玩家已手动收完时无横幅/结算 → `collected == 0` → `return True`（`expedition_collect.py:132-133`）。`run_script` 即使 `redispatch=True` 且 `watch` 已连上，调 `redispatch_stream` 时第一道 `if not getattr(self, "_settlement_count", 0): return` 就直接返回，**不会把已手动收过的队再派出去**（`expedition_collect_jp.py:239-241`）。
  - 部分手动、部分脚本收：再派候选要求 `before` 状态为 `2`（远征中）且 `after` 状态为 `1`（本丸）的队集合 `returned`，且 `len(returned) == _settlement_count`，再逐队核对 `conquest_summary` 的 `field_id` 与 `expeditions.json` 里保存的原图 `era/slot/map_name` 完全一致（`_confirmed_original_routes`，`expedition_collect_jp.py:48-73`）。玩家提前手动收掉的队在本轮 `before` 快照里已经是 `1`（不在 `returned` 内）；若因此导致 `len(returned) != _settlement_count`，`_confirmed_original_routes` 直接返回 `{}` 整批不再派（保守失败方向）。
  - 定时「归来触发」`on_return` 侧：`_return_due` 只读数据同步落库的最新 `home.observed` 事件，注释明确「手动收取后的空列表也会覆盖旧归期」（`panel/jp_daily_schedule.py:109-139`）；测试 `tests/test_jp_daily_schedule.py:166` `test_live_returns_ignore_imports_busy_and_manual_collection` 覆盖非实时同步来源忽略、忙碌顺延、新数据替换旧归期。
- **任务奖励**：
  - 无角标、无数据预检：玩家手动领过的 tab 只能靠 `_claim_state` 判出灰色 `inactive` 才安静跳过（记 `task_rewards.none`）。若按钮模板没找到或颜色落在灰/橙阈值之外（返回 `None`），按「未确认按钮状态，本次不点击也不计成绩」记 `unconfirmed` → 判红（`jp_task_rewards.py:106-120`、`task_rewards_loop.py:148-154`）。
  - 若玩家手动领取后**留下未关的报酬窗**再启动日服任务奖励：`_task_reward_goto` 开头检测到 `screen == 'mission_receipt'` 会先调 `_close_receipt(image)` 关掉再导航去任务列表（`jp_task_rewards.py:57-61`）。注意 `_close_receipt` 内部先判 `_is_receipt`，找不到关闭模板会抛 `SallyStop`，此时脚本终止。

#### 缺失测试（已手动收取）

- 日服「玩家手动先收走一部分队伍，脚本随后收剩下部分并 `redispatch=True`」的端到端单测缺失：现有 `test_redispatch_uses_only_returned_teams_with_matching_current_route` 只测 `_confirmed_original_routes` 纯函数，未覆盖「部分队 `before` 已是 `1` 导致 `len(returned) != _settlement_count` → `redispatch_stream` 整批跳过并 yield 提示」的组合场景（纯函数测试虽断言了 `settlements=2` 只匹配 1 队时返回 `{}`，但没走 `redispatch_stream` 的 yield 分支）。
- 日服 `JpTaskRewards._task_reward_goto` 遇到初始画面已是 `mission_receipt`（玩家手动领完留下的报酬窗）时调 `_close_receipt` 再进任务列表的分支无测试。
- 日服「三 tab 均已被玩家手动领完、按钮全灰」时走完整 `claim_task_rewards_stream` 返回 `Verdict(True)` 且 `run_script` 不抛异常的测试缺失。
- 国服「玩家在游戏数据预检之后、点击之前手动领走」导致 `confirm_operation` 返回 `False` 的竞态：共用循环只测了抽象的 `test_game_rejected_is_not_counted`（`test_task_rewards_split.py`），未把「已手动领取被拒」与「真异常被拒」区分开（两者当前都判红）。

### 4. 续派

#### 国服

- **循环内续派（`collect_expedition_stream(redispatch=...)`）有实现**（`expedition_collect.py:135-168`）：
  - `redispatch="same"`：按视觉/收据结算里的 `team_no`（去重 `dispatched` 集合）派回 `era/slot` 原图；`era` 为空或 `slot` 与 `map_name` 都空则跳过该队（yield「归来信息没读全，这队跳过」）。注意：收据路径构造的 `settlements` 把 `map_name` 置 `None`（`expedition_collect.py:116`），靠 `era` 和 `slot` 再派。
  - `redispatch="<资源名>"`：调国服 `_pick_map_for_goal(resource)` 按 `expedition_maps.json` 大成功收益/时长时薪挑最高图（`expedition_collect_cn.py:457-484`），找不到该资源地图则 yield「再派跳过」并 `return`（生成器返回值 `None`）。
  - 实际派遣复用 `self.expedition_stream(era=..., map_name=..., team_no=..., map_slot=...)`。
- **正式入口接线情况（与「有实现」不同）**：
  - 面板「远征」脚本 `_build_expedition_manager`、日课面板路径 `_daily_expedition_step`、工作流 `expedition` 积木（非 `koban_goal` 分支）**全部固定传 `redispatch=None`**（`panel/server.py:1076`、`touken/flows/daily.py:425`），然后走外层「常用安排」`common_plan`/`routes` 逐条派：跳过 `managed_teams()`（自动排班负责的队伍，提示「只收归来奖励，续派交给排班」）、检查剩余时间（日课路径还先对账删残留）、可套编队预设、走 `agent.expedition_stream`（`panel/server.py:1069-1101`、`daily.py:443-499`）。
  - 因此循环内 `redispatch="same"` / 资源时薪再派**只在非面板兼容路径 `routes is None` 接入**（默认 `fallback_redispatch` 取 `plan.get("expedition_redispatch", "same")`，配置模板 `daily.expedition_redispatch` 为 `"same"`，`daily.py:149,395-400`、`touken_config.example.json`）。调用方把 `redispatch=None` 传给 `_build_dispatch` 前的收菜也是只收不派（`panel/server.py:986`），真正的派遣由排班本班参数完成。
- **风险点（静态发现，未改代码）**：`_build_expedition_manager` 和 `_build_dispatch` 都**丢弃**了 `yield from agent.collect_expedition_stream(redispatch=None)` 的返回值（`panel/server.py:986,1076`）。循环内部「页面未确认回到本丸 → `return False` 暂不派」只约束循环自己的 `redispatch` 段；在 `_build_expedition_manager` 里，收菜返回 `False` 后外层仍会继续 `recover_stream` 并进入常用安排派遣循环（后续能否派成取决于 `recover_stream`/`expedition_stream` 自身的画面与伤势校验，本单未逐行展开这两个下游校验）。日课路径 `_daily_expedition_step` 则会对内层 yield 消息扫 `_is_fail`，把「未确认回到本丸」判为 `ok=False`（`daily.py:404-431`）。
- **三档**：有实现 = 是（内层再派 + 外层常用安排/排班续派两套）；入口已接 = 是（但入口主接的是「`redispatch=None` + 外层派遣」，内层 `redispatch="same"/资源名` 仅非面板兼容路径接入）；已有实机记录 = 有（常用安排/收菜链路属长期日课功能，派遣记录对账规则注释引 2026-10-14 玩家优先规则 `expedition.py:77`；内层 `redispatch` 在正式面板的直接运行记录未见单独标注）。

#### 日服

- 日服**不走公共循环的内层 `redispatch` 参数**：`run_script` 固定调 `host.collect_expedition_stream()`（不传 `redispatch`，即 `None`），收完确认 `completed is not False` 后，才在自己这边调 `host.redispatch_stream(...)`（`expedition_collect_jp.py:312-316`）。因此日服也没有实现 `_pick_map_for_goal`（资源时薪再派模式在日服不存在；若外部强行给日服 `collect_expedition_stream(redispatch="小判")` 会在 `_pick_map_for_goal` 处 `AttributeError`，但正式入口不会这么调）。
- `redispatch` 开关语义：`run_script` 只认 `params.get("redispatch") in (True, "same")`（`expedition_collect_jp.py:301`）。为真时才尝试连接 `PartyWatch`；连不上（`PartyWatchError`）yield「日服队伍数据未连上，本次只收远征」，把 `watch` 置 `None` 继续只收、收完不再派（`expedition_collect_jp.py:305-316`）。
- `redispatch_stream(sakura_before_dispatch)` 条件链（`expedition_collect_jp.py:239-267`）：
  1. `_settlement_count == 0` → 静默返回（不 yield 任何消息）。
  2. `_before_collection` 为空 → yield「未确认收取前的远征队伍，本次跳过再派」并返回。
  3. 读 `JP_DATA_DIR/state/expeditions.json` 失败或为空 → yield「没有可核对的原图记录，本次跳过再派」。
  4. 先 `navigate_to_stream("远征")`，再用 `_fresh_party(boundary)` 等收取后新鲜队伍数据；`_confirmed_original_routes` 要求 `2→1` 归来队数等于 `_settlement_count`，且每队当前 `conquest_summary.field_id` 与原图记录 `(era-1)*4+slot` 一致。
  5. 若核对上的 `routes` 数少于 `_settlement_count`（例如部分队缺原图字段），yield「有归来队伍的原图未核实，只再派核对成功的队伍」，只派核对成功的队。
  6. 逐队：yield 提示 → 调 `jp_expedition_sakura.before_dispatch(self, team, sakura_before_dispatch)`（可选收前/派前补花，`sakura_before_dispatch` 默认 `False`）→ `jp_expedition.dispatch_stream(self, team, era, slot, name)`；若返回假则抛 `SallyStop(f'部队{team}再派未确认成功')`。
  - 注：`_before_collection` 的取得时机有两处——若开场直接看到归来画面，取 `watch.latest()`（只要年龄不超过 `PARTY_DATA_MAX_AGE`）；若经远征列表页核对，则记 `boundary = time.time()` 后用 `_fresh_party(boundary)` 等一条**时间戳大于 boundary** 的新队伍快照（`expedition_collect_jp.py:107-110,128-130,230-237`）。
- **正式入口**：`jp-expedition-collect` 的 `redispatch` 开关（默认 `False`，`panel/server.py:2136-2137`）、`jp-daily` 的 `expedition_redispatch` 开关（默认 `False`，`panel/server.py:2089-2090` → `jp_daily.py:116`）、`jp-workflow` 中对应积木参数、`jp_daily_schedule` 的 `redispatch`（默认 `False`，`jp_daily_schedule.py:26,163-164`）全部已接到 `run_script` 该参数。导航接续 `clear_return` 与「无 `watch`」情况一律只收不派。
- **三档**：有实现 = 是（仅派回原图模式）；入口已接 = 是（默认关）；已有实机记录 = **缺再派实跑成功记录**（`748216b`「接入日服远征再派和定时日课」、`715252b`「日服远征支持派遣前逐振补花并核对原队和装备」为功能提交，代码/提交说明未见明确写再派全流程实机跑通；有单测覆盖核对与跳过路径）。

#### 缺失测试（续派）

- 日服 `redispatch_stream` **真正执行派出的循环段**（`expedition_collect_jp.py:260-267`，含 `before_dispatch` 补花透传、`jp_expedition.dispatch_stream` 调用参数、返回 `False` 时抛 `SallyStop`）在 `tests/test_expedition_collect_jp.py` 中**没有任何测试走到**（现有测试只覆盖 `_confirmed_original_routes` 纯函数和 `routes` 为空的提前返回）。
- 日服 `expedition_collect_jp.run_script` 入口层无直接测试：`PartyWatch` 连接抛 `PartyWatchError` 时降级只收、`completed is False` 时抛 `FlowAborted` 且不进入 `redispatch_stream`、`redispatch` 传 `"小判"` 等非 `(True, "same")` 值时不开启再派，均未测。
- 国服外层 `_build_expedition_manager` 在 `collect_expedition_stream` 返回 `False`（画面未确认回本丸）后仍继续执行 `recover_stream` 与常用安排派遣的行为无测试（`tests/test_daily_workflow.py:586-598` 只测了 `_daily_expedition_step`）。
- 国服内层 `redispatch` 在 `redispatch != "same"` 且 `_pick_map_for_goal` 返回 `None` 时裸 `return`（StopIteration 值为 `None` 而非 `False`）的行为有测试 `test_redispatch_goal_without_map_skips`（只查 yield 文案，未断言返回值为 `False` 或判分结果），外层若有人改用内层 `redispatch` 会有返回值口径缺口。

### 5. 任务角标

#### 国服

- **行为**：`RewardsMixin.claim_task_rewards_stream`（`touken/flows/rewards.py:24-34`）在进共用循环前调 `self._task_reward_badge()`：
  - `badge is False` → yield「[TASK] 任务没有角标，本次无需进入任务页」并返回 `Verdict(True, "✓ 任务没有角标，无需领取")`。
  - `badge` 为真 → yield「[TASK] 发现任务角标，前往领取」继续进内层循环；`None`（读不出）→ 不打印角标提示，照常走原路径（「Unknown must never suppress a claim」，`task_rewards_cn.py:76`）。
- **识别细节**（`task_rewards_cn.py:67-120`）：
  - 只在 `1280×720` 帧、且「通用入口」（`x=979,y=462`）或「本丸」（`x=1188,y=335`）锚点背景色符合预期、ROI 内 OCR 出精确「任务」（`score>=0.85`）时判断；左上看「通用入口」目录页背景未被压暗才参与。
  - 绿圈像素占比 `>0.45` 判有角标（True）；`<0.05` 且内角像素接近空底色 `empty` 判无角标（False）；介于中间或遮挡不清返回 `None`。
  - 当前页不在入口且 `current_location != "任务"` 时先 `_open_menu()` 开目录再看一次；`badge is False` 时睡 `0.35s` 复查一帧，必须两次都是 `(page, False)` 才返回 `False`，否则回退 `None` 继续进页。
- **入口**：所有经 `ToukenAgent.claim_task_rewards_stream()` 的正式入口都带这层角标预检（日课 `daily.py:157`、工作流 `task_rewards` 积木 `panel/workflow.py:341-342`、委托 `task_rewards` 节点 `panel/delegation.py:372`）。注意 `RewardsMixin._task_reward_close_list` 关窗后把 `current_location = None`（`task_rewards_cn.py:247-249`），下次再进日课/复查时角标预检按当前画面而非旧 `current_location=="任务"` 判断（对应 `80ae514` 修复与测试 `test_home_after_claim_overrides_stale_task_location`）。
- **三档**：有实现 = 是；入口已接 = 是；已有实机记录 = **有变更与实测回归背景记录**：提交 `b85d1df`（2026-12-18「国服委托统一检查任务奖励，确认无角标时跳过进页」）、`80ae514`（2026-12-18「领奖关窗后清除旧页面状态，复查时以当前任务角标为准」），配套 `tests/test_task_badge.py` 5 个测试与 `tests/test_rewards_verdict.py:164-173` 的 `Verdict` 绿/接力断言。代码注释本身未单独标像素阈值的标定日期，但属本机生产日课/委托在用功能。

#### 日服

- **行为**：**没有任务角标检查**。`JpTaskRewards` 直接继承 `TaskRewardsLoopMixin`，`claim_task_rewards_stream` 不经过 `RewardsMixin`，类内也无 `_task_reward_badge` 方法；每次运行都会 `_task_reward_goto` 打开任務页并逐 tab 检查。虽然素材里有 `home/badge.png`（用于 `jp_sally.py` 的 `SCREENS` 画面分类，见 `touken/jp_sally.py:82`），但它不是任务奖励角标早退逻辑，二者不能混为一谈。
- **三档**：有实现 = 否（角标早退未实现）；入口已接 = 无此逻辑可接（现有入口每次都进任务页判按钮，这条路径本身已接）；已有实机记录 = 无（也没有日服任务角标 ROI 或阈值标定记录）。

#### 缺失测试（任务角标）

- 日服侧因无角标功能，自然无测试；若主线计划为日服补角标早退，需要从零补角标位置标定与「无角标跳过 / 有角标进入 / 读不出不拦」三组测试。
- 国服 `_task_badge` 中「绿圈占比落在 0.05～0.45 之间 → 返回 `(page, None)`」（`task_rewards_cn.py:94-97`）的像素区间在 `tests/test_task_badge.py` 无直接构造对应用例（现有 `None` 用例走的是 `(None, None)` 未识别入口或「先无后有」复查翻转，`frame()` 只画实心圆，不模拟半遮挡中间态）；`_open_menu()` 返回 `False` 时 `_task_reward_badge` 返回 `None` 继续走原路径的分支也无单独断言（`test_task_badge.py` 中 `_open_menu` 恒 mock 为 `True`）。

### 6. 空奖励页

> 「空奖励页」可能指两种现场：**(A) 任务奖励某标签页/整页没有可领奖励**（共用循环注释 `task_rewards_loop.py:51` 就称「空 tab 瞎点」）；**(B) 远征结算页「获得道具」栏为空，或一轮没有任何队伍回来**。两种都列出。

#### (A) 任务奖励空页 / 空标签页

- **国服**：
  - 整页都无可领：有角标才进页；即使角标误报/残留进了页，`_task_reward_claimable`（`/mission/index`）全局确认无 `status==2` 任务时，每个 tab 在切页和按钮识别**之前**就被拦下（yield「数据确认没有可领奖励，跳过」，记 `task_rewards.none`），连活动标签 OCR 都不执行（`task_rewards_loop.py:53-58`；测试 `test_facts_none_skips_activity_tab_before_ocr_guard`）。
  - 数据预检不可用（`None`）时：逐 tab 点标签 → 按钮状态为 `inactive`（灰模板定位 + 灰色底色过半）→ 跳过并记 `task_rewards.none`（yield「已确认没有可领奖励，跳过」）；活动标签不在配置位置时直接跳过、不点（`task_rewards_cn.py:132-175`）。
  - 空页跳过不算 `unconfirmed`，最终关任务列表并返回 `Verdict(True, "✓ 所有任务奖励领取完毕")`（`task_rewards_loop.py:156-165`）。
  - **三档**：实现 / 入口 / 实机 = 是 / 是 / 有（同源实测按钮底色注释、`2026-09-28 真实报文` status 口径；`tests/test_mission_reward_precheck.py` 11 测与 `test_task_rewards_split.py` 覆盖）。
- **日服**：
  - `_task_reward_claimable` 恒 `None`，所以**没有全局空页拦截**，三页全空也一定会逐页切过去看按钮（`jp_task_rewards.py:70-71`）。
  - 空页正常情况：`_task_reward_tab_present` 核对标签文字（日常 `'日課'`、月常 `'月課'`、活动 `'催物'`）→ `_task_reward_click_tab` 若未选中（靠 `(83, y-24)` 像素灰度与色差判断选中态）点 `(102, tab_y)` → `_claim_state` 找到按钮且像素符合灰判据 → `inactive` 跳过记 `task_rewards.none` → 最终绿（`jp_task_rewards.py:52-104,106-120`）。
  - 空页的失败敏感点：
    1. 日常/月常标签文字 OCR 结果不等于硬编码字符串时，`_task_reward_tab_present` 直接 `raise SallyStop(f'未认出{tab_name}任务标签，已停止')`（`jp_task_rewards.py:77-81`）——不是「跳过空页」，而是整趟任务奖励中止转 `FlowAborted`（`jp_task_rewards.py:209-210`）。
    2. 空页上按钮找不到（不在固定 `_CLAIM_BOX` 内）或像素颜色卡在灰判据 `min>=130 且极差<=12` 之外 → 返回 `(None, None)` → 记 `unconfirmed`（`stage="before_click"`）→ 跑完所有 tab 后 `run_script` 抛 `FlowAborted('有任务的领取结果未确认，请查看运行记录')`（`task_rewards_loop.py:148-154,161-163`、`jp_task_rewards.py:202-208`）。
  - 标签配置写死在 `_TABS = {'日常': ('日課', 301), '月常': ('月課', 448), '活动': ('催物', 745)}`（`jp_task_rewards.py:15`），`_task_reward_config()` 不读用户配置（`jp_task_rewards.py:52-53`）；国服标签坐标与按钮模板读 `config["task_reward"]`（`task_rewards_cn.py:106-108`）。
  - **三档**：有实现 = 是（靠逐页按钮灰判跳过实现）；入口已接 = 是；已有实机记录 = 帧标定（坐标/模板来自 2026-12-11 同源运行帧，按钮取色判据未见空页实机样本记录注释）。

#### (B) 远征无队伍归来 / 结算页空道具栏

- **国服**：
  - 一轮没有结算且回本丸确认：`collected == 0` → yield「没有远征回来」→ `return True`，不进内层再派（`expedition_collect.py:129-133`）。
  - 结算页「获得道具」栏为空：`_read_special_rewards` 按 `column_roi` 黑色墨水占比 `< 0.16`（`special_cfg.get("empty_ink_max", 0.16)`）判 `special_status="none"`，返回空列表；只有墨水超阈值且认不出内容才判 `unknown` 并留一张同源调试截图到 `DEBUG_DIR/expedition/`（`expedition_collect_cn.py:118-122,314-377`）。基础四资源读数为 0 记 `status="zero"` 不进 `rewards`（`expedition_collect_cn.py:287-295`）。
  - **三档**：实现 / 入口 / 实机 = 是 / 是 / 有（空栏墨水阈值属既有结算观察哨，测试 `test_special_column_with_content_is_unknown_not_empty` 区分「空栏 none」与「有内容认不出 unknown」）。
- **日服**：
  - 一轮没有结算且回本丸确认：同走公共循环 `collected == 0` → 「没有远征回来」→ `return True`。
  - 日服结算页本身字段不读：`rewards` 恒为字符串 `"unknown"`，因此**不区分「空奖励栏」和「有奖励但 OCR 未标定」**，`collect_journal.jsonl` 里也不会记奖励数量或空栏状态（`expedition_collect_jp.py:211-214,216-227`）。
  - **三档**：有实现 = 部分（「没有队伍回来」有；「结算屏空道具栏判空」无，恒 `unknown`）；入口已接 = 是（同上两部分各自对应入口）；已有实机记录 = 无（结算页词表待标定）。

#### 缺失测试（空奖励页）

- 日服缺少真实运行帧（非纯色 `Image.new` mock）的任务空页 `_claim_state` 回归测试：现有 `test_claim_button_uses_color_after_matching_shape` 用整张纯色图并 monkeypatch `_find_button`，没有验证 `_CLAIM_BOX` 固定坐标、`_tab_selected` 像素点 `(83, y-24)` 在真实空页布局上的稳定性。
- 日服「三 tab 全空（全 `inactive`）→ 完整 `claim_task_rewards_stream` 返回 `Verdict(True)` 且 `unconfirmed is False`」无测试；「日常或月常标签 OCR 偶发错字 → 抛 `SallyStop` → `run_script` 转 `FlowAborted`」无测试（`test_will_not_click_if_main_tasks_replace_activity_tab` 只测了活动标签返回 False 与点击前标签变化抛错，没测日常/月常标签文字不符时 `_task_reward_tab_present` 抛 `SallyStop`）。
- 日服结算屏空道具栏因未实现无测试；若后续补日服结算字段 OCR，需要补「空栏 vs 有栏认不出」的区分测试（对齐国服 `test_special_column_with_content_is_unknown_not_empty`）。

---

## 四、文档滞后与需要主线留意的静态发现（本单不改生产代码）

1. **日服收取不依赖「定时回本丸」或「绕远征勾动画」**：日服游戏会自动归来，收取适配层能直接接续屏幕上的结算/横幅，且导航回 `home` 途中由 `clear_return` 自动收掉（`jp_sally.py:193`、`expedition_collect_jp.py:321-339`）。面板虽有可选的「定时开游戏收远征」和 `on_return` 归来触发（`jp_daily_schedule.py`，默认均关），那是**到点/到归期主动跑一次收取**的调度功能，不是日服结算循环必须定时回本丸才能触发的前提。国服 `_collect_trigger_return_animation` 的「远征→本丸」绕场景逻辑不能套到日服头上。
2. **旧文档与当前代码脱节**：
   - `docs/dual-server-pipeline.md:137,139-144` 仍写「日服远征收取 v1 已落地（只收不派）」「面板脚本注册未接」「日服任务奖励画面适配未写」。实际上当前代码已有 `jp-expedition-collect` 脚本注册与原图核对再派、`jp-task-rewards` 脚本与 `JpTaskRewards` 画面适配、`clear_return` 导航接续与 `on_return` 排程。
   - `touken/flows/expedition_collect_jp.py:11` docstring 仍写「结算标题『遠征結果』与横幅『遠征』『帰』待日服归来实机标定」——本次静态核对没有找到推翻它的标定记录，因此按「待标定」如实采信；若主线后来已在实机标定过，需要同步更新该 docstring 与本文记录。
3. **续派判红口径不完全一致**：
   - 公共远征循环返回的是 `bool`（`True/False`，个别分支 `None`）而非 `Verdict`（`expedition_collect.py:20-168`），提交 `71151e6` 的说明也写明「老节点（远征流/日服侧）照旧词表兜底」。日课 `_daily_expedition_step` 会对未确认回本的 `⚠️` 话术判红，但独立 `expedition` 脚本与排班 `dispatch` 的外层 builder 丢弃该 `bool` 返回值；其中 `_build_expedition_manager` 在收菜未确认回本后仍继续走常用安排派遣循环（见「续派」节）。
   - `JpTaskRewards.run_script` 丢弃 `Verdict`、依赖 `record_event` 副作用置位的 `self.unconfirmed` 旗标判失败（`jp_task_rewards.py:196-208`）。功能上当前等价，但重构共用循环时容易踩坑。
4. **玩家手动领取后的判红差异**：国服「按钮 inactive / 无角标 / 数据无 status=2」都判绿跳过；日服没有前两条早退，按钮灰能判绿，但按钮模板或颜色一旦读不出（含空页布局差异）就判 `unconfirmed` 红，`status` 不会被当作「玩家已处理过」放行。

---

## 五、本次离线验证命令与结果

使用仓库 `.venv`，`tests/conftest.py` 已把 `MAAMARU_DATA_DIR` 指向系统临时目录下的 `maamaru-tests-isolation` 做全链路隔离（`tests/conftest.py:1-21`）。本次未开游戏、未访问用户数据目录、未使用外网。

```powershell
.venv\Scripts\python.exe -X utf8 -m pytest -q tests/test_expedition_collect.py tests/test_expedition_collect_jp.py tests/test_expedition_reconcile.py tests/test_expedition_receipts.py tests/test_game_facts_flows.py tests/test_jp_task_rewards.py tests/test_task_badge.py tests/test_task_rewards_split.py tests/test_mission_reward_precheck.py tests/test_flow_resource_changes.py tests/test_rewards_verdict.py tests/test_known_issue_recovery.py tests/test_jp_daily_schedule.py tests/test_jp_daily.py tests/test_jp_workflow.py tests/test_delegation.py tests/test_workflow.py tests/test_workflow_waits.py tests/test_scheduler_fsm.py tests/test_scheduler_coordination.py
# 结果：452 passed, 1 warning（StarletteDeprecationWarning）, 6 subtests passed

.venv\Scripts\python.exe -X utf8 -m pytest -q tests/test_chore_game_facts.py tests/test_daily_workflow.py tests/test_expedition_reconcile.py tests/test_jp_expedition.py
# 结果：127 passed, 1 warning, 4 subtests passed（其中 test_expedition_reconcile.py 与第一批有重叠）

.venv\Scripts\python.exe -X utf8 -m pytest -q tests/test_expedition.py tests/test_rewards_verdict.py
# 结果：48 passed
```
