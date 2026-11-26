# Comet + comet + freellmapi Merge Implementation Plan

## Architecture Overview

```
┌─────────────────────────────────────────────────────────────────┐
│                    Comet Desktop (Electron)                      │
│  ┌───────────────────────────────────────────────────────────┐  │
│  │                  Python Backend (webui.py)                 │  │
│  │  ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌──────────────┐  │  │
│  │  │ Providers│ │  Models  │ │  MCP     │ │  freellmapi  │  │  │
│  │  │ Manager  │ │ Manager  │ │ Server   │ │  Client      │  │  │
│  │  └──────────┘ └──────────┘ └──────────┘ └──────────────┘  │  │
│  │        │           │           │              │            │  │
│  │        └───────────┼───────────┼──────────────┘            │  │
│  │                    ▼           ▼                            │  │
│  │         ┌─────────────────────────┐                         │  │
│  │         │   Unified Provider API  │                         │  │
│  │         │  (OpenAI-compatible)    │                         │  │
│  │         └─────────────────────────┘                         │  │
│  └───────────────────────────────────────────────────────────┘  │
│                              │                                   │
│                              ▼                                   │
│  ┌───────────────────────────────────────────────────────────┐  │
│  │              React/TypeScript Frontend (Vite)              │  │
│  │  ┌─────────────┐ ┌─────────────┐ ┌─────────────────────┐  │  │
│  │  │ Chat/Editor │ │ Model Mgmt  │ │ Plugin/Tools/UI     │  │  │
│  │  │ Components  │ │ (from       │ │ (from comet)     │  │  │
│  │  │             │ │  comet)  │ │                     │  │  │
│  │  └─────────────┘ └─────────────┘ └─────────────────────┘  │  │
│  └───────────────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────────┘
                              │
          ┌───────────────────┼───────────────────┐
          ▼                   ▼                   ▼
┌──────────────────┐ ┌──────────────┐ ┌──────────────────┐
│  llama-server    │ │   Ollama     │ │   LM Studio      │
│  (llama.cpp)     │ │  (port 11434)│ │  (port 1234)     │
└──────────────────┘ └──────────────┘ └──────────────────┘
                              │
                              ▼
                    ┌──────────────────┐
                    │   freellmapi     │
                    │  (proxy server)  │
                    └──────────────────┘
```

## Phase 1: Backend Core (Python)

### 1.1 Extended Providers System (`webui/providers.py`)
- Add provider types: `managed`, `custom`, `local`, `plugin`, `freellmapi`
- Support for comet's provider contract (from `/tmp/comet/src/shared/contracts.ts`)
- freellmapi integration as a special provider type
- Key management via Windows Credential Manager (keystore.py)

### 1.2 Extended Local Models (`webui/models.py`)
- Add Ollama provider (detect at localhost:11434, list models via `/api/tags`)
- Add LM Studio provider (detect at localhost:1234, list models via `/v1/models`)
- Keep existing llama-server/llama.cpp support
- Unified "local model runner" abstraction

### 1.3 freellmapi Client (`webui/freellmapi_client.py`) - NEW
- HTTP client to communicate with freellmapi server
- Health checking, catalog sync, model listing
- Key management integration

### 1.4 freellmapi Server Integration (`webui/freellmapi_server.py`) - NEW
- Launch freellmapi Node.js server as subprocess
- Manage its lifecycle (start/stop/restart)
- Configuration via environment variables

### 1.5 New API Routes (`webui/app.py`)
- `/api/providers/*` - Full CRUD for all provider types
- `/api/local-models/*` - Ollama, LM Studio, llama-server management
- `/api/freellmapi/*` - freellmapi server control and status

## Phase 2: Frontend (React/TypeScript)

### 2.1 Build Setup
- Add Vite + React + TypeScript to `webui/` 
- Tailwind CSS for styling (matching comet)
- Build outputs to `webui/static/` for Electron to serve

### 2.2 Core Components (from comet)
- Provider management UI (`ModelsSettings.tsx` equivalent)
- Model selection with capability filters
- Local model runners (Ollama, LM Studio, llama.cpp)
- Plugin management UI
- Chat interface with canvas editors (asset-canvas, code editor)

### 2.3 Comet-Specific Components
- Settings integration with Python backend
- Workspace/session management
- MCP server management UI

## Phase 3: Desktop Packaging

### 3.1 Electron Updates (`desktop/main.js`)
- Launch freellmapi server alongside Python backend
- Bundle Node.js runtime for freellmapi
- Bundle Python runtime (existing)
- Handle multiple backend processes

### 3.2 NSIS Installer (`desktop/installer.nsi`)
- Include freellmapi server files
- Include Node.js runtime
- Include Python runtime
- Register protocol handlers
- Auto-update support

### 3.3 Build Scripts (`desktop/scripts/`)
- `make-installer.js` - Build Windows installer with all components
- `make-standalone.js` - Standalone portable build

## Phase 4: VS Code Integration

### 4.1 MCP Server
- Expose Comet's provider system via MCP
- Allow VS Code to use Comet's models through MCP tools
- Compatible with GitHub Copilot / VS Code AI

## Implementation Order

1. **Backend: Extended Providers** - Core provider types and management
2. **Backend: Local Models** - Ollama, LM Studio, llama.cpp unified
3. **Backend: freellmapi Client/Server** - Integration with proxy
4. **Backend: API Routes** - REST endpoints for frontend
5. **Frontend: Build Setup** - Vite + React + TypeScript
6. **Frontend: Provider Management UI** - Port from comet
7. **Frontend: Chat/Editor UI** - Port from comet
8. **Desktop: Electron Integration** - Multi-process management
9. **Desktop: Installer** - NSIS with all dependencies
10. **Testing & Polish** - End-to-end verification

## Key Files to Create/Modify

### New Files:
- `webui/freellmapi_client.py`
- `webui/freellmapi_server.py`
- `webui/local_runners/` (package for Ollama, LM Studio, llama.cpp)
- `webui/vite.config.ts`
- `webui/package.json`
- `webui/src/` (React app)
- `desktop/scripts/bundle-freellmapi.js`

### Modified Files:
- `webui/providers.py` - Extended provider types
- `webui/models.py` - Ollama/LM Studio support
- `webui/app.py` - New API routes
- `webui/config.py` - Config for freellmapi
- `desktop/main.js` - Launch freellmapi
- `desktop/package.json` - New build scripts
- `desktop/installer.nsi` - Include freellmapi
- `config.yaml` - New settings