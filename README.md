# Comet

[![Tests](https://github.com/AnkitYuva/Comet-App/actions/workflows/tests.yml/badge.svg)](https://github.com/AnkitYuva/Comet-App/actions/workflows/tests.yml)
[![Download](https://img.shields.io/github/v/release/AnkitYuva/Comet-App?label=download)](https://github.com/AnkitYuva/Comet-App/releases/latest)
[![License](https://img.shields.io/github/license/AnkitYuva/Comet-App)](LICENSE)
[![Discord](https://img.shields.io/discord/1234567890?label=Discord&logo=discord&logoColor=white)](https://discord.gg/TkrgvGQ2Zc)

**Comet** is an open-source, local-first AI Game Studio — a desktop application that lets you build, code, test, and publish games entirely with AI assistance. Describe your game in plain language, and Comet handles the architecture, code generation, asset management, testing, and deployment.

---

## 🎮 What is Comet?

Comet combines a powerful AI coding agent with a full game development environment in one seamless desktop app. Whether you're building a simple 2D platformer, a multiplayer card game, or a complex 3D experience, Comet takes you from idea to playable game — no coding experience required.

### Key Capabilities

| Feature | Description |
|---------|-------------|
| **🤖 AI Coding Agent** | Powered by Pi agent — describe your game in plain words, Comet designs, codes, tests, and fixes it |
| **🎨 Visual Game Editor** | Infinite canvas for design docs, images, video, 3D models, animation, voices, SFX, and music |
| **🔌 Plugin System** | Extend with Godot, Unity, Unreal, Blender, Aseprite, Tiled, WeChat Mini Games, and more |
| **👥 Multiplayer Ready** | Built-in rooms, authentication, saves, leaderboards — no server setup needed |
| **🔒 Local-First & Private** | Your projects and API keys never leave your machine; works fully offline |
| **🧠 Bring Your Own Model** | 40+ providers (OpenAI, Anthropic, Ollama, LM Studio, OpenRouter, etc.) + external agents via MCP |
| **📦 One-Click Publish** | Instant web builds, shareable links, community gallery |

---

## 🚀 Quick Start

### Prerequisites
- **Bun 1.4.2+** — `curl -fsSL https://bun.sh/install | bash`
- **Node.js 22.19+** — [nodejs.org](https://nodejs.org)

### Development Setup
```bash
# Clone the repository
git clone https://github.com/AnkitYuva/Comet-App.git
cd Comet-App/studio

# Install dependencies (uses bun.lock for reproducible installs)
bun install --frozen-lockfile

# Start development server with hot reload
bun run dev
# → Opens http://localhost:43120

# Or run the Electron desktop app
bun run dev:desktop
```

### Build Installers
```bash
cd studio/desktop
bun run standalone   # Windows: dist/Comet-<version>-Windows.exe
bun run unix         # Linux: dist/Comet-<version>-Linux-x64.tar.gz, Raspberry Pi builds
```
> macOS builds must be made on a Mac (`bun run unix` there).

---

## 🏗 Architecture Overview

```
┌─────────────────────────────────────────────────────────────────┐
│                      Comet Desktop App (Electron)               │
│  ┌──────────────────┐         ┌─────────────────────────────┐  │
│  │   Renderer UI    │ ◄──────► │       Daemon Server         │  │
│  │  (React + Vite)  │         │    (Fastify + TypeScript)   │  │
│  └──────────────────┘         └──────────────┬──────────────┘  │
│                                              │                  │
│                    ┌─────────────────────────┼──────────────┐  │
│                    ▼                         ▼              ▼  │
│           ┌───────────────┐          ┌──────────────┐ ┌──────────┐
│           │  AI Layer     │          │ Game Studio  │ │ Runtime  │
│           │ ┌───────────┐ │          │ ┌──────────┐ │ │┌────────┐│
│           │ │Pi Coding  │ │          │ │Plugin Sys│ │ ││QuickJS ││
│           │ │Agent      │ │          │ │(Godot,   │ │ ││Sandbox ││
│           │ └───────────┘ │          │ │Unity... )│ │ │└────────┘│
│           │ ┌───────────┐ │          │ ├──────────┤ │ │┌────────┐│
│           │ │40+ Model  │ │          │ │Asset     │ │ ││LSP     ││
│           │ │Providers  │ │          │ │Canvas    │ │ ││(TS/Py/ ││
│           │ └───────────┘ │          │ ├──────────┤ │ ││ Lua)   ││
│           │ ┌───────────┐ │          │ │Multiplayer│ │ │└────────┘│
│           │ │External   │ │          │ │(Colyseus)│ │ │┌────────┐│
│           │ │Agents/MCP │ │          │ └──────────┘ │ ││Git     ││
│           │ └───────────┘ │          └──────────────┘ │ │└────────┘│
│           └───────────────┘                            └──────────┘
└─────────────────────────────────────────────────────────────────┘
```

### Core Components

| Directory | Purpose |
|-----------|---------|
| `studio/src/daemon/` | Fastify HTTP server, plugin system, WebSocket handling |
| `studio/src/renderer/` | React 19 UI, Vite, Shadow DOM plugin components |
| `studio/src/plugins/` | Plugin API, Godot/Unity/Unreal/Blender integrations |
| `studio/src/multiplayer/` | Colyseus rooms, WebRTC, auth, leaderboards |
| `studio/scripts/` | Build scripts, test runners, desktop runtime prep |
| `studio/test/` | Unit, integration, and ablation tests |
| `desktop/` | Electron main process, NSIS installer, auto-updater |

---

## 🎯 Game Studio Features

### AI-Powered Development
- **Natural Language → Code**: "Make a 2D platformer with coins and enemies" → complete Phaser 3 game
- **Auto-Fix Loop**: Comet runs your game, detects errors, proposes fixes, re-runs, verifies
- **Asset Generation**: AI creates sprites, sounds, levels, dialogue via integrated tools

### Visual Canvas
- **Infinite 2D/3D Canvas**: Drag-drop images, videos, 3D models (GLTF), audio
- **Animation Timeline**: Keyframe animations for sprites, particles, UI
- **Design Docs**: Markdown-based specs that stay in sync with code

### Plugin Ecosystem
| Plugin | Engine/Tool | Capabilities |
|--------|-------------|--------------|
| `@comet/plugin-godot` | Godot 4 | Scene import, GDScript gen, export |
| `@comet/plugin-unity` | Unity 2022+ | Prefab generation, C# scripts, build |
| `@comet/plugin-unreal` | Unreal 5 | Blueprint assist, C++ snippets |
| `@comet/plugin-blender` | Blender 4.x | Model import, rigging, animation export |
| `@comet/plugin-aseprite` | Aseprite | Sprite sheets, palette, animation |
| `@comet/plugin-tiled` | Tiled | Tilemaps, object layers, collision |

### Multiplayer (Built-in)
- **Rooms**: Create/join lobbies, matchmaking
- **Auth**: Anonymous, email, OAuth (Google, GitHub, Discord)
- **Persistence**: Automatic save/load, cloud sync optional
- **Leaderboards**: Global, friends, custom categories
- **WebRTC**: Peer-to-peer for low-latency action games

---

## 🛠 Tech Stack

| Layer | Technologies |
|-------|--------------|
| **Runtime** | Bun 1.4+, Node.js 22+, Electron 30+ |
| **Language** | TypeScript 5.5 (strict), ESM, NodeNext modules |
| **Backend** | Fastify, WebSocket, Server-Sent Events |
| **Frontend** | React 19, Vite 5, Tailwind CSS, Lexical editor |
| **Game Engine** | Phaser 3.80, Three.js r160 |
| **Multiplayer** | Colyseus 0.15, WebRTC (simple-peer) |
| **Sandbox** | QuickJS (secure code execution) |
| **Language Server** | TypeScript, Python (pyright), Lua (lua-ls) |
| **Testing** | Vitest, Playwright, custom ablation harness |
| **Installer** | NSIS (Windows), tar.gz (Linux), DMG (macOS) |
| **CI/CD** | GitHub Actions (Node 24, Bun, Electron Builder) |

---

## 📁 Project Structure

```
Comet-App/
├── studio/                          # Game Studio (main application)
│   ├── src/
│   │   ├── daemon/                  # Fastify server, plugins, IPC
│   │   ├── renderer/                # React UI, components, hooks
│   │   ├── plugins/                 # Plugin system, engine integrations
│   │   ├── multiplayer/             # Colyseus, WebRTC, auth, leaderboards
│   │   ├── sandbox/                 # QuickJS secure execution
│   │   └── shared/                  # Types, utilities, constants
│   ├── scripts/                     # Build, test, runtime scripts
│   ├── test/                        # Unit, integration, e2e tests
│   ├── patches/                     # Dependency patches (pi-ai, app-builder-lib)
│   ├── build/                       # NSIS installer, electron-builder config
│   ├── packages/
│   │   └── create-comet-plugin/     # Plugin scaffolding CLI
│   ├── bun.lock                     # Lockfile (reproducible installs)
│   └── package.json
├── desktop/                         # Electron desktop wrapper
│   ├── main.ts                      # Main process entry
│   ├── preload.ts                   # Secure IPC bridge
│   ├── installer.nsh                # NSIS installer script
│   └── package.json
├── README.md                        # This file
├── README.html                      # Interactive animated README
├── LICENSE                          # Apache 2.0
└── .github/
    └── workflows/                   # CI/CD pipelines
```

---

## 🔧 Configuration

### Environment Variables (`studio/.env`)
```bash
# AI Providers (add your keys in Settings UI instead)
ANTHROPIC_API_KEY=
OPENAI_API_KEY=
OPENROUTER_API_KEY=
GEMINI_API_KEY=

# Multiplayer
COMET_MULTIPLAYER_ENABLED=true
COLYSEUS_PRESENCE_HEARTBEAT=5000

# Game Services
COMET_GAME_SERVICE_URL=http://localhost:43119
COMET_FFMPEG_PATH=/usr/bin/ffmpeg

# Data Directories
COMET_DATA_DIR=./data
COMET_CLOUD_ROOT=./cloud

# Telemetry (opt-in)
COMET_TELEMETRY_ENABLED=false
```

### Settings UI
All configuration is managed through **Settings → Models** in the app:
- Add/remove model providers
- Set default models per task (coding, chat, vision, audio)
- Configure MCP servers for external agents
- Enable/disable Game Studio, Multiplayer, Voice

---

## 🧪 Testing

```bash
cd studio

# Unit & integration tests
bun test

# Type checking
bun run typecheck

# Linting
bun run lint

# Ablation tests (model behavior verification)
bun run test:ablation

# E2E browser tests (Playwright)
bun run test:e2e

# Desktop smoke test (Electron + NSIS)
bun run test:desktop
```

---

## 📦 Creating Plugins

```bash
# Scaffold a new plugin
bunx create-comet-plugin my-plugin

# Structure created:
my-plugin/
├── src/
│   ├── index.ts           # Plugin entry point
│   ├── manifest.ts        # Plugin metadata, capabilities
│   ├── commands/          # Slash commands
│   ├── components/        # React components (Shadow DOM)
│   └── hooks/             # Daemon/renderer hooks
├── package.json
├── tsconfig.json
└── README.md
```

See [Plugin Authoring Guide](docs/plugins/authoring.md) for full documentation.

---

## 🤝 Contributing

1. Fork the repository
2. Create a feature branch: `git checkout -b feature/amazing-feature`
3. Make your changes with tests
4. Run `bun run typecheck && bun test` in `studio/`
5. Submit a PR with a clear description

See [CONTRIBUTING.md](CONTRIBUTING.md) for detailed guidelines.

---

## 📄 License

**Apache 2.0** — see [LICENSE](LICENSE) for details.

> **Note**: The Game Studio (`studio/`) retains its original license attribution in `studio/LICENSE`. The desktop wrapper (`desktop/`) and root project are Apache 2.0.

---

## 🔗 Links

- **GitHub**: [AnkitYuva/Comet-App](https://github.com/AnkitYuva/Comet-App)
- **Releases**: [Latest Download](https://github.com/AnkitYuva/Comet-App/releases/latest)
- **Issues**: [Bug Reports & Feature Requests](https://github.com/AnkitYuva/Comet-App/issues)
- **Discussions**: [Community Forum](https://github.com/AnkitYuva/Comet-App/discussions)
- **Discord**: [Join the Community](https://discord.gg/TkrgvGQ2Zc)
- **Documentation**: [Wiki](https://github.com/AnkitYuva/Comet-App/wiki)

---

## 🙏 Acknowledgments

- **Pi Coding Agent** ([@earendil-works/pi-coding-agent](https://github.com/earendil-works/pi-coding-agent)) — the AI brain behind Comet
- **Colyseus** — authoritative multiplayer framework
- **Phaser 3** — fast 2D game engine
- **Three.js** — 3D graphics in the browser
- **QuickJS** — lightweight secure JavaScript sandbox
- **Electron** — cross-platform desktop apps
- **Bun** — fast JavaScript runtime & package manager
- **All open-source contributors** who make this possible

---

**Built with ❤️ by AnkitYuva** — *Your ideas, coded by AI, played by everyone.*