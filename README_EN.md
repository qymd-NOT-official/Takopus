# Takopus

**A Touken Ranbu ONLINE assistant that gets to know your Honmaru.**　[简体中文](README.md) · [User guide](docs/user-manual.md) · [Roadmap](docs/delegation-roadmap.md)

Nine years into Touken Ranbu, I still want to play. But if I’ve already finished two of today’s three Yosari runs, can I trust my assistant to remember the other one?

![Takopus planning panel for the Chinese server. Dailies and expeditions are selected, with two Yosari runs and four Hyakki runs complete.](docs/assets/product/takopus-delegation.png)

*The development build’s daily delegation panel with sample data. You’ll also see Takopus called まあ丸 or 麻麻露 in the app.*

## How far can a set of rules take us?

I’m trying to find out how much an assistant can work out from game mechanics, player guides and one Honmaru’s own history, without a language model.

In the screenshot, you picked dailies and expeditions. Your daily checklist already includes six Hyakki runs, four of which are done. You didn’t ask for any extra event runs. Takopus checks progress again before starting and schedules **at most one more Yosari run and two more Hyakki runs**. This plan uses tickets on hand. At the end it looks for the mission badge before going to collect rewards.

Just want to play the event? Select it on its own. To take over, click **我要玩** and wait for the handoff to finish. Click **交还麻麻露** when you’re ready to hand back control.

Then there’s the matter of Team 2. Yesterday it was a full squad of Kiwame tantō. Today you might have swapped in a few new recruits.

- **Working today** — Takopus scouts practice opponents and avoids Heishi Shōrinken and Kiwame Hakusan Yoshimitsu. Given a choice between five Kiwame tantō and six ordinary swords, it tries the six ordinary swords first.
- **Still in development** — Picking your own team for each opponent. Can the trainees pick up some easy experience, or do you need veteran tachi with shields? For now, check your practice team yourself.

Another open question comes up when farming koban in Osaka Castle. Once Heishi gets tired, do you earn more per hour by restoring morale and returning to floor 99, or by switching to floor 88? We need to measure the time spent recovering, changing teams and getting back to the right floor. The [player interview notes](docs/strategy/player-decisions.md) cover the trade-offs in Chinese.

## What can I hand over?

| Goal | Chinese server | Japanese server |
|---|---|---|
| Keep my own records | Sync resources, sword collection and task history | Update records while playing in the dedicated browser |
| Run a single task | Sorties, expeditions, practice, repairs, morale recovery and more | Cleared maps, expeditions, practice, repairs, morale recovery and more |
| Choose my own sequence | Daily checklist, custom workflows and scheduling | Daily checklist, custom workflows and scheduled dailies |
| Combine goals in one plan | Daily delegation covers dailies, events, training and expeditions | Daily delegation is still pending |

Each server keeps separate settings and records. Standalone tasks work without a complete sword archive or a budget. Event support varies by game version.

<details>
<summary>More screenshots · Workflows, resources and drops</summary>

These screenshots show earlier builds. Some controls have moved or changed names.

![Custom workflow builder](docs/assets/product/08-workflow-builder.png)

| Resource history | Drops by map |
|---|---|
| ![Inventory and balances](docs/assets/product/03-inventory.png) | ![Drops by map](docs/assets/v1.2-drops.png) |

Records start when you sync. You can import earlier entries, add transactions by hand and export to Excel or CSV.

</details>

## Getting started

**This is a personal experiment.** The interface and planning rules are changing. Published builds may lag behind the main branch. There’s no guaranteed release schedule, stability or support.

This fan project is independent of the game operators. Automation may violate the game’s terms and could lead to account penalties, unintended actions or data loss. Decide whether you’re comfortable with those risks.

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
