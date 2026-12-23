# K7 · 远征派出与归来对账字段静态审计

> **主线进展（2026-12-23）**　下文保留审计时的复现结果。当前国服行为见 `tests/test_expedition_receipts.py`。附录脚本断言的是旧缺陷，不能用它验收新版。
>
> - 派遣成功后记录出发前核对到的队员、位置和各自气力。国服 B1 两种结算已与画面对照，1 对应成功，2 对应大成功，其余暂记未知。基础与季节奖励分列，合计只入账一次。
> - `touken.expedition_receipts.trip_samples` 按收取时间读取同步确认的收入，包括手动远征。只有派出记录、队伍、地图、逐位身份和时间都能对上，且气力齐全、成功档位明确，才标记可用于比较。收取距派出已够再跑一趟时保留收入，放弃气力配对。旧账不回填，日服未校准。
> - 新国服记录按每趟、每种资源核对同秒收入。画面与同步在 90 秒内唯一匹配时以同步为准。没有批量改写历史账本，也没有启用自动刷花或给出大成功概率。

核对基线：commit `832992edbb343f1002b198296787cff29adf5580`（行号以该版本为准；开工时另核对 K8 提交未改动本文涉及的代码文件）。

本报告只做离线静态核对与纯函数/临时目录验证：不开游戏、不连真实本丸、不读取个人配置/日志/库存/排班，不写用户数据目录。下文所有时间均为固定北京时间（UTC+8），刀剑实例编号（`serial_id`）、玩家账号编号均为虚构；示例中的 `sword_id` 仅用于走通名称目录查询。6 条时间线彼此独立，不共享同一个虚构账本状态。

## 0. 判定口径（先把问题里的词钉死）

- **实例 vs 品种**：`serial_id` 是具体某一振刀的实例编号（同名多振各不相同）；`sword_id` 是游戏刀种编号（品种），不能区分同名多振。六个位置指部队槽位 `"1"`～`"6"`，其中槽位 `"1"` 是队长。
- **气力**：代码字段名是 `fatigue`，合法范围 `0..100`（`touken/game_state.py:267-271` 越界或类型不对即判 `None`）。仓库内现有阈值口径：樱吹雪按 `fatigue >= 50`（`touken/expedition_planner.py:31,469`），`100` 为满值。
- **三种阵容严格分开**：
  - **派出时快照**：点击“远征开始”并确认出发（`confirmed_at` 前后、且游戏确认本次派遣成功）那一刻，该队六个位置各自的 `serial_id` 与 `fatigue`（以及每个 `fatigue` 自己的观察时间）。它的用途是回答“当时是哪些人、以什么气力出去的”。
  - **归来时阵容**：远征到期归来那一刻的队伍成员。游戏里队伍按时自动归来，玩家可能过很久才点结算；在“实际归来”与“点收取”之间，玩家可能已收菜、换成员或再派，所以**收取时看到的队伍/报文阵容不一定等于刚归来那一刻的阵容，更不等于派出时阵容**。
  - **当前阵容**：查询那一刻最近一次同步到的队伍名单（如 `recent_formation`、`team_snapshot`）。只代表现在或最近几分钟，**禁止用它倒填过去任何一趟远征**。
- **“能否记收入”**：能否把这一趟已确认的奖励（含小判金额，或证据充分的 0）作为这一趟的收入入账，且不与别的来源重复记。这里把“作为一笔远征收益流水记入账房”和“挂到具体某次出发班次上”分开说明：前者只要求回执/已确认流水本身可靠且不重复，后者还要求能和出发记录唯一配对。
- **“能否计入气力统计”**：主口径指能否作为一条“**出发时六位置实例及各自出发气力 → 本次结算结果**”的有效样本计入（例如按出发气力分组统计大成功率）。如果改指“统计远征前后气力变化量”，结论同样是不能（见 §3），因为现状既没有持久化的出发气力，也没有按实例持久化的归来气力。
- **结果字样与 HTTP 状态不要混淆**：`/conquest/complete` 响应里的 `status: 0`（`expedition_receipts.py:18`）是接口调用成功状态，**不是**远征的“成功/大成功/失败”。远征结果在代码里叫 `result`（`成功`/`大成功`/`失败`/`unknown`，`expedition_collect_cn.py:297-312`）。
- **不用小判反推结果**：`touken/data/expedition_maps.json` 的 `小判` 列不能当判定器——20 张图里有 12 张表列小判为 0（A1–A4、B3、B4、C1、C2、C4、D1、D3、E1），这些图无论何种结果小判都可能没有；同时回执 `rewards` 还合并了 `season_reward`（见 §2.7），有无小判与成功/大成功不是全图通用的一一对应关系。

---

## 1. 数据落点与写入链总览

四个工单点名位置，加上它们实际依赖的直接写入/读取方：

| 存储位置 | 物理路径与隔离粒度 | 写入符号 | 内容性质 |
| --- | --- | --- | --- |
| 派遣记录 JSON | `state/expeditions.json`（`STATUS_DIR` = `STATE_DIR` = `DATA_ROOT/state`，`touken/runtime_paths.py:92,102`；常量定义在 `touken/flows/expedition.py:48-49`） | `ExpeditionMixin._record_dispatch`（`expedition.py:501-510`） | **易失倒计时看板**：顶层 `{队号字符串: 单条记录}`，每队只留一行；新派遣直接覆盖旧值，收菜/对账时删除。写失败静默吞掉（`:65-71,502`）。 |
| 国服账房事件表 | `logs/telemetry.db` 的 `events` 表（`LOG_DIR` 下，默认库路径见 `TelemetryStore.__init__`，`touken/telemetry.py:178-180`；表结构 `:227-234`） | `record_event`（`:482-497`，写 `expedition.dispatched`、OCR 兜底 `expedition.settled` 与 OCR `resource.change`）；`write_ledger`（`youzu_log.py:1119-1195`）与 `write_receipts`（`sword_receipts.py:369-449`）直接 `INSERT/UPDATE` | 追加型历史事件表，列为 `id, ts, run_id, script, event_type, payload(JSON)`，**没有唯一约束**（`receipt_key` 去重全靠 `write_receipts` 应用层查重，不是数据库约束）。默认清理只删 `observations`，不删 `events`（`prune`，`telemetry.py:2089-2099`）。 |
| 刀剑与编队档案 | `state/youzu_sword_archive.json`（`archive_path`，`touken/game_sword_archive.py:24-30`） | `update_archive`（纯函数，`:143-235`）经 `sync_archive`（`:238-278`）落盘；由 `sync_receipts`（`sword_receipts.py:458-459`）调用 | **滚动覆盖的最新观察状态**：`swords` 按实例存属性，`formation` 按队存最新槽位与状态；不存任何历史班次序列，每次写前留一个 `.bak`。 |
| 账房聚合查询 | 读取上述 `telemetry.db` | `TelemetryStore.resource_ledger`（`telemetry.py:1295-1787`）、`run_summary`（`:1820-1937`）、`summary`（`:1991-2087`）、`recent_events`（`:1789-1818`） | 提供通用资源归因与 run 汇总，**没有远征队号/地图/班次维度的现成聚合**。 |

一次典型数据同步的写入链（`touken/record_sync.py:25-42` `consume_game_records`）：

1. `game_state.read_events`（`game_state.py:19-26`）拉取并解析客户端日志为内存 `events` 列表，用完即删临时文件。
2. `youzu_log.build_ledger` → `youzu_log.write_ledger`：写 `inventory.captured` 与 `resource.change`（含 `/conquest/complete` 的奖励流水）。
3. `sword_receipts.sync_receipts` → `write_receipts(build_receipts(events))`：写包括 `expedition.settled` 在内的各类收据事件；随后 `sync_archive` 更新编队与刀剑档案。

收菜流程另有视觉观察哨：`observe_expedition_settlement`（`expedition_collect_cn.py:75-135`）读结算屏 OCR；专用收菜循环 `collect_expedition_stream`（`expedition_collect.py:67-124`）在收菜循环内以 `record=False` 调用它，最后**有 JSON 回执就只认 JSON 回执，没有 JSON 回执才逐条走 `_record_visual_settlement` 视觉兜底**。扫地（`daily.py:936-938`，`via='popup_sweep'`）和导航开菜单被挡（`navigator.py:236-238,455-457`，`via='open_menu'`）则以默认 `record=True` 调用，看到就会先写 OCR 账。

---

## 2. 八项核对字段：在哪里、缺什么

### 2.1 同一服

- **国/日服之间：靠目录隔离，已经分开。**
  - 国服：`STATE_DIR/expeditions.json`、`LOG_DIR/telemetry.db`（`get_telemetry_store`，`telemetry.py:2109-2115`）。
  - 日服：`JP_DATA_DIR = DATA_ROOT/jp`（`runtime_paths.py:98-99`），对应 `jp/state/expeditions.json`（`jp_expedition.py:622`）、`jp/telemetry.db`（`get_jp_telemetry_store`，`telemetry.py:2118-2132`），以及日服视觉结算流水 `jp/collect_journal.jsonl`（该 JSONL 行里写了 `"server": "jp"`，`expedition_collect_jp.py:218`）。
- **同一服内区分具体区服（如国服不同小区）：四处存储里都没有。**
  - 原始同步事件的 `event['url']` 里有服务器子域名（例如测试样例的 `https://s39-ios-djlw.youzu.com/...`，`tests/test_youzu_log.py:326`；解析保留在 `youzu_log.py:97,118,125-126`），但落库时 `expeditions.json`、`expedition.dispatched`、JSON/OCR `expedition.settled`、`game_sword_archive` 全都**不保存 `url` 或服务器号**。
  - `expedition.settled`（JSON 与国服 OCR 两版）payload 均无 `server` 字段；只有日服 `collect_journal.jsonl` 有固定 `"server": "jp"`，它本身也不进 `jp/telemetry.db`。

**缺什么**：可持久化的区服标识（`server_id` 或归一后的服务器标识），不能只靠文件路径区分国服与“国服某小区”。同机切区服时，旧 `expeditions.json` 倒计时、档案 `formation` 和账房历史事件会串在一起。

### 2.2 同一本丸（账号/角色）

- **现有落库位置：没有。**
  - `youzu_sword_archive.json` 顶层只有 `schema, complete_at, swords, formation, origins, departures, updated_at`（`game_sword_archive.py:143-235`），没有账号或角色键；`expeditions.json`、`expedition.dispatched`、`expedition.settled` 也都没有。
  - 原始 `/login/start` 响应里有 `user_id`，项目里的 `daily_scope.day_key` 会读 `user_id, server_id, created_at` 加日界做哈希（`touken/daily_scope.py:11-20`）；但 `mark_receipts` 明确只标记日课类事件（`daily_scope.py:29-30`），**不含 `expedition.settled` 或 `expedition.dispatched`**，且 `day_key` 每天变化，不是稳定的本丸标识。
  - `youzu_log.build_snapshot` 注释明确写出为防盗号刻意不落姓名/服务器/user_id/user_code（`youzu_log.py:326-329`）。隐私规避方向是对的，补标识时应存非敏感哈希或内部账号键，而不是回存名字与 `user_code`。
  - `receipt_key` 的哈希输入是 `[ts, team, field]`（`expedition_receipts.py:39,45`），**不含本丸/区服身份**：不同本丸若出现同一秒、同队号、同 `field_id` 的回执会算出同一个键。`receipt_key` 字段名见下节。

**缺什么**：一个稳定的 `honmaru_id`（账号作用域标识，可由 `server_id + user_id` 做哈希得到，不落原始敏感组合）并写进三类记录和档案；档案在检测到本丸切换时不应把上一个本丸的 `swords/formation` 继续合并沿用。

### 2.3 队号

- `expeditions.json`：顶层键 `str(team_no)`（`"1"`～`"5"`），`expedition.py:505`。
- `expedition.dispatched`：payload `team_no`（国服 `expedition.py:512`，日服 `jp_expedition.py:635`）。
- JSON `expedition.settled`：payload `team_no`，取自 `body['party_no']` 并校验 `team in range(1, 6)`（`expedition_receipts.py:21-22,41`）。
- OCR `expedition.settled`：payload `team_no`，从结算屏「第X部队」ROI 读出，读不出为 `None`（`expedition_collect_cn.py:402-410`）。日服视觉版固定 `team_no=None`（`expedition_collect_jp.py:212`）。
- 编队档案：`formation.teams` 的键 `"1"`～`"5"`（`game_sword_archive.py:78-79`）。

**缺什么**：队号本身处处都有（国服数据路径），但它只是“第几部队”，不是“第几趟远征”。一个队号在一天内可以反复出征、归来、换成员；现在没有任何跨“出发 → 归来”的 `expedition_id` / 班次号把它们串起来。`team_no` 在 JSON 回执里稳定，在 OCR 兜底里可能为 `None`。

### 2.4 地图

代码里有四种地图表示，换算关系要分清：

- `era`（1–5，时代）+ `slot`（1–4，小图卡位）；
- `map_code`：如 `"A1"`、`"B1"`，字母 `A–E` 加卡位数字；
- `field_id`（sequential 连排整数 1–20）：`(era - 1) * 4 + slot`。注意 `/conquest/complete` 响应里另有 `body.conquest.field_id` 恒为 `21` 的粘性字段，**不能当目的地**；顶层 `body.field_id` 才是连排目的地（`youzu_log.py:690-710` 有实测注释）。`build_expedition_receipts` 用顶层 `field_id` 是对的，并把它限制在 `1..20`（`expedition_receipts.py:22,41-42`）。

各位置已有字段：

- `expeditions.json`（国服）：`map_code`、`map_name`、`era`、`slot`、`duration_min`（`expedition.py:505-508`）。两个细节：
  - `map_code` 来自模块级函数 `_map_meta(era, slot)`（`expedition.py:503` 直接调全局 `_map_meta`，没有走类上可被子类覆盖的 `self._map_meta`），查不到时可为 `None`；`map_name` 优先用传入名 `map_name or name`。
  - 若 `map_slot` 原本没传，`_expedition_safe_dispatch_stream` 已用 `self._map_slot(era, expect_name)` 反查得到 `selected_slot`（`:432-434`），所以正常脚本派遣 `slot` 一般有值；但如果 `slot` 为 `None`，`map_code` 就是 `None`（`expedition_state.py:91-93,106-110` 对此另有 `unknown_map_active` 降级处理）。
- `expeditions.json`（日服）：只有 `map_name, era, slot`，**没有 `map_code`，也没有 `duration_min`**（`jp_expedition.py:618-620`）。
- `expedition.dispatched`：国服有 `map_code, map_name, era, slot`（`expedition.py:512-514`），无 `field_id`/`duration_min`；日服有 `era, slot, map_name` 与 `proof`，**没有 `map_code`**（`jp_expedition.py:635-636`）。
- JSON `expedition.settled`：有 `era, slot, map_code`（由 `field_id` 反算，`:41-42`），**没有 `map_name`**（公共循环在回执分支里直接补 `map_name: None`，`expedition_collect.py:116`），也没有把原始整数 `field_id` 放进 payload（可用 `(era-1)*4+slot` 还原）。
- OCR `expedition.settled`：有 `era, slot, map_name, header`，都可能为 `None`；图名可尝试反查 `era/slot`（`_lookup_map_by_name`，`expedition_collect_cn.py:394-455`），反查不到就是 `None`。日服视觉版全部 `None`（`expedition_collect_jp.py:212`）。
- 编队档案：`formation` 里只有队状态和槽位，不存地图（玩家回家待命后本来就不该有目的地地图）。

### 2.5 派出时间

- `expeditions.json`：`dispatched_at` 字符串 `"YYYY-MM-DD HH:MM:SS"`，由本地 `time.strftime("%Y-%m-%d %H:%M:%S")` 生成（`expedition.py:508`、日服 `jp_expedition.py:619`），精度到秒、不带时区。
  - 解析时有两套口径：`expedition_state._parse_dispatched_at` 用 `time.mktime`（按操作系统本地时区，`expedition_state.py:31-38`）；而 `_forget_collected_records` 调 `_event_epoch({"ts": stamp})`，后者对字符串时间**固定按 UTC+8 解释**（`expedition_collect_cn.py:525`，`youzu_log.py:748-752`）。操作系统不在东八区时两处会算出不同的 epoch。
- `expedition.dispatched` 事件：payload 里**没有 `dispatched_at`**。事件行 `ts` 是 `TelemetryStore.record_event` 写库时的 `time.time()`（`telemetry.py:491`），`run_id` 来自环境变量 `MAAMARU_RUN_ID`（`:415-417,488`）。
  - 真正点击二次确认的时刻 `confirmed_at = int(time.time())` 在 `expedition.py:426` 算出来了，只用于过滤 `expedition_started` 的证明事件（`:434`），**没有写进 `_record_dispatch` 的参数或事件**。写库 `ts` 通常比确认时刻晚数秒到十几秒（中间隔着结果确认轮询）。
- JSON `expedition.settled`：事件顶层 `ts` 是 `receipts` 返回里的 `ts` 字段（`expedition_receipts.py:40`），来自 `_event_epoch`——优先响应体 `now_time`（服务器时间戳），缺失才退用日志行时间按 UTC+8 解释（`youzu_log.py:741-755`）。这是**领取/完成响应时间**，不是派出时间；payload 里也没有 `dispatched_at` 或预计归来时间。
  - 原始 `party` 块里存在 `finished_at` 字段（`panel/expedition_observation.py:70-72` 在用，`/login/start`、`/home/situation` 等队伍块均可见），但本报告未在离线静态材料里确认 `/conquest/start` 响应 `summary` 每行除 `party_no/field_id` 外完整字段清单，故 `finished_at` 是否可直接当出发对账锚点列为待样本核对项（见 §7）。

### 2.6 六个位置的实例与气力

**一句话结论：出发时刻的“六位置 serial_id + 各自 fatigue”在任何持久化位置都没有存；临时内存里明明算得出来，但用完就丢了。**

| 位置 | 实例（`serial_id`） | 气力（`fatigue`） | 说明 |
| --- | --- | --- | --- |
| `expeditions.json` | 无 | 无 | 只有地图、时长、`dispatched_at`（`expedition.py:505-509`）。 |
| `expedition.dispatched` | 无 | 无 | 只有队号与地图字段（`expedition.py:512-514`）。 |
| 派遣过程中的内存 | **能取到，但没存** | **能取到（带字段级观察时间），但没存** | 第 6 步验伤 `_dispatch_injury_report` 拉了 `read_events` 放进局部 `cache`（`expedition.py:376,488-491`），只返回最高伤势与人话明细，随后 `cache` 丢弃；第 9 步 `_dispatch_game_result` 又单独拉一次 `read_events` 只查 `expedition_started`（`:434,463-471`）。这两处都没有提取六人槽位和气力。 |
| JSON `expedition.settled` | 只存 `captain` 一个（`{serial_id, sword_id, name}`，或 `None`） | 无 | `expedition_receipts.py:24-34` 只读 `party[team].slot['1']` 的 `serial_id`，再去 `body.sword` 查 `sword_id` 和名字；查不到名字以「刀帐」开头时连 `captain` 都置 `None`（实测见 §5）。槽位 2–6 的 `serial_id` 被直接丢掉。 |
| OCR `expedition.settled` | 无 | 无 | 只有画面文字与资源金额，不识别刀。 |
| 档案 `formation.teams[team]` | 有 `slots: {"1": serial_or_None, ..., "6": ...}` | 不在 `formation` 里 | `game_sword_archive.py:83-91,105-114`；`recent_formation` 输出为 `"youzu:{serial}"` 形式（`:133`）。只代表最近一次同步到的槽位绑定，且是滚动覆盖。 |
| 档案 `swords[serial]` | 键名即 `serial_id`（同时行内有 `sword_id`） | 有 `fatigue` 字段（`:16,308`），**但远征结算后不更新它** | `update_archive` 对 `swords` 的写入只覆盖三类：全量 `/party/list` 与 `/equip/removetype`（`:206-220`）、`/sally` 的 `sword_all`、战斗 `/battle/battle`、`/battle/alloutbattle` 的结算槽位行（`:221-230`）。`/conquest/complete` 虽然在 `_update_formation` 端点表里更新了 `slots`（`:73-75`），却**不在 `:221-230` 更新 `swords` 的分支里**——哪怕它的 `sword` 块带了新 `fatigue` 也不进档案（已实测验证，见 §5）。此外这里每行只有一个行级 `observed_at`（`:212,234` 部分更新也会把它刷新到本次 ts），不能当作 `fatigue` 字段单独的观察时间。 |

**可复用的现成读取能力（不必发明新解析器）**：`game_state.sword_facts(events)`（`game_state.py:93-202`）对任何端点返回里的 `body.sword` 都逐字段更新 `swords` 并记录 `field_times[serial]['fatigue']`；`game_state.team_snapshot(events, team_no, now=...)`（`:232-295`）输出每个成员的 `slot, serial_id, fatigue, fatigue_observed_at`，且检查 `fatigue` 在 `0..100`、槽位绑定时间与字段观察时间都在 `FACT_MAX_AGE=600` 秒内且不早于最近一次战斗（`current(field)`，`:254-271`）。临时目录实测确认：调用它能一次拿到 6 个 `TeamMemberSnapshot`，其中读不出或越界的气力自动变成 `None` 而成员位置保留。缺的只是**在出发那一刻把这份快照持久化下来**。

### 2.7 结算结果（成功 / 大成功 / 失败）与结果数据在哪

- **JSON `expedition.settled`：payload 里根本没有 `result` 字段。**（`expedition_receipts.py:40-46`；`docs/telemetry-data.md:157-163` 文档里贴的带 `result` 的示例是 OCR 契约，单看文档容易误以为回执也带 `result`。）
  - 原始响应里有 `success` 字段（真实日志测试样例为 `success: 2`，见 `tests/test_youzu_log.py:335,386,516`），也有 `result` 子对象（测试样例里是 `{"user_exp": ..., "exp": ..., "level": ...}`，`tests/test_youzu_log.py:517`，装的是经验而非胜负字样）。
  - **`success` 枚举值（如 `1`/`2`/`3` 分别对应什么）在当前代码里没有任何映射或校准说明，本报告不猜它的含义**；`build_expedition_receipts` 也完全没有读它。
- **OCR `expedition.settled`：有 `result`**（`成功`/`大成功`/`失败`/`unknown`，`expedition_collect_cn.py:297-312`），配套 `rewards_status`（逐资源 `ok/zero/unknown`）和 `special_status`（`none/ok/unknown`）。日服视觉版 v1 固定 `result='unknown'`（`expedition_collect_jp.py:213`）。
- **为什么实际跑下来经常连 OCR 的 `result` 也查不到——JSON 优先仲裁把它丢掉了：**
  1. `collect_expedition_stream` 主循环读屏时传 `record=False`（`expedition_collect.py:68-69`），本身不写 OCR 事件；当结束后拉到 JSON 回执（`receipts` 非空），直接走 `:114-121` 用回执 payload 替换 `settlements`（还补 `map_name: None`），**屏幕读到的 `result` 只留在本轮内存 `obs` 里，循环结束即丢弃**。
  2. 非收菜主路径（`popup_sweep`/`open_menu`）调用 `_record_visual_settlement` 时，只要 `_settlement_receipt_for(obs)` 在 10 分钟内找到同队（及可读出的 era/slot）的新鲜回执，就只 `_log_settlement_corroboration` 打一行核对日志（`expedition_collect_cn.py:143-145,206-227`），**不写库**，`result` 同样不落盘。
  3. 唯一能把 OCR `result` 留在账房里的情况是：OCR 行**先于** JSON 回执第一次写入账房，且满足 `write_receipts.matches`（±90 秒内、同队、同非空 `era/slot`、原行无 `receipt_key` 且 `script` 不在 `manual/youzu_log`，`sword_receipts.py:394-407`）——此时 `write_receipts` 把 JSON 回执覆盖到这一行，并把旧 OCR payload 塞进 `ocr_evidence`（`:436`），`ocr_evidence.result` 由此保留。

**缺什么**：可靠、结构化且能随回执持久保存的远征结果（`成功/大成功/失败`），或者明确校准后的原始 `success` 枚举映射。现状下**大成功率统计只有部分纯 OCR 记录（或成功合并进 `ocr_evidence` 的少数记录）有 `result` 可用；占主导的 JSON 回执无法直接进大成功率分子/分母**。

### 2.8 小判实收

小判在代码里有两条互不相等的路径，必须分清：

1. **显式奖励清单（收据口径）**
   - `_payload_resource_rewards`（`youzu_log.py:808-838`）只解码已校准项：`item_type=="4"` → 小判；`"5"` → 木炭/玉钢/冷却材/砥石（按 `item_id` 1..5 映射，其中 `"1"` 是委托符）；`"1"` 且 `item_id=="8"` → 加速符。只把 `amount > 0` 的项放进 `rewards`（`:836`），查找的列表是 `reward`、`item` 和 `result.reward`（`:814-817`）。道具类奖励如「小判箱·小/中/大」是道具 ID（`13/14/15`，`youzu_log.py:571`），不在上述 `item_type=4` 小判里，不会被算成小判实收。
   - `build_expedition_receipts` 在 `rewards` 之上**又合并了 `season_reward`**（`expedition_receipts.py:35-38`），所以 `rewards['小判']` 可能包含季节奖励小判，不再只是常规远征奖励小判。
   - `rewards_status` 被写死成字符串 `'confirmed'`（`:43`）。实测把输入响应里的 `reward` 整个删掉后，产出的依然是 `rewards={}`、`rewards_status='confirmed'`。因此**现有持久字段无法区分“奖励列表确实返回且确认无小判（小判=0）”与“响应没带奖励列表/格式未识别（小判未知）”**。
   - 回执 `payload.rewards['小判']` 目前没有进 `run_summary` 的小判汇总，也不是 `koban_outlook.today_income` 的数据源。

2. **资源流水 `resource.change`（账房总账与今日小判提示口径）**
   - `youzu_log.build_ledger`（`:921,946-954`）对显式奖励清单逐正金额项产出 `change`：`attribution='confirmed'`、`evidence='client_reward_list'`、`source_endpoint='/conquest/complete'`，`via` 标签带细分中文（如 `"远征完成·二队·B1 公武合体运动"`，`:735`）。**注意它只对 `body` 调 `_payload_resource_rewards(payload)`，不包含 `season_reward`**（`season_reward` 合并只发生在 `expedition_receipts.py`）。所以回执 `rewards` 的小判合计与账房 `/conquest/complete` 小判流水在带 `season_reward` 时会不一致（实测见 §5）。
   - `write_ledger`（`:1158-1179`）把它写进 `events`：`script='youzu_log'`、事件 `ts` 为响应数据时间（`_event_epoch`），payload 字段为 `resource, delta, before, after, source='youzu_log.conquest/complete', candidate_endpoints, note, attribution, evidence`——**没有 `team_no`、`map_code`、`era/slot`、`receipt_key`**（`before/after` 在缺余额读数时为 `null`）。要把这笔 `resource.change` 对回某条回执，目前只能靠 `ts` 与回执 `ts` 相同去凑，没有显式外键。
   - 小判为 0 时没有任何 `resource.change` 行产生（`amount > 0` 过滤），这是账本正确行为，但也意味着“查不到小判流水”本身不能证明“这趟确认了 0 小判”（也可能是那笔流水被漏写或没同步）。
   - 面板“今日远征已确认收入 X 小判”来自 `koban_outlook.today_income`（`panel/koban_outlook.py:90-112`）：只累加 `script='youzu_log'`、`source='youzu_log.conquest/complete'`、`resource='小判'`、`attribution='confirmed'` 的正整数 `delta`，**不读 `expedition.settled.rewards`，也不加 OCR 的 `resource.change`**。

3. **OCR 视觉兜底流水**
   - 无 JSON 回执时 `_record_visual_settlement` 写 `expedition.settled` 与 `resource.change`，`source='expedition.settlement'`，`script` 为当前脚本名（不是 `youzu_log`），事件 `ts` 是屏幕观察写库时刻 `time.time()`（`expedition_collect_cn.py:147-168`，`telemetry.py:491`）。
   - 小判只能从 `special_rewards`（获得道具栏）进账，证据为 `settlement_special_ocr`（`:160-168`）；而道具图标模板按现有文档注明“待真机道具栏取帧后校准”，未配置时该栏只能判 `none` 或 `unknown`（`docs/telemetry-data.md:173-174`）。`special_status='unknown'` 时不会写小判 `resource.change`（这是正确的宁缺不猜行为）。
   - 这类 OCR 小判流水**不在 `today_income` 统计内**。同时 `resource_ledger` 做“游戏原文流水与脚本流水合并去重”时（`telemetry.py:1487-1526`）只认余额 `before/after` 全等且 30 秒内，或同来源前缀且 5 秒内同金额；视觉流水常缺 `before/after`，一旦屏幕观察比服务器 `now_time` 晚 5 秒以上，就会与游戏 `resource.change` **并存并重复计入 `resource_ledger` 归因**（已用临时库复现，200 小判被算成 400，见 §5）。

---

## 3. 三种阵容的来源对照与“为什么不能倒填”

| 对比项 | 派出时快照（出发那一刻） | 归来时阵容（实际归来那一刻） | 当前阵容（查询现在） |
| --- | --- | --- | --- |
| 应有内容 | 6 个位置 → `serial_id` + 出发 `fatigue`（含 `fatigue_observed_at`） | 6 个位置 → `serial_id`（+ 归来时气力，若需要变化量） | 6 个位置 → 当前 `serial_id` 与当前 `fatigue` |
| 现有持久化位置 | **无**（`expeditions.json`、`expedition.dispatched` 均无） | **无完整专属快照**。`expedition.settled` 只留 `captain`；档案 `formation` 在 `/conquest/complete` 时被更新（`game_sword_archive.py:73-75`），但那是**该次响应里的名单覆盖到最新状态**，且如果延迟收取、或响应后玩家又换队，它就混入了后续观察 | `recent_formation(store, now)`（`game_sword_archive.py:117-140`）；`candidate_pool`（`:281-330` 给按 serial 的 fatigue，但只有行级 `observed_at`）；`game_state.team_snapshot(events, team_no, now=...)`（临时内存，最严格的新鲜度） |
| 时间字段可靠性 | `expeditions.json.dispatched_at` 是秒级字符串且本地时区解释不一；事件行 `ts` 是写库时刻 | `formation.slots_at` 是队级最后更新时间；一次只含部分槽位的更新也会把整个队的 `slots_at` 推新（`:109-111`），掩盖其余槽位的旧观察时间 | `recent_formation` 检查整档 `observed_at` 在 600 秒内（`FACT_MAX_AGE`），`home` 还额外要求 `status_at` 在 600 秒内（`:123,135`）；`team_snapshot` 另查每个槽位与每个字段自己的时间 |

**为什么不能拿归来/当前阵容倒填过去**（对应工单禁令）：

- 玩家手动收菜后随手换队员、补花（刷花），`formation.slots` 与 `swords[serial].fatigue` 随即反映新状态，而过去那一趟派遣的人员和气力已经不可逆地丢了。`expeditions.json` 只记队号，不记队里是谁，无法发现“队号还是 2 队，但里面换人了”。
- 即使人员没换，气力在远征往返与期间待机中也会变化（具体增减规则与适用服以 K6 核实的资料为准；`docs/strategy/flower-control.md` 记录的是日服 wiki 口径，其中写远征归来有气力扣减、本丸待机有自然恢复上限）。既然中途会变，**就不能用归来或当前 `fatigue` 反推出发 `fatigue`**。
- 即使归来时刻结算报文 `party`/`sword` 里带有全部成员（甚至带有当时的 `fatigue`），那也只是**归来时快照**：如果玩家手动换阵发生在归来之后、收取之前，或者我们要解释“为什么这趟大成功”而结果取决于**出发时**气力（K6 命题），归来值依然替代不了出发快照。

---

## 4. 现有去重、配对与销账机制（判断重复/连跑问题的依据）

1. **`receipt_key` 规则**
   - JSON 回执：`sha256(json.dumps([ts, team, field], separators=(',', ':')))`（`expedition_receipts.py:39,45`），其中 `ts` 是响应 `_event_epoch`、`team` 是 `party_no` 整数、`field` 是顶层 `field_id` 整数。
   - 通用 `_receipt_key`（`sword_receipts.py:44-47`）是另一套算法（哈希 `[ts, endpoint, _receipt_identity(...)]`）；`write_receipts` 在 `:390-392` 也拿它补算既有行的哈希放进 `keys`，但 **expedition 的主去重键靠第 389 行收集的原始 `payload['receipt_key']` 生效**，既有行只要存了原 `receipt_key` 就能被挡住。
   - `build_expedition_receipts` 自己**不在返回列表内去重**（输入两条一样的事件会产出两条同 `receipt_key` 的 dict）；去重靠下游 `filter_settlements`（`game_state.py:314-323`，按 `exclude` 和当批 `seen`，并过滤 `ts < after`）和 `write_receipts`（`sword_receipts.py:389,430-431,448`）。`write_receipts` 有 `BEGIN IMMEDIATE` 事务保护，实测同批重复与跨次重复都只落一行（见 §5）。

2. **`write_receipts` 对 OCR 行的合并窗口与顺序缺陷**
   - 合并条件（`:394-407`）：原行 `script` 不在 `('manual', 'youzu_log')`、无 `receipt_key`、`|receipt.ts - row.ts| <= 90`、`team_no/era/slot` 三项完全相等（所以 OCR 的 `era=None` 或 `slot=None` 永远配不上非 None 回执）。
   - 顺序致命点：循环里 `if p["receipt_key"] in keys: continue`（`:430-431`）排在找候选 `matches`（`:432`）**前面**。一旦 JSON 回执先落库，它的 `receipt_key` 已在 `keys` 中，后续新出现的同趟 OCR 行**永远不会再被合并**，只能另起一行 INSERT（`:443-446`）。结果是一趟远征在 `events` 里长期并存两条 `expedition.settled`（一条有回执无 `result`，一条有 `result` 无 `receipt_key`）。
   - 时间窗口也不一致：`_settlement_receipt_for` 允许 10 分钟（`0 <= now - receipt["ts"] <= 600`，`expedition_collect_cn.py:200`），而 `write_receipts` 事后合并只认 `±90` 秒。

3. **`link_execution` 的 `run_id` 是“谁收的菜”，不是“谁派的班”**
   - `link_execution`（`expedition_receipts.py:50-67`）把当前进程环境变量里的 `run_id` 和 `script` 写到匹配回执上（首次认领后，别的 `run_id` 再调不会覆盖，测试 `test_expedition_receipts.py:8-24` 已验证）。
   - 如果一次收取同时收了两队（或一次同步拉到了多趟历史未落库回执），这些回执会被打上**同一个收菜 `run_id`**；反过来玩家手动收菜再由后台同步落库时，`run_id` 为 `NULL`（`write_receipts` INSERT 语句 `:443-445` 写死 `NULL`）。所以 `run_id` 只能表示收菜执行上下文，不能拿来当“第几趟派出”的主键。

4. **`write_ledger` 的 `last_ts` 水位不是按事件去重**
   - 状态存 `STATE_DIR/youzu_ledger_state.json` 的 `last_ts`，写入条件是 `ts > last_ts`（`youzu_log.py:1130-1136,1158-1161`），写完把 `max_ts` 写回状态文件（`:1190-1193`）。正常重复拉同一批历史日志时不会重记（实测通过）。
   - 两个边界缺陷：
     - **同秒漏写**：若第一趟结算在 `ts=T` 写入后 `last_ts=T`，之后又一次同步里出现另一趟真实结算 `now_time` 也恰为 `T`（不同队同秒领取），第二次写入会因 `ts <= last_ts` 把它的所有 `resource.change` 全部跳过（临时库实测：第二次 `changes_written=0`，见 §5）。由于原始日志每次全量解析、`build_ledger` 每次从空的 `last_known` 重算，跨批次同秒事件落库时就可能撞上。
     - **状态文件丢失而账房库还在**：若 `youzu_ledger_state.json` 被删或换数据目录但复用了旧 `telemetry.db`，`last_ts` 归零，会把旧日志里的 `resource.change` 重新插入一遍（`events` 表无唯一约束兜底）。`resource.change` 里同样没有 `receipt_key`。

5. **收菜基线与指纹去重的范围**
   - `collect_expedition_stream` 开头先调 `baseline = self._collection_facts(0)`，把所有当前能读到的历史回执 `receipt_key` 放进 `excluded`，并记 `started_at = int(time.time())`（`expedition_collect.py:44-46`）。而 `_collection_facts` 内部每次都会调 `consume_game_records`（`expedition_collect_cn.py:495-501`），所以**第一次 baseline 调用本身就会把当时日志里已有的历史回执落进账房**（它们因此被排除出本轮“新收”计数，但已经持久保存了——这对收入总账是好事）。
   - 循环结束后取 `receipts = self._collection_facts(started_at, excluded)`：`after=started_at` 用的是本机 `time.time()`，回执 `ts` 优先用服务器 `now_time`。若本机时钟比服务器时钟快（例如快 10 秒），一趟在收菜期间真实发生的结算可能因 `receipt['ts'] < started_at` 被 `filter_settlements` 滤掉，于是本轮显示“没收到新回执”，退回视觉兜底再记一遍。
   - 像素指纹 `seen` 只在一次观察调用链内传递（`expedition_collect_cn.py:109-113`；`docs/telemetry-data.md:179-182` 也写明“指纹列表按观察轮次持有，不跨轮复用”）。扫地每次新建 `settle_seen`，导航救援甚至每次新建局部 `rescue_seen = []`（`navigator.py:454-456`），跨轮看到同一张未翻页结算屏会再记一次 OCR 账。
   - `write_receipts` 的 `resource.change` 与 `expedition.settled` 各写各的，互无外键；`_record_visual_settlement` 一次写 1 条 `expedition.settled` + N 条 `resource.change`，若进程中途异常退出，理论上也可能出现只有 `settled` 或只有部分 `resource.change` 的半截记录（无事务包裹，见 `expedition_collect_cn.py:149-168` 逐条 `record_event` 各自 commit）。

6. **`expeditions.json` 与辅助显示文件的清理/覆盖**
   - 新派遣 `_record_dispatch` 直接覆盖 `rec[str(team_no)]`（`expedition.py:505`），前一趟若还没销账就被覆盖消失。
   - 销账三条路：
     - 视觉兜底 `_record_visual_settlement` 无条件按 `team_no` pop（`expedition_collect_cn.py:169-176`）；
     - JSON 回执 `_forget_collected_records` 只在该回执 `ts > record.dispatched_at` 时 pop（`:517-527`），但只凭队号和时间判断，没有核对回执 `map_code` 与 `record.map_code` 是否一致；
     - `reconcile_records_with_game` 只在游戏报 `status=1`（待命）时删记录（`expedition_state.py:128-134`）——如果玩家手动改派去另一张图（部队仍在外、状态非待命），旧派遣记录不会被对账删掉，直到过期或下次脚本收菜。
   - 另有面板展示层辅助证据 `state/youzu_expedition_observations.json`（`panel/expedition_observation.py:12,32-79`）：每队只存最新一条 `{observed_at, kind: standby|collected, map_code}`，`visible_records`（`:82-100`）用它决定**是否在看板上显示**倒计时记录，不改原 `expeditions.json`，也不进账房，不能当历史结算明细用。

7. **`telemetry.py` 汇总接口的边界**
   - `run_summary` 的 `loop_events` 类型集合（`telemetry.py:1834-1838`）不含任何 `expedition.*`，所以远征 run 的 `loops` 为 0，也不会生成 `loop_records`；只有 `attributed_resource_delta`（`:1858-1867`）把该 `run_id` 下所有 `resource.change` 加总，而 JSON 回执的 `resource.change` 是 `run_id=NULL` 由 `write_ledger` 写入的（`youzu_log.py:1176-1178`），**通常不会算进派遣 run 的 `attributed_resource_delta`**（收菜 run 若范围内有 `link_execution` 也不会给 `resource.change` 补 `run_id`——`link_execution` 只更新 `expedition.settled` 行，见 `expedition_receipts.py:59-66`）。
   - `resource_ledger` 产出的是按资源汇总的 `per_resource`、`daily_series` 和逐条 `attributions`（`telemetry.py:1724-1787`），归因条目里没有结构化的 `team_no/map_code/expedition_id`（只有 `event_id` 可回查原始行）。

---

## 5. 离线最小复现与实测结果（纯函数 + 临时目录，虚构编号与固定时间）

以下验证全部在本地临时目录执行（执行前把 `MAAMARU_DATA_DIR` 指向临时目录、禁写字节码缓存），未开游戏、未连 ADB、未读真实用户目录；测试结束连接关闭、临时目录已删除。

### 5.1 最小复现 A：回执字段缺失、`season_reward` 混算与档案不更新结算气力

输入（虚构实例 `910001`，固定时间 `2027-02-10 09:05:00` UTC+8，`now_time` 同此）：
- `/conquest/complete` 成功响应，`party_no="2"`，`field_id="1"`，`success=2`，`party` 只给 1 号槽，`sword` 给 `fatigue=88`，`reward` 为木炭 15 + 玉钢 22，`season_reward` 为小判 50。

调用与结果：
1. `build_expedition_receipts`（`touken/expedition_receipts.py`）：
   - payload 键只有 `['captain', 'endpoint', 'era', 'evidence_source', 'map_code', 'receipt_key', 'rewards', 'rewards_status', 'slot', 'team_no']`。
   - 期望（若回执要支持结果与出发对账）：应有明确 `result` 和 6 位置信息。实际：**无 `result` 键**，`rewards={'木炭': 15, '玉钢': 22, '小判': 50}`（`season_reward` 的小判被混进 `rewards`），`rewards_status='confirmed'`。
   - 当 `sword_id=9001`（不在目录里的虚构刀种号）时 `captain=None`；换成目录内编号 `sword_id=149` 后 `captain={'serial_id': 910001, 'sword_id': 149, ...}`。说明 `serial_id` 有但刀种号解析不出时回执会丢掉队长实例——**队长实例存在与否依赖名称查询成功**，这对统计也是个脆弱点。
   - 把输入 `reward` 与 `season_reward` 整个删掉：输出仍是 `rewards={}`、`rewards_status='confirmed'`。期望能区分“确认无奖励/无小判”与“奖励列表缺失”；实际无法区分。
2. `youzu_log.build_ledger`（同输入）：
   - 产出 `木炭+15`、`玉钢+22`（以及刀剑经验 change）的 `/conquest/complete` 流水，**不含 `season_reward` 的小判 50**。
   - 期望：同一趟远征在回执展示与账房流水里的小判口径一致或字段分开标注。实际：回执算 50 小判、账房 `resource.change` 不算这 50，两边金额不同且无字段标明差额来自季节奖励。
3. `game_sword_archive.update_archive([complete], previous)`：
   - `previous` 中实例 `910001` 原 `fatigue=100`，`formation.teams['2'].slots['1']` 原为 `910011`。
   - 实际：更新后 `formation.teams['2'].slots['1']` 变为 `910001`、`slots_at` 变为结算时间（**队槽位被覆盖**），但 `swords['910001']['fatigue']` 仍是 **100**（尽管响应 `sword` 块里给了 `88`）。
   - 影响：档案里的 `fatigue` 既可能是远征前的旧值，又被 `slots` 让人误以为和最新队伍是同一时刻的完整状态；拿档案推断归来或出发气力不可靠。

### 5.2 最小复现 B：JSON 回执先落库、OCR 后落库导致重复计数（含 `resource_ledger` 翻倍）

场景固定时间：结算服务器时间 `t_settle = 1802239500`（`2027-02-10 14:05:00` UTC+8），队 1 去 B1（`field_id=5`），回执 `reward` 给小判 200。

步骤（全部针对临时 `TelemetryStore`）：
1. `write_ledger` 写入账本 `resource.change`（小判 +200，`source='youzu_log.conquest/complete'`，`ts=1802239500`），`write_receipts` 写入 JSON `expedition.settled`（含 `receipt_key`）。
2. 20 秒后（`t_settle + 20`，新一轮观察 `seen` 为空，模拟扫地/导航新轮看到同一张屏）按现有 OCR 兜底格式插入 `script='expedition'` 的 `expedition.settled`（同 `team_no=1, era=2, slot=1`，`result='大成功'`）和一条 `resource.change`（`小判 delta=200, source='expedition.settlement'`）。
3. 再跑一次 `write_receipts(store, [receipt])` 尝试对账。

实测结果：
- `expedition.settled` 行数 = **2**（回执那行没有被更新或删掉，OCR 行也没被合并进去）。
- `store.resource_ledger(t_settle-60, t_settle+300)` 返回的小判 `attributions` 有两条：`(200, 'expedition.youzu_log.conquest/complete', 'youzu_log')` 和 `(200, 'expedition.settlement', 'expedition')`，小判 `attributed` 合计 = **400**。
- 期望：同一趟 200 小判只计一次收入，`expedition.settled` 一趟一行。实际：重复落账且 `resource_ledger` 归因合计翻倍（两条时间差 20 秒、又都没有可用 `before/after` 余额对，走不进 `telemetry.py:1511-1512` 的合并条件）。
- 影响面说明：`koban_outlook.today_income` 因为只筛 `script='youzu_log'` 且 `source='youzu_log.conquest/complete'`，**不会**被这类 OCR 行重复加钱；但直接消费 `expedition.settled` 事件数、或消费 `resource_ledger` 小判归因的统计会被重复计入。
- 反向时序（OCR 在 14:05:10 先写且 `team_no/era/slot` 齐全，JSON 回执 14:05:20 首次写）：`write_receipts` 返回 `reconciled: 1`，表里只有 1 行且 `ocr_evidence` 保留了 OCR 内容（对应测试 `test_expedition_receipts.py:58-70` 也覆盖此路径）。所以重复与否取决于谁先写、字段是否非空且齐全，行为不稳定。

### 5.3 最小复现 C：`write_ledger` 同秒水位漏写与去重正常路径

同一临时库、同一 `state_path`：
1. 写入第一笔 `ts=T` 的 `/conquest/complete`（队 2、小判 200 等），`changes_written=2`（木炭 + 小判）；紧接着重复写同一批，第二次 `changes_written=0`（**重复写防护正常**）。
2. 随后写入另一笔**不同队（队 3）但 `now_time` 同为 `T`** 的 `/conquest/complete`（小判 300）：实测返回 **`changes_written=0`**，库内没有出现这 300 小判流水。
- 期望：另一趟独立结算的收入不被漏记。实际：因 `ts <= last_ts` 被整批跳过。影响：两队同秒结算（或多条日志行时间戳精度只到秒且同秒产生不同响应）跨批次写入时会丢一笔确认收入。

### 5.4 最小复现 D：出发时 `team_snapshot` 能提供什么

固定 `now=2027-02-10 07:59:55`（`1802217595`），一条 10 秒前（`07:59:50`）的 `/party/list` 响应：队 3 六个槽位为 `920001..920006`，`fatigue` 分别给 `96, 97, 98, 99, 100, 101`（第 6 个故意越界）：
- 实测 `team_snapshot(...).members` 返回 6 个成员，前 5 个 `fatigue` 为 `96..100` 且 `fatigue_observed_at` 均为该响应时间，`serial_id` 与位置一一对应；第 6 个因 `101 > 100` 返回 `fatigue=None, fatigue_observed_at=None`。
- 结论：**六位置实例与逐位置气力、字段级观察时间的提取器现成就有**，缺出发样本纯粹是“没在出发链路上调用并持久化”。

---

## 6. 六条虚构时间线验收

统一设定：
- 以下 6 条全部发生在虚构本丸（若未特别说明为国服某一本丸），日期均为 **2027-02-10**，时间均为 UTC+8；给出 epoch 秒便于核对代码里的比较关系。
- 判断分「按**当前落库字段**能否做到」回答（若补记 §8 字段后结论会变，在原因里顺带指出）。除特别说明外，小判金额来自 `/conquest/complete` 的 `item_type="4"` 奖励项（已校准口径），`sword_id` 用目录可查编号以保证队长查询不受干扰。
- 每条除工单要求的「能否记收入、能否计入气力统计」外，附一句**能否用于统计大成功率**（呼应分工表 K7 标题）。

### 汇总表

| # | 场景 | 能否记收入 | 能否计入气力统计 | 能否统计大成功率（附带） |
| --- | --- | --- | --- | --- |
| 1 | 正常往返（队 2 去 A1） | **基础资源能记；小判 0 仅凭现有落库字段不能严格确认**（原始 `reward` 列表完整确认无小判时可记 0） | **不能** | **不能**（JSON 回执无 `result`） |
| 2 | 同队同图连跑（队 2 连跑两趟 B1，一趟 200 小判、一趟无小判） | **能按两笔回执各记一次**；但挂到对应出发班次容易配错，`today_income` 能正确加总小判 200 | **不能**（两趟都没有出发快照，且两趟气力不同） | **不能**（两趟均无持久化 `result`，也不能用 200/0 小判互推） |
| 3 | 手动改派（队 3 先脚本派 B1，玩家手动收后改派 B2） | **只按 JSON 回执记远征流水能记两笔**；无法把手动 B2 那笔挂到脚本出发班次（若只统计脚本班次则 B2 无出发凭据） | **不能**（B2 连 `expedition.dispatched` 都没有；B1 也无出发六人快照） | **不能**（回执无 `result`，班次归属不全） |
| 4 | 重复结算（同趟回执重复同步 + 跨轮 OCR 后写） | **有条件能**：只走 `write_receipts` 回执键或只走 `youzu_log.conquest/complete` 流水可去重；混算两类 `expedition.settled` 或混算两类 `resource.change` 时会重复（实测 200 算成 400） | **不能**（即便去重到一趟，也没有出发六人气力；去重不净还会重复进样本） | **不能**（去重后 JSON 行仍无 `result`；OCR 行若另立则与其他样本混淆） |
| 5 | 缺出发气力（队 4 六槽齐，但 6 号位 `fatigue` 为 None） | **能**（小判 200 来自奖励清单，与气力无关） | **不能计入有效气力样本**（只能计入“缺出发气力”的排除/质量计数） | **可单独进结果分布但不可进按气力分组统计**——且前提是 `result` 已持久化；在纯 JSON 回执现状下连 `result` 也没有，故**现状仍不能** |
| 6 | 结算只知道奖励（OCR 只认出部分资源，队号/地图/结果/道具栏均 unknown；附 JSON 只奖励对照） | **只能记已确认的 OCR 资源行作为未归属收益**（不能挂队/班次）；**小判实收不能记金额也不能记 0** | **不能** | **不能**（`result='unknown'`；也不能用有无小判反推） |

### 时间线 1：正常往返（队 2 去 A1，纯基础资源图）

**虚构固定时间与事件**
- `07:59:50`（`1802217590`）：内存中可读到新鲜 `/party/list`：队 2 六槽为 `910001..910006`，六人 `fatigue` 全为 `100`。脚本只用它验伤和判断派遣条件，未落盘快照。
- `08:00:00`（`1802217600`）：脚本点确认，`confirmed_at=1802217600`；`_dispatch_game_result` 确认 `/conquest/start` 成功。`08:00:05`（`1802217605`）前后 `_record_dispatch` 写 `state/expeditions.json["2"]`（`map_code="A1", map_name="鸟羽·伏见之战", era=1, slot=1, duration_min=10, dispatched_at="2027-02-10 08:00:00"`），并写 `expedition.dispatched`（行 `ts` 为写库时刻）。
- `08:10:00`（`1802218200`）：按 `duration_min=10` 到期。
- `08:15:00`（`1802218500`）：服务器响应 `/conquest/complete`（`now_time=1802218500`），`party_no="2", field_id="1"`，`reward` 有木炭 15、玉钢 22，无 `item_type=4` 小判项。
- `08:15:03`（`1802218503`）：脚本收菜读到该回执，`write_ledger` 写木炭 15/玉钢 22 的 `resource.change`（`source='youzu_log.conquest/complete'`），`write_receipts` 写 1 条 JSON `expedition.settled`，`_forget_collected_records` 删掉 `expeditions.json["2"]`。画面上 OCR 若读到了结果字样，因 JSON 回执命中未写库。

**判断**
- **能否记收入**：基础资源（木炭 15、玉钢 22）**能记**（回执 `rewards` 和 `youzu_log.conquest/complete` 流水均确认）。小判方面：表上 A1 小判列是 0，但**仅凭现有落库 payload**（`rewards` 无小判键 + `rewards_status='confirmed'`）不能严格证明“原始 `reward` 列表完整返回且无小判”（§5.1 已证删掉 `reward` 键输出一样），所以严格说小判 0 要补 `reward_list_present` 之类的凭证才能标为确认 0；在确认原始 `reward` 列表完整的前提下可记小判实收 0。无论哪种，都不能因为没有小判流水就判这趟失败。
- **能否计入气力统计**：**不能**。虽然 `07:59:50` 内存里真有全员 100，但落库的 `expeditions.json` 和 `expedition.dispatched` 都没保存六人 `serial_id` 与 `fatigue`；归档 `formation`/`candidate_pool` 的读数是滚动更新的后来观察，拿它填这趟等于倒填。
- **大成功率**：不能。这趟落库的 JSON `expedition.settled` 无 `result`。

### 时间线 2：同队同图连跑（队 2 连续两趟 B1）

**虚构固定时间与事件**
- 第一趟：`10:00:00`（`1802224800`）脚本派队 2（虚构六人 `910001..910006`）去 B1（`field_id=5`，90 分钟），`11:30:00`（`1802230200`）到期。`11:30:25`（`1802230225`）`/conquest/complete` 回执 `R1`，`reward` 含小判 200。`11:30:30`（`1802230230`）脚本收取落账，`receipt_key` 记为 `K1`，随后 `_forget_collected_records` 因 `R1.ts > dispatched_at` 删掉 `expeditions.json["2"]`。
- 第二趟：`11:31:00`（`1802230260`）同队再派同一图 B1（出发时比如队长因上一趟变化已不是 100，或玩家手动换过 6 号位——总之六人槽位 ID 与第一趟相同，气力与第一趟不同），`11:31:04`（`1802230264`）写 `expeditions.json["2"]` 为 11:31 的新记录并写第二条 `expedition.dispatched`。`13:01:00`（`1802235660`）到期，`13:01:55`（`1802235715`）回执 `R2`（`now_time` 晚于 `R1`，但 `reward` 里没有小判项、只有基础资源），`13:02:00`（`1802235720`）收取落账得 `K2`。

**判断**
- **能否记收入**：两笔回执 `ts` 不同 → `K1 ≠ K2`，`write_receipts` 和 `filter_settlements` 都能让它们各自落账；`today_income` 会把 `R1` 的小判 200 加进当日小判收入，且不会把 `R2` 加出小判。所以对“这两趟远征的收益流水”**能各记一次**。但若问“把每笔收入挂回对应那一趟出发班次”，现有数据很容易配错：
  - 若在第一趟收取同步时没拉到账或延迟同步，`expeditions.json` 里 11:30:30 时旧记录已被删、11:31:04 起又只存第二趟记录；
  - 若把两趟回执放在同一次 `collect` 末尾或同一次 `link_execution` 里关联（例如补同步时发现两趟回执都未带 `run_id` 且在匹配时间窗内——`link_execution` 只按 `receipt_key` 匹配库内行并写当前 `run_id`），它们会共享同一个收菜 `run_id`，无法靠 `run_id` 区分两趟；
  - 配对若只按 `(team_no, map_code)` 而不校验 `dispatch_ts <= receipt.ts` 并取唯一未闭合班次，就可能拿第二趟的出发记录去解释第一趟。
- **能否计入气力统计**：**不能**。两趟出发时的六人 `serial_id` 列表虽然碰巧一样（甚至无法证明一样），但两趟的出发 `fatigue` 一定没有分别持久化。第一趟若全 100、第二趟出发时已掉下 100，拿任何一趟或当前读数套两趟都会污染“出发气力 vs 结果”的对应关系。即便后来拿到归来体力，两趟各自的归来时刻气力也未在回执中记录。
- **大成功率**：不能。`R1` 有 200 小判、`R2` 无小判，不能据此反推 `R1` 是大成功、`R2` 是普通成功或失败（理由见 §0 末条；且 `R1` 的 200 也可能是奖励列表里含季节小判等混合来源），两条回执都没有 `result`。

### 时间线 3：手动改派（玩家接手后改派另一张图）

**虚构固定时间与事件**
- `08:00:00`（`1802217600`）：脚本派队 3（虚构实例 `930001..930006`）去 **B1**（`field_id=5`，90 分钟），写 `expeditions.json["3"]`（`map_code="B1"`）与一条 `expedition.dispatched`。
- `09:30:00`（`1802223000`）：B1 到期。`09:30:20`（`1802223020`）**玩家手动在游戏里收了 B1**（产生 `/conquest/complete` 响应 `R_a`，无脚本收菜循环见证）。
- `09:30:30`（`1802223030`）：玩家顺手把 6 号位从 `930006` 换成新实例 `930099`（或未换槽位只换了队长装备/气力状态），并于 `09:31:00`（`1802223060`）**手动把队 3 改派去 B2**（`field_id=6`，`era=2, slot=2`，180 分钟）。这次手动派遣**不经过** `ExpeditionMixin._expedition_safe_dispatch_stream`，因此没有新的 `expedition.dispatched` 事件，也没有调用 `_record_dispatch`；`expeditions.json["3"]` 里仍是旧的 B1 记录（游戏报队伍在外，非待命，`reconcile_records_with_game` 不会删它，直到 B1 原过期时间之后解析时视为到期不活跃，但原文件字段仍在）。
- `12:31:00`（`1802233860`）：B2 到期。`12:35:00`（`1802234100`）：脚本跑一次收菜/数据同步（原始日志尚未因重启清空，两趟响应都还在），拉到 `R_a`（B1，09:30:20）与 `R_b`（B2，12:35 前某固定时间，比如 `12:34:00`）两份 JSON 回执并分别写入 `expedition.settled`。

**判断**
- **能否记收入**：
  - 作为“远征收益流水”：**能各记一次**（两份 `/conquest/complete` 回执的 `team_no` 都是 3，`map_code` 分别为 B1 与 B2，`ts` 不同 → 两个不同 `receipt_key`，奖励金额明确的部分都能入账，不依赖 `expeditions.json`）。
  - 作为“对应到派出班次的收入”：**不能完整对上**。`R_a` 能按“同队同图 B1、`receipt.ts > 08:00 出发时刻`”找到 08:00 那次脚本出发；`R_b` 去 B2，地图与 08:00 的 B1 不同，若配对逻辑校验地图就会标为“无对应出发记录（手动派出）”，若不校验地图只看队号就会错配到 08:00 去 B1 的那次。而且**现有字段没有任何字段能直接声明“这是玩家手动派的还是脚本派的”**——缺一条 `expedition.dispatched` 既可能是手动派遣，也可能是脚本派遣记录写失败/日志丢失（`expedition.py:502` 注释明说保存失败不影响出发）。
  - 补充同图变体：如果玩家手动收完 B1 后**手动又派回同一图 B1**，两份回执连 `map_code` 都一样，单靠 `team_no + map_code + expeditions.json` 无法可靠区分和挂载班次。
- **能否计入气力统计**：**不能**。08:00 那趟没存出发六人快照；09:31 那趟是手动改派且中途换过 6 号位（`930006 → 930099`），派遣链完全没走脚本。若用 12:35 同步时的当前阵容或档案阵容去填这两趟，会把 `930099` 倒填进 08:00 那一趟——直接违反“禁止当前队伍倒填过去”。因此两趟都不能计入。
- **大成功率**：不能，两份 JSON 回执都没有 `result`。

### 时间线 4：重复结算（同一趟被多次同步、多路径观察）

**虚构固定时间与事件**
- `12:30:00`（`1802233800`）：脚本派队 1（`910101..910106`）去 B1（90 分钟），`14:00:00`（`1802239200`）到期。
- `14:05:00`（`1802239500`，记作 `T`）：产生 `/conquest/complete` 成功响应，奖励小判 200。
- `14:05:10`（`1802239510`）：第一次数据同步写入 JSON 回执（`receipt_key=K`）和 `youzu_log.conquest/complete` 小判 `resource.change`（`ts=T`）。`14:05:15` 第二次全量拉日志同步：同一份响应再次进入 `build_expedition_receipts` 与 `build_ledger`。
- `14:05:20`（`1802239520`）：扫地或导航观察（新一轮 `seen` 列表）遇到还没点掉的同一张结算屏，走 OCR 兜底写下另一条 `expedition.settled`（`script='expedition'`，无 `receipt_key`，`result='大成功'`）和小判 `resource.change`（`source='expedition.settlement'`）。随后 14:06 又跑一次 `write_receipts` 同步。

**判断**
- **能否记收入**：**分口径——只有指定单一口径时能，混用口径时不能。**
  - 重复拉日志本身不会重复写 JSON 回执：`14:05:15` 第二次同步时 `K` 已在 `keys` 里，`write_receipts` 幂等跳过；`write_ledger` 也因 `ts=T <= last_ts` 不重复插同一笔（`14:05:10` 与 `14:05:15` 完全同时钟顺序正常时）。
  - 但 `14:05:20` 后写的 OCR 行**配不上**已落库的回执（§4.2 的 `keys` 短路顺序），永久并存成第 2 条 `expedition.settled`；它的 `resource.change`（`source='expedition.settlement'`）也与回执流水并存。此时：
    - 用 `today_income`（只认 `youzu_log.conquest/complete` 小判流水）：**能**，小判只算 200；
    - 用“所有 `expedition.settled` 事件条数/奖励”或 `resource_ledger` 小判归因合计：会算成两趟/两笔（§5.2 实测 `resource_ledger` 小判归因合计 400，`expedition.settled` 2 行）。
  - 另外还有 §4.4 的两个账本边界风险：若同一趟日志在 `youzu_ledger_state.json` 丢失后被重放，`write_ledger` 会把旧小判流水再插一遍；若另一趟不同结算恰好同秒 `ts=T` 后写入，又会被水位漏掉（§5.3）。故**按当前实现，收入统计必须固定唯一来源（推荐只认 `receipt_key` 去重后的 JSON 回执或与其显式关联的小判流水），不能两边混加**。
- **能否计入气力统计**：**不能**。就算靠 `receipt_key` 把同一趟去重成 1 条结算样本，它仍然没有出发时六人 `serial_id` 与 `fatigue`；如果按未去重的 `expedition.settled` 行数直接统计，同一趟还会被当成 2 趟塞进样本集。
- **大成功率**：单独看被保留下来的那条 OCR `result='大成功'` 似乎有结果，但因为不知道它与 JSON 回执是同一趟（没有 `matched_expedition_id` 关联）且可能重复/并存，**在未消除一对二并存前也不能直接进大成功率分母**。

### 时间线 5：缺出发气力（队 4 有一人出发气力读不出）

**虚构固定时间与事件**
- `09:59:50`（固定时刻，UTC+8）：出发前的 `/party/list` 响应里队 4 六槽齐全，槽位 `1..6` 对应虚构实例 `940001..940006`；其中 1–5 号位 `fatigue=100`，**6 号位 `fatigue` 字段缺失（或值越界/非整数）**。用 `game_state.team_snapshot` 读取时，前 5 人有数值与 `fatigue_observed_at`，6 号位为 `fatigue=None, fatigue_observed_at=None`（成员槽位本身仍在；§5.4 已用越界 101 实测同款行为）。血量数据齐全且无重伤，重伤检查通过（`expedition.py:369-386` 只看伤势不看气力）。
- `10:00:00`：脚本正常派出 B1 成功，写 `expeditions.json["4"]` 与 `expedition.dispatched`（同样不含六人快照）。
- `11:30:00`：到期。`11:30:30`：玩家/脚本收菜拿到 JSON 回执，`rewards` 明确含小判 200（`item_type="4"`），`captain.serial_id=940001`。

**判断**
- **能否记收入**：**能**。小判 200 是回执奖励清单里的已校准金额，和出发时 6 号位气力是多少没有关系；只要按 `receipt_key` 去重记一次即可（若同时算 `season_reward` 需按 §2.8 说明口径）。
- **能否计入气力统计**：**不能计入“出发气力条件 → 结果”的有效样本**。统计全员气力（例如“全员 100”或六人均值/最低值）需要六个位置的气力都确定；现在第 6 人缺失，把 5 人当全队、用均值补齐、或拿归来/当前 6 号位气力补上，都是编造。正确做法是**该趟只进入“样本总数”和“出发气力缺失排除数”的质量统计，不进任何按出发气力分组的分子与分母**（若主线希望报告排除比例，可另记 `fatigue_missing_count=1`）。即使这趟后来通过别的途径读到了 OCR `result='大成功'`，缺出发气力的样本仍不能用来证明“100 气力导致大成功”。
- **大成功率**：若只统计纯结果分布且 `result` 有可靠来源（当前 JSON 回执无 `result`，需走保留 OCR `result` 或校准枚举的方案），该趟可以作为结果样本；但**不能进入按气力条件分组的大成功率样本**。

### 时间线 6：结算只知道奖励

**虚构固定时间与事件**
- 本段设定为一段缺少完整上下文的结算观察（例如玩家自己运行过游戏后，脚本在一次 `popup_sweep` 扫地里撞见一张远征结算屏，同时 ADB 日志读取失败，`_collection_facts` 返回 `None`）。
- `15:00:00`（`1802242800`）：扫地读到结算屏，落库一条 OCR `expedition.settled`：
  - `via='popup_sweep'`、`sequence=1`；
  - `team_no=None, era=None, slot=None, map_name=None, header=None`（左上部队框与右上编号都没认出来，反查图名也失败）；
  - `result='unknown'`；
  - `rewards={'木炭': 15, '玉钢': 22, '砥石': 45}`，`rewards_status={'木炭': 'ok', '玉钢': 'ok', '冷却材': 'unknown', '砥石': 'ok'}`；
  - `special_rewards=[]`、`special_status='unknown'`、`special_ink=0.31`（道具栏明显有内容，但图标模板未命中）。
  同步写出的 `resource.change` 只有木炭 15、玉钢 22、砥石 45 三条（`source='expedition.settlement'`），**没有小判流水**。收菜/扫地按 `team_no` 销账时因 `team_no=None` 也没删掉任何 `expeditions.json` 条目。

**判断**
- **能否记收入**：**只能部分记，且挂不到任何队伍/班次。**
  - `木炭 15、玉钢 22、砥石 45` 三行 `rewards_status` 为 `ok`，可以作为“来源远征结算屏、归属队伍未知”的已确认资源流水记账（现有代码也确实这么写了）；
  - `冷却材` 是 `unknown`（读不清），**不能记 0 也不能猜数**；
  - **小判实收不能记**：`special_status='unknown'` 代表道具栏里有内容但没认出来，既不是确认 0，也不知道具体金额，`special_ink` 是墨水占比不是金额。即使该屏其实来自一张有 200 小判的图，这里也不能把 200 记进收入。若要求把收入计入“今日远征小判收入”（`today_income` 口径），这笔也不会被算进去。
  - **对照 JSON 版“只知道奖励”**：如果拿到的不是上面这条 OCR，而是 `build_expedition_receipts` 产出的 JSON 回执（有 `team_no`、`map_code`、`rewards` 小判金额，但无 `result`、无六人），那小判 `rewards['小判']` 金额本身**能记为一次结算的收入**（按 `receipt_key` 去重，注意其中可能混入 `season_reward` 小判；若 `rewards` 无小判键则仍需 `reward` 列表存在性证据才能记 0）——但依然不知道它是哪次出发派出去的。
- **能否计入气力统计**：**绝对不能**。队号未知、地图未知、六个位置实例与气力完全未知、结果 `unknown`；连“是哪支队哪一趟”都无法确认，更谈不上气力分组。若试图用 `expeditions.json` 里当前还没被删的几支队（例如恰好某队时间接近）去认领这份结算，就属于拿当前记录硬套过去。
- **大成功率与禁令核对**：`result='unknown'` 不进大成功率分子也不进成功/失败分母。**不能**因为这份结算奖励里没看到小判、而它可能是去 B1 的，就反推它是“普通成功或失败”；也不能反过来说“有基础资源奖励就算普通成功”——基础奖励发放条件与 `season_reward` 混入在现有证据里都没有可靠校准口径。

---

## 7. 日服对照（防止把国服链路结论直接套到日服）

工单点名的 `expedition_receipts.py`（`/conquest/complete`、`field_id 1..20` → `A1..E4`）和 `game_sword_archive.py`（由 `record_sync.consume_game_records` 接 `game_state.read_events`）都属于**国服客户端数据同步链**。日服现状如下：

- **派遣记录与事件**：`jp/state/expeditions.json` 由 `JpExpedition._record_dispatch`（`touken/jp_expedition.py:614-637`）写 `{map_name, era, slot, dispatched_at, proof}`，**无 `map_code`、`duration_min`、六人、气力**；`expedition.dispatched` 事件由 `JpExpedition.record_event`（`:191-197`）写进独立的 `jp/telemetry.db`（payload 同样无 `map_code`）。
- **收取与结算**：日服 `_collection_facts` 恒返回 `[]`（`expedition_collect_jp.py:175-178`，注释说明归来报文未样本化、收据通道未建）；视觉 `observe_expedition_settlement` v1 只确认“这是一张远征结果屏”，`team_no/era/slot/map_name=None, result='unknown', rewards='unknown'`（`:185-214`）。`_record_visual_settlement` 被日服覆写，**只追加写 `JP_DATA_DIR/collect_journal.jsonl`**（`:216-228`），不写 `jp/telemetry.db` 的 `expedition.settled`，也不写任何 `resource.change`。
- **日服现有的归来与原图核对**：`_confirmed_original_routes`（`expedition_collect_jp.py:48-73`）对比收取前后 `party.status`（`2` → `1` 的队算归来）与收取前 `conquest_summary` 里的 `field_id`，再对照 `jp/state/expeditions.json` 的 `era/slot` 核对原图，**只用于决定再派哪几队**，核对结果不落历史结算账本；`redispatch_stream` 再派时才重新走 `jp_expedition.dispatch_stream` 写新的 `expeditions.json` 和 `expedition.dispatched`。
- **日服队伍快照来源**：日服用 `jp_party.PartyWatch` + `jp_party.build_team_snapshot`（`_team_snapshot` / `_team_state_reader`，`jp_expedition.py:503-554`）拿成员状态（含疲劳字段，`jp_expedition_sakura.py:107-112` 用 `fatigue` 0–100 判断补花），与国服 `game_sword_archive` 不是同一套存储。
- **结论**：本报告第 6 节的 6 条判断**适用于国服数据链**。若主线后续要统计日服：日服目前连可入账的结构化远征结算 `resource.change` / `expedition.settled` 和队伍级 `result` 都没有（只有 `collect_journal.jsonl` 里一堆 `team_no=None, result='unknown'` 的屏计数），需要另做日服结算字段标定，不能借用国服回执结构硬套。

---

## 8. 最少需要补记的字段（给符号与相对路径）

设计原则：**只补最小必要事实，不搞档案全历史化，不改动现有倒计时/收菜操作含义；写不出的一律记 `None`/`'unknown'` 并带原因，绝不回填猜测值。**

### 8.1 最小字段集合（7 组）

| 优先级 | 字段（建议名） | 写在哪里（事件 payload / JSON） | 生成与写入代码位置（符号 + 相对路径） | 为什么最少必须有它 |
| --- | --- | --- | --- | --- |
| P0 | `expedition_id`（或 `departure_id`）：每次确认出发唯一的一串 ID（如 `honmaru_id` 内递增或 uuid；同机重放不变） | ① `expedition.dispatched` payload；② `expeditions.json` 每条记录；③ 后续被唯一配对上的 `expedition.settled` payload（回填关联字段 `expedition_id` / `match_status`） | 生成：`ExpeditionMixin._expedition_safe_dispatch_stream` 在 proof 成功调用 `_record_dispatch` 处（`touken/flows/expedition.py:438-455`）传入，落盘在 `ExpeditionMixin._record_dispatch`（`:501-514`）。日服同名方法 `JpExpedition._record_dispatch`（`touken/jp_expedition.py:614-637`）同步带上 | 现在队号+地图会反复重用，`run_id` 是收菜 run 而非出发 run，没有任何键能把归来挂到具体某次出发。`receipt_key` 只是单次结算去重键，承担不了“出发前就建好”的主键。 |
| P0 | `dispatched_at_ts`（epoch 秒浮点，取确认时刻 `confirmed_at` 或服务器确认事件 epoch） | `expedition.dispatched` payload 与 `expeditions.json` 记录（保留旧 `dispatched_at` 字符串兼容展示） | `ExpeditionMixin._record_dispatch`（`expedition.py:501-510`），参数链来自 `_expedition_safe_dispatch_stream` 的 `confirmed_at`（`:426`）。`expedition_state.parse_expedition_records`（`expedition_state.py:80-95`）可优先读它、回退旧字符串 | 消除字符串本地时区 `mktime` 与 `_event_epoch` 固定 +08:00 两套解释不一致，也让出发与结算直接比较 epoch，不用拿写库时刻 `events.ts` 冒充出发时刻。 |
| P0 | `honmaru_id` + `server_id`（或统一 `scope_id`）：账号+区服的稳定哈希标识（不落姓名/`user_code`） | ① `expedition.dispatched` payload；② `expeditions.json` 记录；③ JSON `expedition.settled` payload 并**纳入 `receipt_key` 输入**（保留读取旧格式 key 的兼容）；④ 编队档案顶层 `identity` | 来源：同步内存 `events` 里的 `/login/start` 成功响应 `user_id, server_id`（参考提取逻辑在 `touken/daily_scope.py:11-19`，但去掉日界 `start` 参数做成稳定哈希）与 `event['url']` host（`touken/youzu_log.py:118`）。写入点：`expedition.py:505-514` `_record_dispatch`、`expedition_receipts.py:39-46` `build_expedition_receipts`、`game_sword_archive.py:143-170` `update_archive`（检测到 `identity` 变化时不沿用旧 `swords/formation`） | 解决“同一服、同一本丸”核对与切号/切区串账；防止不同本丸同秒同队同图撞 `receipt_key`。档案不加身份隔离，单账号换区服后旧槽位会污染新号。 |
| P0 | `departure_members`：固定 6 个位置的结构 `[{slot, serial_id, fatigue, fatigue_observed_at}, ...]`（空槽 `serial_id=None`；缺气力 `fatigue=None` 并配 `fatigue_missing_slots` 或原因），**写入后永不更新** | `expedition.dispatched` payload（可同步存一份到 `expeditions.json` 作为短缓存，但统计只认持久事件） | 提取：复用 `game_state.team_snapshot`（`touken/game_state.py:232-295`）或 `sword_facts`（`:93-202`）。时机：在 `_expedition_safe_dispatch_stream`（`expedition.py:363-376` 选队/验伤阶段）复用或补拉一次 `read_events`（与 `_dispatch_injury_report` 共用 `cache`，把 `:376` 写死的 `{}` 提成方法局部变量传下去），用 `/conquest/start` proof 成功（`:434-455`）时的成员绑定复核槽位 `serial_id` 未变后，交给 `_record_dispatch`（`:501`）一并写入 | 这是“派出时快照”的唯一可靠来源；事后档案不更新 `/conquest/complete` 气力（已实测），当前阵容更不能倒填。补了它 + `expedition_id` 后，时间线 1、2 才能进入气力统计。 |
| P0 | 结算侧显式 `result`（`'成功'/'大成功'/'失败'/'unknown'`）与 `result_source`（`'ocr'/'client_field'`），以及保留回执与 OCR 的稳定关联 | JSON/OCR `expedition.settled` payload（合并后同一行保存，不再靠先写后覆盖的偶然时序） | 两条路任选或并用：① `expedition_collect.py:114-121` 拿到回执替换 `settlements` 前，按 `team_no`/`era`/`slot` 与当轮已读到的 `obs` 对上号，把 `obs['result']` 作为 `screen_result`（标 `result_source='ocr'`）写进该回执记录或合并更新；`_record_visual_settlement`（`expedition_collect_cn.py:137-176`）命中回执时也不只 print，把非 `'unknown'` 的 `result` 通过显式更新写回该 `receipt_key` 行。② 长期最稳：在 `build_expedition_receipts`（`expedition_receipts.py:40-46`）读取响应 `success` 字段，但**前提是先用样本校准其枚举值映射**（校准前写 `'unknown'`，不猜 `2` 的含义） | 解决“JSON 回执覆盖后 `result` 丢失、无法算大成功率”。`result_source` 区分画面读字与字段解码，避免把未校准字段和 OCR 混为一谈。 |
| P0 | `reward_list_present`（bool：原始奖励列表是否明确返回）与 `season_rewards`（单独存季节奖励）/ `koban_status`（`confirmed/zero/unknown`） | JSON `expedition.settled` payload（`rewards` 保留主奖励清单合计，`season_rewards` 单列；或至少把 `season_reward` 小判单列 `season_koban`） | `build_expedition_receipts`（`expedition_receipts.py:35-44`）：检查原始 `body.get('reward')` 是否为 list，写入 `reward_list_present`；`season_reward` 拆开解码不混入 `rewards`（或另存总账键并保留分项），据此给出 `koban` 金额与 `koban_status`（有列表且无小判项才是 `zero`，无列表是 `unknown`） | 修掉 `rewards_status='confirmed'` 写死导致的“0 与未知不分”（§5.1），以及 `season_reward` 混算使回执小判与 `resource.change` 对不上的分歧（§5.1、时间线 1/2/6）。 |
| P1（若收入需按班次对账则升为 P0） | 流水与回执的外键 `receipt_key`（或 `expedition_id`）+ 稳定的 OCR 去重键；修掉 `write_ledger` 同秒水位跳过 | ① `write_ledger` 写出的 `/conquest/complete` `resource.change` payload；② OCR `resource.change` 与 `expedition.settled` 关联字段 | ① `youzu_log.build_ledger`（`youzu_log.py:946-954`）给 change 带上回执标识（生成与 `build_expedition_receipts` 同一函数算出的 key，避免两处各写一套哈希），`write_ledger`（`:1164-1178`）写进 payload；同时把 `:1159-1161` 的过滤改为“`ts > last_ts` 或同 `ts` 未写过的具体条目”（按已存在的 `(ts, source, resource, delta, note)` 查重，不整秒跳过）。② `expedition_collect_cn.py:149-168` 写 OCR 流水时带持久 `observation_id`（或回执 `receipt_key`），`write_receipts`（`sword_receipts.py:415-448`）把 `receipt_key` 检查放到合并之后或先查旧行是否有匹配回执再决定 UPDATE/跳过 | 让每笔小判收入能直接 join 到回执与班次，不再靠 `ts` 凑或 `note` 文本解析；堵住同秒不同趟漏写、跨轮 OCR 重复写 `resource.change` 的口子（§5.2、§5.3）。 |

### 8.2 为配对（把 JSON 回执挂到出发班次）补充的两个轻量字段

- `settlement_members`（命名明确区分于 `departure_members`，建议叫 `return_slots` 或 `settlement_slots`）：在 `build_expedition_receipts`（`expedition_receipts.py:24-34` 附近）从 `party[team]['slot']` 提取 `{位置: serial_id}` 六槽（缺哪个记哪个为 `None` 并标 `slots_complete=False`），存进 `expedition.settled` payload。
  - 作用：一来不再像现在只留 `captain` 还把队长实例绑死在名称查询成功上；二来**若归来时六槽 serial 与出发快照完全一致**，它是证明“这趟结算对应这次出发阵容”的强证据（若中途换不了人则更稳；若收菜前换过人导致槽位变了，也能立刻发现不一致并标 `ambiguous/conflict` 而不是硬配）。同时修好 `captain` 先取 `serial_id`、名字解析失败不丢 `serial_id` 的小问题。
- `match_status` / `matched_expedition_id`：配对逻辑放在消费侧或独立纯函数（不在写回执时强行一对一写死），按 `(honmaru_id, server_id, team_no)` 匹配同队未闭合出发记录，规则：
  1. `dispatched_at_ts <= receipt_ts` 且出发时间不能晚到不合理；
  2. 地图一致（`map_code` 或换算后的 `field_id` 一致；出发侧 `map_code=None` 时不能瞎猜匹配）；
  3. 若 `return_slots` 完整且与 `departure_members` 的六位置 serial 完全一致则加分，不一致则排除该出发候选（说明早已换阵容）；
  4. **只有恰好 1 个候选时**写 `matched_expedition_id=expedition_id`、`match_status='unique'`；0 个写 `'unmatched'`（如纯手动派遣），多于 1 个写 `'ambiguous'`。**绝不拿最近一趟硬填，也不把 `expeditions.json` 当配对唯一依据**（它随时会被覆盖或删除，配对必须查 `expedition.dispatched` 历史事件）。

### 8.3 哪些现有东西不用改或不用依赖

- **不需要把 `game_sword_archive` 改成按班次存历史**。档案继续服务“当前编队推荐”（`recent_formation` 的 600 秒新鲜度契约不变）；远征统计直接读账房 `events` 里不可变的 `expedition.dispatched`（含 `departure_members`）和关联后的 `expedition.settled`。只需在档案顶层加 `honmaru_id` 防止跨本丸合并（§8.1）。
- **日服 `JpExpedition._record_dispatch`（`jp_expedition.py:614-637`）如果同步补 `map_code` 和 `duration_min`**，属于低成本对齐字段，有助于 `expeditions.json` 结构一致；但日服“六人快照与结算结果/小判”仍取决于日服 `party`/`conquest` 通道能否稳定读出对应字段，需日服样本实测后再开，不在本次静态核对里承诺。

---

## 9. 未验证项与需要主线决定的问题

### 未验证项（本单离线约束内无法证实）

1. **`/conquest/complete` 原始 `success` 字段的完整枚举含义**：测试样例固定出现 `success: 2`（`tests/test_youzu_log.py:335` 等），代码中无映射表。`success=2` 究竟是普通成功、大成功还是别的码，**本报告不下结论**。需主线用同时有画面 `result`（大成功/成功/失败）的同秒回执样本对照校准。
2. **`/conquest/start` 响应 `summary` 每行与 `party` 块的完整键集合**：是否稳定含 `finished_at`（预计归来时间）或可直接当出发-归来关联 ID 的字段，离线测试样例只展示了 `party_no, field_id`（`tests/test_youzu_log.py:360`）。若实测有稳定的唯一远征 ID 或精确 `finished_at`，配对可以比我方建议的时间窗+六人核对更简洁。
3. **`/conquest/complete` 的 `party` 是否始终带全六槽、`sword` 块是否始终带全部成员及 `fatigue`**：现有测试 `test_expedition_receipts.py:32` 只放了 1 号槽，本报告对“归来时六槽”的建议按缺槽记 `None` 设计，不假设六槽必全。
4. **失败远征的奖励列表形态与 `season_reward` 结构**：失败是否给部分基础资源、`season_reward` 是否每趟都返回独立列表，离线证据不足，因此全文坚持“有无小判不能反推结果”。
5. **真机端到端实机表现未测**：`write_ledger` 同秒漏写在真实客户端多队同秒领取中的发生频率、`season_reward` 在实际回执中的出现频率，均需实机样本统计（本报告只证明了代码逻辑上会发生，并已用合成输入在临时库复现）。
6. **日服结算与气力字段**：日服 `/conquest` 相关原始报文未做样本标定，本报告仅核对现有代码落盘内容，未对日服接口字段下结论。

### 需要主线决定的问题

1. **大成功率的结果来源优先级**：是等校准 `success` 枚举后纯走 JSON 回执（最干净，不受 OCR 认字影响），还是短期先用“把当轮 OCR `result` 合并进回执行”的方案过渡？在结果来源未定前，规划器/推荐器不应展示精确大成功率数字（现有 `expedition_planner.py:32-33,468-488` 也只给“更有利/无法精确估算”，没有编概率，这点应保持）。
2. **远征收入统计的权威口径**：是否规定“单趟与总账小判收入都只认 `receipt_key` 去重后的 JSON 回执（并按 §8 拆出季节奖励）为正式口径，`today_income` 继续走 `resource.change` 但改为按 `receipt_key` 关联去重”，把纯 OCR `expedition.settled` 只当无数据通道时的旁证，或要求它并入时必须完成回执合并后才进统计？这直接决定时间线 4 这类重复记录不会把收益算两次。
3. **玩家手动派遣的收入是否纳入同一报表**：时间线 3 里手动改派产生的 JSON 回执在收益流水里能记，但没有脚本出发记录。主线需定报表口径是“本丸全部远征实收（含玩家手动）”还是“仅自动化班次收益”；两者可以同时算，但必须分开列，不能混在一个数字里。
4. **落库改动涉及的发布要求**：后续若主线采纳补记（改 `expedition.dispatched` / `expedition.settled` payload 结构、`receipt_key` 算法、档案 `identity` 与账本 `resource.change` 字段），按仓库 `AGENTS.md` 要求：新增/变更配置字段需检查 `_fill_missing_config_keys`（若涉及配置），旧格式 `receipt_key` 与无快照历史数据必须保留只读兼容（不拿当前阵容回填旧记录），补迁移与回滚测试后再发布。

---

## 附：本单离线复核命令（供 K3 / 主线独立复跑）

以下脚本只用临时目录、虚构实例号和固定时间，不写仓库与用户数据目录（运行前已确保工作区无新增垃圾文件）：

```bash
TMPBASE=$(mktemp -d)
MAAMARU_DATA_DIR="$TMPBASE" PYTHONDONTWRITEBYTECODE=1 .venv/Scripts/python.exe -B -X utf8 - <<'PY'
import json, tempfile
from pathlib import Path
from touken.expedition_receipts import build_expedition_receipts
from touken.game_sword_archive import update_archive
from touken.sword_receipts import write_receipts
from touken import youzu_log
from touken.telemetry import TelemetryStore

T = 1802239500  # 2027-02-10 14:05:00 +08:00
comp = {"direction": "S->C", "endpoint": "/conquest/complete", "status": 200,
        "ts": "2027-02-10 14:05:00",
        "payload": {"status": 0, "now_time": T, "success": 2, "party_no": "1",
                    "field_id": "5", "party": {"1": {"slot": {"1": {"serial_id": "910001"}}}},
                    "sword": {"910001": {"serial_id": "910001", "sword_id": "149", "fatigue": 88}},
                    "reward": [{"item_type": "4", "item_id": "0", "item_num": 200}],
                    "season_reward": [{"item_type": "4", "item_id": "0", "item_num": 50}]}}
r, = build_expedition_receipts([comp])
assert "result" not in r["payload"] and r["payload"]["rewards"]["小判"] == 250
assert r["payload"]["rewards_status"] == "confirmed"
empty, = build_expedition_receipts([{**comp, "payload": {**comp["payload"], "reward": [], "season_reward": []}}])
assert empty["payload"]["rewards"] == {} and empty["payload"]["rewards_status"] == "confirmed"

prev = {"schema": 1, "complete_at": T - 60,
        "swords": {"910001": {"serial_id": 910001, "sword_id": 149, "fatigue": 100, "observed_at": T - 60}}}
st = update_archive([comp], prev)
assert st["swords"]["910001"]["fatigue"] == 100  # 档案未吸收 complete 里的 fatigue=88

with tempfile.TemporaryDirectory() as td:
    store = TelemetryStore(Path(td) / "t.db")
    try:
        sp = Path(td) / "ls.json"
        w1 = youzu_log.write_ledger(store, youzu_log.build_ledger([comp]), state_path=sp)
        comp_other = json.loads(json.dumps(comp))
        comp_other["payload"]["party_no"] = "2"
        comp_other["payload"]["season_reward"] = []
        w_same_ts = youzu_log.write_ledger(store, youzu_log.build_ledger([comp_other]), state_path=sp)
        assert w_same_ts["changes_written"] == 0  # 同秒第二趟被水位跳过

        write_receipts(store, [r])
        for ev_type, payload in [
            ("expedition.settled", {"team_no": 1, "era": 2, "slot": 1, "result": "大成功", "rewards": {}}),
            ("resource.change", {"resource": "小判", "delta": 200, "source": "expedition.settlement", "attribution": "confirmed"}),
        ]:
            store._conn().execute("INSERT INTO events(ts,run_id,script,event_type,payload) VALUES (?,NULL,'expedition',?,?)",
                                  (T + 20, ev_type, json.dumps(payload, ensure_ascii=False)))
        store._conn().commit()
        write_receipts(store, [r])
        assert store._conn().execute("SELECT count(*) FROM events WHERE event_type='expedition.settled'").fetchone()[0] == 2
        koban_sum = sum(a["delta"] for a in store.resource_ledger(T - 60, T + 300)["attributions"] if a["resource"] == "小判")
        assert koban_sum == 400, koban_sum
        print("K7 audit checks passed (reproduced current behaviors)")
    finally:
        store.close()
PY
STATUS=$?
rm -rf "$TMPBASE"
exit $STATUS
```

本次实测输出：`K7 audit checks passed (reproduced current behaviors)`（退出码 0；即复现了上述现状缺陷，断言全部成立）。
