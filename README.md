# Comet

[![Tests](https://github.com/AnkitYuva/Comett/actions/workflows/tests.yml/badge.svg)](https://github.com/AnkitYuva/Comett/actions/workflows/tests.yml)
[![Download](https://img.shields.io/github/v/release/AnkitYuva/Comet?label=download)](https://github.com/AnkitYuva/Comett/releases/latest)

A desktop app for building software with an AI helper, in plain words. You describe what you want;
Comet reads your project, makes the changes, runs them, and tells you what it did and what it
checked. It is laid out like Claude Code's desktop app, with a calmer, glassier look.

![Comet: a conversation that made a snake game, said what it checked, and offers Undo](docs/images/hero.png)

<table>
<tr>
<td width="50%" valign="top"><h3>Fix it for me</h3>A failed command is explained in plain words. One button hands it to the AI, which fixes it and runs it again to check.<br><br><img src="docs/images/fix-it.gif" alt="A Python error becomes a card that says what broke; Fix it, then Fixed"></td>
<td width="50%" valign="top"><h3>Get started in a minute</h3>Connect an AI by pasting a key, pick a folder, and try a first task.<br><br><img src="docs/images/get-started.gif" alt="Picking Claude, pasting a key, and the card showing the AI is connected"></td>
</tr>
<tr>
<td width="50%" valign="top"><h3>Undo, in reach</h3>Every reply that changed files has an Undo button that puts them back as they were.<br><br><img src="docs/images/undo.gif" alt="Undo on the changes card, a confirmation, and the file back as it was"></td>
<td width="50%" valign="top"><h3>Careful with risky commands</h3>Deleting folders or throwing away work always asks first, and says what could go wrong.<br><br><img src="docs/images/risky-command.png" alt="Comet asks before git reset --hard: it throws away every change that isn't committed"></td>
</tr>
<tr>
<td width="50%" valign="top"><h3>Honest replies</h3>Each answer says how much of it was checked against your files, and what was a guess.<br><br><img src="docs/images/reply-and-undo.png" alt="A reply with its checked-against-your-files line and the changes card"></td>
<td width="50%" valign="top"><h3>Light or dark</h3>Glass panels over a softly moving background, in either theme.<br><br><img src="docs/images/light.png" alt="The same conversation in the light theme"></td>
</tr>
<tr>
<td width="50%" valign="top"><h3>Call it</h3>Talk, and it answers out loud in a lifelike voice made on your computer. Talk over it to interrupt.<br><br><img src="docs/images/voice-call.png" alt="A voice call: the conversation so far, and the call bar speaking the answer"></td>
<td width="50%" valign="top"><h3>Pictures and videos</h3>Replies show pictures the AI saved, and videos as cards that play when clicked.<br><br><img src="docs/images/pictures-and-videos.png" alt="A reply with a chart of test times and a card for a YouTube video"></td>
</tr>
</table>

## Everything it does

- **A conversation per task.** Sessions in the sidebar, each tied to a project folder.
- **See every change, undo any of it.** Edited files are listed under each reply with an Undo button;
  "Go back to here" on any of your messages rewinds the conversation, and the files if you like.
- **Careful with risky commands.** Deleting a folder, throwing away uncommitted work or force-pushing
  always asks first, whatever mode you're in.
- **Fix it for me.** When something you run fails, a card says what broke in plain words and points
  at the line. One button hands it to the AI, which fixes it, runs it again and reports back.
- **Honest replies.** Each answer says how much of it was checked against your files and what was a guess.
- **Call it.** The phone button starts a voice call: talk, and it answers out loud in a lifelike voice,
  hands free, until you hang up. Hearing (whisper.cpp) and the voice (Kokoro) run on your computer;
  Settings sets them up with one button.
- **Pictures and videos.** Replies show pictures the AI saved from the web; YouTube and Vimeo links
  become cards that play when clicked. It can watch a video file as frames and read what is said.
- **Keep talking while it works.** Send a message while a command runs: the command carries on in the
  background, your message is answered, and you hear when the command finishes.
- **On your iPhone, anywhere.** Pair a phone with a code from Settings and add Comet to its Home
  Screen: it opens full screen, like an app. Through [Tailscale](https://tailscale.com) it works away
  from home too, at a private https address only your devices can reach.
- **Terminal, files and git beside the chat.** Run commands, browse the project, commit.
- **Permissions you choose.** Asks first, edits without asking, plans first, or never asks.
- **Beginner mode.** One small step at a time, programming words explained, questions with buttons.
- **Bring your own model.** Any OpenAI-compatible endpoint (OpenAI, OpenRouter, Ollama, LM Studio, vLLM,
  Strata), Anthropic's API, or a [KeSSie](https://github.com/philtimmes/KeSSie) server. Keys stay on your computer.
- **FreeLLMAPI.** Optional local gateway at `http://127.0.0.1:3001/v1`; add its unified key in Settings >
  Models. Comet keeps Ollama and Qwen 2.5 Coder 3B as the lightweight default.
- **Game Studio.** Create and build games from the Game Studio entry in Comet's sidebar. It opens
  inside the same Comet window; its renderer and local daemon are managed as background services.
  The source lives in `studio/` and needs Node.js 22.19+ and Bun 1.4.2+; the first launch installs
  its dependencies. Game Studio's provider settings are separate from Comet's coding model
  settings. The current downloadable installers do not bundle this runtime. The original source
  license and attribution are retained in `studio/LICENSE`.
- **Made for models on your computer too.** Thinking fitted to each message, fewer tools up front, the
  server's live state while it reads, and a model server that starts with Comet.

## Install

Download `Comet-<version>-Windows.exe` from the Releases page and run it. It includes
everything it needs, Python too. Linux and Raspberry Pi builds are `.tar.gz` files: unpack and run
`./Comet`.

## Run from source

Needs **Python 3.10+** (standard library only, no `pip install`) and, for the desktop window, **Node.js**.
Voice calls add the `kokoro-onnx` package, which Settings installs for you.

```bash
# in a browser
python webui.py --project path/to/your/project      # then open http://127.0.0.1:8080

# in its own window
cd desktop
npm install          # once
npm start
```

On Windows, `Comet.cmd` opens the window once `npm install` has been run.

Choose a model in Settings > Models. Comet's own data (sessions, memory, logs) lives in
`agent-workspace/` beside the code and is never committed.

Open Game Studio from Comet's left sidebar. Its first launch installs the Studio dependencies and
starts its local services automatically. The FreeLLMAPI provider is optional: run your own local
FreeLLMAPI server, then save its unified key in Comet's Models settings. Do not put keys in
`config.yaml`.

## Build the installers

```bash
cd desktop
npm run standalone   # dist/Comet-<version>-Windows.exe
npm run unix         # dist/Comet-<version>-Linux-x64.tar.gz and Raspberry Pi builds
```

Mac builds have to be made on a Mac (`npm run unix` there).

## Tests

```bash
python -m pytest tests
```

Most tests use a fake model, so no key or network is needed. `tests/test_browser_ui.py` drives the
web UI in Chrome through Playwright.

## How it is put together

| Where | What |
|---|---|
| `webui.py`, `webui/` | The app: a stdlib HTTP server and the page (`webui/static`), sessions, models, terminal, files, git, Fix it |
| `desktop/` | The Electron window and the installer scripts |
| `agent.py`, `coder/` | The tool-calling loop and the coding tools: read, search, edit, run, todos, plan mode, MCP, LSP, worktrees, sandbox |
| `tools/` | The tool registry with its approval gate, web search and the browser |
| `context/`, `condense.py`, `cases/`, `speculation/` | Keeping the conversation within the model's memory, shortening long tool output, learning from past sessions |
| `skills/`, `commands/`, `agents/` | Playbooks, slash commands and helper agents, as Markdown files |
| `hooks.py`, `hooks/examples/` | Your own scripts run before or after tools |
| `codekb/` | Code knowledge: headers, SDK docs and build checks for the projects you work on |
| `kernel/` | The Logic lab, and the checker behind each reply's "Checked … against your files" line |
| `doctor.py` | Comet's own wiring checks |
| `tests/` | The tests |

## Credits

**[KeSSie](https://github.com/philtimmes/KeSSie)** is Phil Timmes' long-context serving layer: it keeps a
whole conversation and recalls the parts that matter while the model is answering, so a model can
work with far more than fits in its usual context. Comet can use a KeSSie server as its model
(`kessie_client.py` talks to it over HTTP and contains none of KeSSie's code). Have a look at
[github.com/philtimmes/KeSSie](https://github.com/philtimmes/KeSSie) to learn more about what Phil has built.

## License

Public domain, under [the Unlicense](LICENSE): do whatever you like with it.
