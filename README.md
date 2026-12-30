# Jackie 0.1

<p align="center">
  <img src="content/art/face/idle.png" width="110" alt="Jackie">
  <img src="content/art/face/laughing.png" width="110" alt="Jackie laughing">
  <img src="content/art/face/king.png" width="110" alt="Jackie giving a thumbs up">
  <img src="content/art/face/code/idle.png" width="110" alt="Jackie in Code Mode">
  <img src="content/art/face/code/typing-a.png" width="110" alt="Jackie typing while Claude works">
</p>

A Mac prototype: a face, Hebrew conversation, reflexes, memory and metrics. Requires a Mac with Apple silicon and Python 3.11 to 3.13.

## Contents
- [Quick start](#quick-start)
- [Setup in detail](#setup-in-detail)
- [Using Jackie](#using-jackie)
- [Games](#games)
- [Commands](#commands)
- [Code Mode (Claude Code)](#code-mode-claude-code)
- [Resuming a code session](#resuming-a-code-session)
- [What to change and where](#what-to-change-and-where)
- [Art](#art)
- [How the instant response works](#how-the-instant-response-works)
- [Privacy](#privacy)
- [Known limitations](#known-limitations)

## Quick start
1. Get the project: `git clone https://github.com/yinoni/jackie.git` (or Code → Download ZIP on GitHub).
2. Double-click `start.command`. The first run installs everything by itself (a few minutes, plus about 1.6 GB for the speech-to-text model) and asks for microphone access.
3. Paste an OpenAI key into the `.env` file it creates ([details below](#setup-in-detail)). Without a key Jackie still works with ready-made lines and the Mac voice, and `./start.command free` runs everything for free with Ollama.

Jackie appears in the corner of the screen: say "ג'קי" (Jackie) and talk, or press ⌥Space. For Code Mode you also need [Claude Code](https://docs.anthropic.com/en/docs/claude-code) installed and signed in; then click ⌨ Code and pick a project folder.

[↑ Back to top](#jackie-01)

## Setup in detail
1. Double-click `start.command`. The first run installs everything and downloads the speech-to-text model (about 1.6 GB).
2. Allow the Terminal to use the microphone.
3. Open `.env` (a hidden file; Cmd+Shift+. shows hidden files) and paste your key after `OPENAI_API_KEY=`. Keys are created at platform.openai.com. A ChatGPT subscription does not include the API; you need to add credit there.

On the first full run Jackie records all of his ready-made lines for himself, so they play instantly later.

Without a key Jackie works with reflexes, memory and the Mac voice (Carmit), but without a brain.

[↑ Back to top](#jackie-01)

## Using Jackie
- **Click him** = the big button (start talking). **Drag** to move him. **Right-click** = menu and quit.
- **⌥Space** from any app, press once and talk (no need to hold).
- **⌥⇧Space** = select an area (Space = a window, Esc = the whole screen) and ask about it.
- **Drop files on him** (images, PDF, text, up to 20 MB together) and he reads them so you can ask about them.
- Hovering shows **💤** (sleep; his name or a click on his back wakes him), **👀** (look at the screen) and **🔊** (mute).
- Without his name he only answers after ⌥Space, a click, or 👀.

[↑ Back to top](#jackie-01)

## Games
Double-click Jackie or say "ג'קי בוא נשחק" ("Jackie, let's play") to open a small game menu next to him. Choose with the arrow keys and Enter; Esc closes it. Saying "בוא נשחק מרוץ" (race) or "בוא נשחק יריות" (shooter) skips the menu.

- **Car race**: drive with the arrow keys and collect ⭐ 💎 🐞, grab ⚡ turbo and 🧲 magnet, and avoid 🛢️ and 🚧. While Claude is working, the race ends by itself when the task finishes. During the race the arrow keys don't reach other apps.
- **Shooter**: Jackie shoots at your cursor, windows are cover, and you squash 🐞 in the open.

A double-click, Esc, or "די לשחק" ("stop playing") ends a game.

[↑ Back to top](#jackie-01)

## Commands
| Command | What it does |
|---|---|
| `./start.command` | Full Jackie, standing in the corner of the screen. See [Using Jackie](#using-jackie) and [Games](#games). |
| `./start.command free` | Everything on the Mac and free: brain through Ollama and a raspy voice. Requires Ollama. `--text` to type instead. |
| `./start.command cheap` | A cheap OpenAI brain and a free voice on the Mac. `--text` to type instead. |
| `./start.command clone FILE` | Turns a 10–30 second recording into Jackie's voice. Only with the speaker's consent. Without a file: back to the built-in voice. |
| `./start.command voices` | Plays the same lines in every voice, for comparison. |
| `./start.command text` | Typed chat with the face in a window, the fastest way to check whether he's funny. |
| `./start.command record` | Records new reflexes without starting Jackie. Also happens automatically on a normal start. |
| `./start.command stats` | Response time and cost. |
| `./start.command doctor` | Checks which OpenAI models your key can reach. Never prints the key. |
| `./start.command check-wake FOLDER` | Car test: recordings whose names start with "אל" (spoken to him) or "על" (spoken about him). |

[↑ Back to top](#jackie-01)

## Code Mode (Claude Code)
- Click **⌨ Code** next to Jackie and choose a project folder you trust. Jackie puts on his code cap, and the project name and connection status appear above him. While Claude works, a laptop appears in front of him with screen light on his face and in his sunglasses. When the task finishes he gives a thumbs up, a green ring and confetti burst out, a short chime plays (not when muted), and a "✓ סיימתי" ("done") badge with a breathing green border stays above him until you hover over him or press ⌥Space. Stopping with ■ Stop doesn't count as done.
- While Code Mode is on, the local transcription goes straight into one ongoing Claude Code conversation: no call to the OpenAI brain, no personal memory and no regular chat history. Cloud transcription cleanup is skipped too. Claude's model still runs in the cloud; the voice stays as configured and may use OpenAI.
- Claude Code must be signed in: if it isn't installed, install it following the Claude Code docs; if it isn't signed in, run `claude` in a terminal and complete the login. The connection prefers the `claude` on your PATH and falls back to the version bundled with the SDK. Jackie's installer keeps the SDK dependency up to date automatically.
- Every request includes a reminder to answer in spoken Hebrew. A recorded thinking sound plays when a request starts, and Claude's sentences are read aloud as they stream in, without waiting for the full answer. During a long wait there is at most one more spoken reminder, without inventing progress or reading internal reasoning aloud.
- **■ Stop** stops the task and keeps the conversation. Clicking the character while it works only silences the voice, not the work. During long work the microphone doesn't accept new requests; stop with the button.
- **Details** shows connection details, errors, messages and tool activity. Requests and details live only in Jackie's memory; Claude Code itself stores conversations as it normally does.
- Permission requests show the project name, the tool and the full parameters: **Deny** or **Allow once**. There is no voice approval and no automatic bypass. A request not answered within two minutes is denied. Actions already allowed by Claude's normal permission system may not ask; there is no sandbox limiting every action to the folder.
- **Auto: Off/On** (also Auto Mode in the right-click menu) switches the conversation to Claude's auto mode: a safety classifier approves or denies each action instead of asking. Turning it on requires confirming in a dialog, and there is no sandbox limiting it to the folder. Actions the classifier couldn't check are still shown for approval, with a warning. Every new connection starts in normal mode. If the account doesn't support auto mode, it stays in normal mode and the details are in Details.
- **End**, or clicking **☕ Code** again, closes the conversation and returns to the regular brain. If work is still running you're asked before it stops. File changes already made are not undone. A new connection starts a new conversation and doesn't automatically continue the previous one.
- Screenshots and files dropped on him go straight to the agent. Browser control is not part of this version. In guest mode you can't connect to a project.
- The connection doesn't automatically load user/project settings or external MCP servers. Claude's cost and billing depend on its authentication and provider setup; Jackie's spending cap does **not** limit Claude, and Claude's usage isn't included in `stats` yet. There is no silent fallback to the regular brain when the connection fails.
- The provider boundary is in `jackie/coding_agent.py`: the `CodingAgent` interface and the `CONNECTORS` registry make it possible to add Codex later without changing the conversation engine. The coding personality lives in `content/coding-personality.md`.

[↑ Back to top](#jackie-01)

## Resuming a code session
- Turning on **Code Mode** opens a small dialog with **Resume last session** or **New session**. Resume reconnects to the same project and the same Claude conversation ID; New picks a project and starts without a previous ID.
- `data/last-code-session.json` stores only the provider, session ID, project folder and last activity time, readable and writable by the owner only. It contains no messages or conversation history.
- The bookmark expires after six hours without activity. It's removed at the next check (on start, when the dialog opens, or in a periodic check while the app is running). Reading the bookmark doesn't extend it.
- Claude stores the conversation itself. Deleting the bookmark doesn't delete Claude's files or changes in the project. A resumed session starts with normal permission requests and doesn't restore Auto mode.

[↑ Back to top](#jackie-01)

## What to change and where
- `content/personality.md`: the personality, 20 lines he would say and 10 he wouldn't.
- `content/reflexes.json`: the ready-made lines.
- `context/developers.csv`: developers you've written to. ⌥⇧Space on a profile, then "ג'קי תעקוב אחרי הבחור הזה" ("Jackie, follow this guy"): he records name, role, company, location, platform (LinkedIn unless you say otherwise) and time. Opens in Numbers or Excel.
- `content/faces.json`: when each face appears. The brain chooses by `when`, ready-made lines by `reflexes`, and words like "פקק" (traffic jam) trigger a face instantly through `cues`.
- `.env`: model, voice, guest code word, daily spending cap.
- `jackie/brain.py`, `voice.py`, `stt.py`: each provider in its own file.

[↑ Back to top](#jackie-01)

## Art
- Jackie's current look is a round face: the images are in `content/art/face/` (Code Mode: `face/code/`, with the cap, plus the laptop and screen light while working). To regenerate: `python content/art/draw_face.py content/art/face --png` (needs `resvg-py` as a development tool; not required to run Jackie).
- The earlier full-body art stays in `content/art/` (developer version in `content/art/code/`) for comparison. To regenerate it: `python content/art/draw_jackie.py content/art --developer-png`.

[↑ Back to top](#jackie-01)

## How the instant response works
1. The face looks up the moment someone speaks, before it's even clear whether they're talking to Jackie.
2. After 200 ms of silence, transcription starts on the Mac. If he was addressed, the face turns turquoise.
3. A sentence that's clearly finished gets a response after 350–500 ms of silence. A sentence cut off in the middle ("ג'קי תזכור..." / "Jackie, remember...") gets a full second.
4. A reflex plays instantly. For a question to the brain, a wordless thinking sound ("hmm") plays right away, and about every fourth time just a face. The sounds are under `openers` in `content/reflexes.json`.

`./start.command stats` shows the real timings.

[↑ Back to top](#jackie-01)

## Privacy
- The microphone is transcribed on the Mac. A sentence without "ג'קי" (Jackie) is discarded and never sent, except for 8 seconds after an answer or a click, when you can continue without his name.
- Memory is encrypted, and its key is in the Keychain. The metrics file contains numbers only.
- In `free` mode nothing from the regular conversation leaves the Mac. Explicitly turning on **Code Mode** connects to Claude in the cloud even if Jackie was started with `free`.
- What's sent to the brain and the voice goes through OpenAI and is subject to their retention terms. "תשכח" ("forget") deletes from the Mac, not from there.

[↑ Back to top](#jackie-01)

## Known limitations
- The raspy voice (VoxCPM2) is the default in `cheap` and `free`, and is allowed for commercial use. It downloads about 3 GB and runs on the Mac's GPU. `--voice kokoro` switches to a lighter, faster voice.
- Hebrew Kokoro is licensed for non-commercial use only; a different voice is needed before selling. It requires Python 3.12 or lower.
- The free brain won't run on a small Raspberry Pi.
- With an open speaker he can't hear while he's talking. Stop him with the button.
- Local transcription suits the Mac. A Raspberry Pi with 1 GB won't run it, and would need dedicated name detection.

[↑ Back to top](#jackie-01)
