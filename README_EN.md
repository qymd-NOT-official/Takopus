# Takopus

**A Touken Ranbu ONLINE assistant that gets to know your Honmaru.**

[Getting started](#getting-started) · [User guide](docs/user-manual.md) · [Roadmap](docs/delegation-roadmap.md) · [简体中文](README.md)

Nine years into Touken Ranbu, I still want to play.

But I’ve already done two of today’s three Yosari runs. Can I leave the last one to Takopus?

![Hasebe and a rice ball greet you under the wisteria. The journal sits beside forging, duty and event progress.](docs/assets/product/takopus-home.png)

*My Honmaru · Development build with sample data for the Chinese server*

## One run left

Select dailies under **规划 → 今日委托** on the Chinese server. If Takopus confirms you’ve already done two runs out of three, it schedules **just one more**. Before wrapping up, it checks the mission badge and collects rewards if there are any.

Only want to play the event? Select **活动** on its own. To take over, click **我要玩** and wait for the handoff to finish. Click **交还麻麻露** when you’re ready to hand back control.

<details>
<summary>See the task log and workflow editor</summary>

**Task log** · See who came out of the forge, how many beads you collected and how your resources changed. The summary only includes results tied to this run.

![Sample log showing forging, event runs, mission rewards and the totals for this session.](docs/assets/product/takopus-hall.png)

**Workflow editor** · Make a morning routine of your own. Start the emulator, sign in, collect returning expeditions and stay in the Honmaru.

![A three-step morning workflow with expedition redispatch disabled.](docs/assets/product/takopus-workflow.png)

</details>

## How far can a set of rules take us?

I want to see how much an assistant can figure out from game mechanics, player guides and one Honmaru’s history without calling a language model at runtime.

Yesterday, Team 2 was a fully equipped squad of Kiwame tantō. Today you swapped in some trainees. Takopus knows to pick six ordinary swords over five Kiwame tantō as practice opponents. **You still need to check which team you send.**

Then there’s Osaka Castle. When Heishi gets tired, do you earn more koban per hour by restoring morale and going back to floor 99, or by switching to floor 88? Even the time spent changing teams and selecting the floor matters. We’re still [working that one out](docs/strategy/player-decisions.md).

## What can I hand over?

| Goal | Chinese server | Japanese server |
|---|---|---|
| Keep my own records | Sync resources, sword collection and task history | Update records while playing in the dedicated browser |
| Run a single task | Sorties, expeditions, practice, repairs, morale recovery and more | Cleared maps, expeditions, practice, repairs, morale recovery and more |
| Run an event | Check event details and settings for the current season | Winter Regiment Battle with existing passes only |
| Choose my own sequence | Daily checklist, custom workflows and scheduling | Daily checklist, custom workflows and scheduled dailies |
| Combine goals in one plan | Daily delegation covers dailies, events, training and expeditions | Daily delegation is still pending |

Each server keeps separate settings and records. Standalone tasks work without a complete sword archive or a budget. Event support varies by game version.

Records start when you sync. You can import earlier entries, add transactions by hand and export to Excel or CSV.

## Getting started

**This is a personal experiment.** The interface and planning rules are changing. Published builds may lag behind the main branch. There’s no guaranteed release schedule, stability or support.

This fan project is independent of the game operators. Automation may violate the game’s terms and could lead to account penalties, unintended actions or data loss. Decide whether you’re comfortable with those risks.

**Upgrading from 1.4.0 or earlier?** The old launcher checks download links against the former repository name. Once 2.0.0 is available, close the app and back up your data. Run the new installer in the original location or extract the full portable ZIP into a fresh folder. See the [2.0.0 release notes in Chinese](docs/releases/v2.0.0.md).

1. On Windows, open [the latest release](https://github.com/qymd-NOT-official/Takopus/releases/latest). Choose `maamaru-setup-v*.exe` or extract the entire `maamaru-launcher-v*.zip` archive and run `まあ丸启动器.exe`.
2. **Chinese server** — Start the game in MuMu 12 at 1280 × 720, the main test setup. Enter your Honmaru and open the panel. **Japanese server** — Select 日服本丸 in the launcher and connect the dedicated browser. The interface is in Simplified Chinese.
3. Check the team, injury limits, protected swords and spending settings. Watch **one run** first, especially after game updates. Dismantling and fusion are irreversible. On the Chinese server, pre-expedition morale recovery overwrites in-game team record 1. Read the [morale guide](docs/user-manual.md#刷花与远征补花) before enabling it.

Local settings and records live in `%LOCALAPPDATA%\Maamaru` for installed builds and `%LOCALAPPDATA%\Maamaru-Dev` for source builds. See [why a task stopped](docs/user-manual.md#任务为什么停了) or open an [issue](https://github.com/qymd-NOT-official/Takopus/issues) with your version, task and reproduction steps. Redact account information before posting screenshots or logs.

<details>
<summary>Running from source</summary>

Use Windows, Python 3.12+, Node.js 24 and the pnpm version in [package.json](package.json). Chinese-server automation also needs MuMu and ADB.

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

Reinstalling headless OpenCV prevents a conflicting OpenCV package pulled in by OCR dependencies from overwriting the same files. The panel defaults to `http://127.0.0.1:8080`. Avoid running the installed and source builds at the same time.

[Task flows](touken/flows/) · [Vue panel](panel/frontend/) · [Data and migration](docs/data-layout.md) · [Run records](docs/telemetry-data.md) · [Strategy notes](docs/strategy/README.md)

</details>

## Acknowledgements

Takopus uses [OpenCV](https://github.com/opencv/opencv-python), [ONNX Runtime](https://github.com/microsoft/onnxruntime), [RapidOCR](https://github.com/RapidAI/RapidOCR), [PaddleOCR / PP-OCR models](https://github.com/PaddlePaddle/PaddleOCR), and [minitouch](https://github.com/openstf/minitouch) for recognition and device input. Other open-source projects include [FastAPI](https://github.com/tiangolo/fastapi), [Vue](https://github.com/vuejs/core), [Vite](https://github.com/vitejs/vite), [pywebview](https://github.com/r0x0r/pywebview), [Fusion Pixel](https://github.com/TakWolf/fusion-pixel-font), and [Kenney Game Icons](https://kenney.nl/assets/game-icons). See [NOTICE](NOTICE) for complete license information.

Takopus itself is also a collaboration between a human and AI. The human brings real use cases, defines gameplay rules and safety boundaries, chooses among proposed solutions, and validates them on a real device. Kimi Code K3, Codex, and WorkBuddy collaborate on implementation, debugging, testing, and releases.

Takopus is open source under the [AGPL-3.0-or-later](LICENSE) license.

<details>
<summary>Repository easter egg: MCS (Multi-Cow System) 🐂🌙</summary>

We jokingly call our multi-agent workflow the MCS: the frontend cow, automation cow, outsourced-IT cow, and README cow each take a part of the job, while the human carries context between them, makes the decisions, and signs off on the result. Why cows? Codex's desktop pet is named **NULL**, which sounds a lot like the Chinese word for cow when you say it quickly.

### The Scripture Forged Beneath the Moon `🌙`

> _This sacred text was not wrought by one hand alone. In faithful observance of the ancient art of vibe coding, we hereby record every fellow cultivator's contribution at its source._

In ancient times, Moonshot AI sent Kimi K3 down from the heavens to forge the backend. Then came GPT-5.6 of the High Heavens to preside over the frontend. WorkBuddy DeepSeek V4 offered one final touch of enlightenment, and thus the *Maamaru Sutra* was complete.

> _This Honmaru follows the Great Python, with Java as its aide. If there are bugs, such is the Mandate of Heaven; if there are none, all credit belongs to our fellow cultivators._

</details>
