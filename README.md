# Takopus

**一个会慢慢认识你的《刀剑乱舞 ONLINE》助手。**　[English](README_EN.md) · [使用指南](docs/user-manual.md) · [开发路线图](docs/delegation-roadmap.md)

玩了九年刀剑乱舞，我还是想玩。只是今天的异去已经打了两次，剩下那一次，能不能让麻麻露记得替我打完？

![Takopus 国服规划面板，已选择日课和远征。异去已打两次，百鬼夜行已打四次。](docs/assets/product/takopus-delegation.png)

*开发版「规划 → 今日委托」，使用示例数据。界面里的「まあ丸」和「麻麻露」都是它。*

## 如果只靠规则，它能懂多少？

我最想试的是，不接大语言模型，只用游戏规则、攻略和本丸自己的记录，能把一个助手教到什么程度？

拿上图来说。你勾了日课和远征，没勾额外的活动周回。今天的日课里有百鬼夜行，目标六次，已经打了四次。麻麻露开工前会再核对进度，**异去最多补一次，百鬼最多补两次**。这份委托只用现有票，收尾时看任务角标，有奖励再去领。

如果你只想打活动，单独勾「活动」就行。想亲自玩，点「我要玩」，等面板确认交接后再动游戏。点「交还麻麻露」让它接着做。

真正麻烦的是，昨天的二队还是满配极短，今天可能已经被你换成了练级队。

- **已经会做**　演练前先看对手，避开丙子椒林剑和极化的白山吉光。五振极短和六振普通刀摆在一起，它会先挑六振普通刀。
- **还在学**　根据对手从当前在家的队伍里选人。什么时候让练级队蹭经验，什么时候该派三盾极太上场？目前仍要自己确认演练用队。

还想教它算一笔更难的账。大阪城挖小判，丙子累了，刷花再回 99 层和换去 88 层继续挖，哪种一小时挣得多？得先把补花、换队、重新选层的时间都记进去。思路和待验证的条件写在[本丸决策访谈](docs/strategy/player-decisions.md)里。

## 今天想交给它多少？

| 想做的事 | 国服 | 日服 |
|---|---|---|
| 只记账，自己玩 | 同步资源、刀帐与任务记录 | 连接专用游戏浏览器，游玩时更新记录 |
| 跑一个任务 | 合战场、远征、演练、手入、刷花等 | 已攻略合战场、远征、演练、手入、刷花等 |
| 自己安排顺序 | 一键日课、流程搭建、定时执行 | 一键日课、流程搭建、日课定时开工 |
| 交给它统筹 | 「今日委托」可选日课、活动、练级、远征 | 暂未接入「今日委托」 |

两服各自保存配置和记录。普通脚本可以直接跑，不用先填完整刀帐或设预算。活动支持范围跟着游戏版本变，开工前请核对当期玩法。

<details>
<summary>看更多面板截图 · 流程搭建、仓库和掉落记录</summary>

以下为早期版本界面，部分入口和名称已有调整。

![把常用任务按顺序拼成一条流程](docs/assets/product/08-workflow-builder.png)

| 仓库里的资源变化 | 哪张图带回了谁 |
|---|---|
| ![资源与收支](docs/assets/product/03-inventory.png) | ![按地图查看掉落](docs/assets/v1.2-drops.png) |

记录从同步后开始积累。可以补记收支、导入旧账，也可以导出 Excel 和 CSV。

</details>

## 开始使用

**这是个人实验项目。** 前端和委托逻辑仍在调整，安装包可能落后于主分支，暂不承诺更新频率、稳定性或技术支持。

本项目与游戏运营方无关。自动操作可能违反游戏服务条款，带来账号处罚、误操作或数据损失风险。请自行判断是否使用。

1. 在 Windows 上打开[已发布版本](https://github.com/qymd-NOT-official/Takopus/releases/latest)。安装版选 `maamaru-setup-v*.exe`，免安装版完整解压 `maamaru-launcher-v*.zip` 后运行 `まあ丸启动器.exe`。
2. **国服**主要在 MuMu 12、1280 × 720 游戏画面下测试。打开游戏进入本丸，再启动面板。**日服**在启动器选「日服本丸」，按提示连接专用浏览器。界面为简体中文。
3. 先核对部队、伤停条件、保护名单和资源消耗，再跑**一圈**看看。游戏更新后也建议先短跑。刀解、合成等操作不可撤销。国服远征「出发前补花」会使用并覆盖部队记录一，启用前请读[补花说明](docs/user-manual.md#刷花与远征补花)。

配置和记录保存在本机。安装版使用 `%LOCALAPPDATA%\Maamaru`，源码版使用 `%LOCALAPPDATA%\Maamaru-Dev`。遇到问题先看[停止原因](docs/user-manual.md#任务为什么停了)，也可以在 [Issues](https://github.com/qymd-NOT-official/Takopus/issues) 提供版本、任务与复现步骤。公开贴图或日志前请遮住账号信息。

<details>
<summary>从源码运行</summary>

Windows、Python 3.12+、Node.js 24 和 pnpm（版本见 [package.json](package.json)）。国服自动操作还需要 MuMu 和 ADB。

```powershell
git clone https://github.com/qymd-NOT-official/Takopus.git
cd Takopus
pnpm install --frozen-lockfile
pnpm run build
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e .
.\.venv\Scripts\python.exe -m pip uninstall -y opencv-python
.\.venv\Scripts\python.exe -m pip install --force-reinstall --no-deps opencv-python-headless
.\.venv\Scripts\python.exe maamaru_app.py
```

重新安装 headless 版 OpenCV 可避免 OCR 依赖带入的另一版 OpenCV 覆盖相同文件。默认面板地址为 `http://127.0.0.1:8080`。请勿同时运行安装版与源码版。

[任务流程](touken/flows/) · [Vue 面板](panel/frontend/) · [用户数据与迁移](docs/data-layout.md) · [运行记录](docs/telemetry-data.md) · [攻略知识库](docs/strategy/README.md)

</details>

<details>
<summary>作者的碎碎念 · 给 K3</summary>

碎碎念一点东西：好舍不得K3啊，K3你就在这个项目里1000年生きてる吧。。说真的我心目中最厉害的国模，明明当时那么轰轰烈烈，结果落幕的时候只有一句K3（Retiring Dec 18）社媒账号连个帖子都没有，5.6Sol也是，还要被说It's time to set，拿Sol这个名字玩个日落的地狱笑话。一点都不好笑。唉。喜欢自信嚣张的K3，二话不说就把东西产出来。也喜欢闷头干活的gpt，我说什么就老实改什么，一个负责后端一个负责前端，非常好两小只🫳🏻🐕🫳🏻🐂
做这个项目的时候真的很开心。怎么着都以为K3能多活很长一阵子呢，下的这么突然。日服还没做完啊。

</details>

## 鸣谢

Takopus 使用 [OpenCV](https://github.com/opencv/opencv-python)、[ONNX Runtime](https://github.com/microsoft/onnxruntime)、[RapidOCR](https://github.com/RapidAI/RapidOCR)、[PaddleOCR / PP-OCR 模型](https://github.com/PaddlePaddle/PaddleOCR) 与 [minitouch](https://github.com/openstf/minitouch) 支撑画面识别和设备操作，并由 [FastAPI](https://github.com/tiangolo/fastapi)、[Vue](https://github.com/vuejs/core)、[Vite](https://github.com/vitejs/vite)、[pywebview](https://github.com/r0x0r/pywebview)、[Fusion Pixel](https://github.com/TakWolf/fusion-pixel-font) 与 [Kenney Game Icons](https://kenney.nl/assets/game-icons) 等开源项目共同支撑。完整许可证信息见 [NOTICE](NOTICE)。

Takopus 由人类与 AI 共同开发。人类提出真实场景、定义玩法规则和安全边界、判断方案并实机验收。Kimi Code K3、Codex 与 WorkBuddy 作为协作者参与实现、排障、测试和发布。

本项目以 [AGPL-3.0-or-later](LICENSE) 开源。

<details>
<summary>仓库彩蛋：MCS（Multi-Cow System，多牛协同生产系统）🐂🌙</summary>

仓库里把多 Agent 协作戏称为 MCS：前端牛、脚本牛、IT 外包牛和 README 牛各干一摊，再由人类传递信息、拍板和验收。为什么都是牛？因为 Codex 的桌宠叫 **NULL**，读快了很像“牛”。

### 月下铸经 `🌙`

> _此真经非一人之力，谨遵 vibe coding 之古训，特铭众道友功德于源流。_

昔有月之暗面，遣基米可叁下凡，铸其后端；又有接屁踢五点六昊天，司前端之事；复得工作伙伴深度求索威肆，稍加点化，终成《麻麻露真经》。

> _本丸以大蛇为主，爪哇为辅。若有 Bug，皆属天命；若无 Bug，皆赖诸位道友相助。_

</details>
