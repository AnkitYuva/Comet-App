# Comet Integration Test Plan

Comprehensive test plan covering 8 critical areas for the Comet AI code editor.

## Table of Contents
1. [Unit Tests: providers.py](#1-unit-tests-providerspy)
2. [Unit Tests: models.py](#2-unit-tests-modelspy)
3. [Unit Tests: freellmapi_client.py](#3-unit-tests-freellmapi_clientpy)
4. [Unit Tests: local_models.py](#4-unit-tests-local_modelspy)
5. [API Integration Tests](#5-api-integration-tests)
6. [Frontend Component Tests](#6-frontend-component-tests)
7. [E2E Tests](#7-e2e-tests)
8. [Installer Tests](#8-installer-tests)

---

## 1. Unit Tests: providers.py

**Target:** `webui/providers.py` (Providers class - 1216 lines)

### Test File Structure
```
tests/unit/
├── test_providers_unit.py          # Core provider logic
├── test_providers_keystore.py      # Key management
├── test_providers_local_runner.py  # Local runner lifecycle
├── test_providers_health.py        # Health monitoring
├── test_providers_freellmapi.py    # freellmapi provider
└── conftest.py                     # Shared fixtures
```

### 1.1 Provider CRUD Operations (`test_providers_unit.py`)

| Test ID | Scenario | Expected |
|---------|----------|----------|
| PROV-001 | `save()` adds managed provider (OpenAI, Anthropic, etc.) | Provider saved to config, returns provider dict |
| PROV-002 | `save()` adds custom provider with base_url/models | Custom provider stored, models parsed |
| PROV-003 | `save()` adds local provider (Ollama/LM Studio/llama.cpp) | Local runner config created, runner tracked |
| PROV-004 | `save()` adds freellmapi provider | freellmapi config generated, server managed |
| PROV-005 | `save()` adds plugin provider | Plugin provider stored with custom config |
| PROV-006 | `remove()` deletes added provider | Provider removed from config, key deleted |
| PROV-007 | `remove()` refuses to delete config.yaml providers | Returns error, provider persists |
| PROV-008 | Duplicate provider name rejected | 400 error on save |
| PROV-009 | Invalid base_url rejected (file://, localhost only for local) | 400 error |
| PROV-010 | Provider name validation (no spaces, special chars) | 400 error on invalid |
| PROV-011 | Provider list returns all with metadata | Includes custom, key hint, models |
| PROV-012 | Config snapshot includes providers.json merge | App providers override config.yaml |

**Fixtures:**
- `providers_instance`: Fresh Providers instance with temp workspace
- `mock_config`: Config with known providers
- `temp_workspace`: Temporary directory for file operations

### 1.2 Key Management (`test_providers_keystore.py`)

| Test ID | Scenario | Expected |
|---------|----------|----------|
| KEY-001 | `key_status()` returns source (stored/env/none) | Correct source enum |
| KEY-002 | `set_key()` stores in keystore (Windows Credential Manager) | Key retrievable, not in config file |
| KEY-003 | `delete_key()` removes from keystore | Key no longer retrievable |
| KEY-004 | Environment variable takes precedence over stored | Env key returned |
| KEY-005 | Key hint shows last 4 chars only | "…6789" format |
| KEY-006 | Moving provider base_url clears associated key | Old key deleted |
| KEY-007 | Invalid key format rejected (spaces, empty) | 400 error |
| KEY-008 | Unknown provider key operations return 404 | 404 error |
| KEY-009 | Paired phone cannot set/delete keys | 403 forbidden |
| KEY-010 | Key survives app restart | Key retrievable after reload |

**Fixtures:**
- `keystore_memory`: In-memory keystore for testing
- `env_with_key`: Mock environment with API keys

### 1.3 Local Runner Lifecycle (`test_providers_local_runner.py`)

| Test ID | Scenario | Expected |
|---------|----------|----------|
| LRN-001 | `start_local_provider("ollama")` launches Ollama on 11434 | Process started, health check passes |
| LRN-002 | `start_local_provider("lmstudio")` launches LM Studio on 1234 | Process started, health check passes |
| LRN-003 | `start_local_provider("llamacpp")` launches llama-server on 8090 | Process started, router mode ready |
| LRN-004 | `stop_local_provider()` terminates process | Process killed, port freed |
| LRN-005 | Duplicate start returns existing process | No new process spawned |
| LRN-006 | Health check detects runner responsiveness | Returns healthy/unhealthy |
| LRN-007 | Auto-restart on crash (health monitoring) | Process restarted |
| LRN-008 | Model pull action (Ollama) | Pull initiated, progress tracked |
| LRN-009 | Model pull action (LM Studio) | Pull initiated via LM Studio API |
| LRN-010 | llama.cpp router model swap | Model swapped on request |

**Fixtures:**
- `mock_ollama_server`: HTTP server mocking Ollama API
- `mock_lmstudio_server`: HTTP server mocking LM Studio API
- `mock_llamacpp_server`: HTTP server mocking llama.cpp API

### 1.4 Health Monitoring (`test_providers_health.py`)

| Test ID | Scenario | Expected |
|---------|----------|----------|
| HLT-001 | `start_health_monitoring()` begins periodic checks | Background task running |
| HLT-002 | `stop_health_monitoring()` stops checks | Task cancelled |
| HLT-003 | Unhealthy provider triggers callback | Alert fired |
| HLT-004 | Health check interval configurable | Respects config |
| HLT-005 | Multiple providers monitored independently | Each tracked separately |
| HLT-006 | Health status includes provider details | Models, latency, error |

### 1.5 freellmapi Provider (`test_providers_freellmapi.py`)

| Test ID | Scenario | Expected |
|----------------|----------|----------|
| FLA-001 | `save_freellmapi()` generates config with all providers | Config.json created |
| FLA-002 | `start_freellmapi()` launches Node.js server | Process running on port 3000 |
| FLA-003 | Health check via freellmapi client | Returns provider status |
| FLA-004 | Catalog sync fetches models from all providers | Merged catalog returned |
| FLA-005 | Provider-specific status endpoint | Per-provider health |
| FLA-006 | Server restart preserves config | Config reloaded |
| FLA-007 | Stop freellmapi terminates server | Process killed |

---

## 2. Unit Tests: models.py

**Target:** `webui/models.py` (1411 lines - LocalModelRunner, LocalRunners, CATALOG, fit analysis, downloads)

### Test File Structure
```
tests/unit/
├── test_models_catalog.py          # CATALOG, merging, fit analysis
├── test_models_runners.py          # Ollama/LMStudio/LlamaServer runners
├── test_models_download.py         # Resumable downloads, checksums
├── test_models_llamacpp.py         # llama-server router, command gen
└── conftest.py
```

### 2.1 Catalog Merging (`test_models_catalog.py`)

| Test ID | Scenario | Expected |
|---------|----------|----------|
| CAT-001 | `CATALOG` loads built-in model metadata | All models have id, name, size, params |
| CAT-002 | `get_model_catalog()` merges local + remote | Unified model list |
| CAT-003 | Local runner models appear in catalog | Ollama/LM Studio models listed |
| CAT-004 | freellmapi models merged with local | No duplicates, provider tagged |
| CAT-005 | Model metadata includes capabilities | vision, tools, reasoning flags |
| CAT-006 | Custom models from providers.json included | User-added models visible |

### 2.2 Fit Analysis (`test_models_catalog.py`)

| Test ID | Scenario | Expected |
|---------|----------|----------|
| FIT-001 | `fit()` places small dense model on GPU | `placement: "gpu", layers: -1` |
| FIT-002 | `fit()` places large dense model split GPU/CPU | `placement: "split", layers: N` |
| FIT-003 | `fit()` places MoE model with expert offload | `placement: "split", experts_on_gpu: N` |
| FIT-004 | `fit()` returns CPU-only when no GPU | `placement: "cpu"` |
| FIT-005 | `fit()` respects VRAM limit config | Doesn't exceed configured VRAM |
| FIT-006 | `fit()` handles unknown model gracefully | Returns safe defaults |
| FIT-007 | Quantization levels affect fit (iq3_s, q4_k_m, etc.) | Smaller quant = more GPU layers |

### 2.3 Model Download (`test_models_download.py`)

| Test ID | Scenario | Expected |
|---------|----------|----------|
| DL-001 | `download()` streams from HuggingFace | File written to cache dir |
| DL-002 | Resumable download continues from partial | Range header used, file completed |
| DL-003 | SHA256 checksum verified on completion | Mismatch raises error |
| DL-004 | Progress callback reports bytes downloaded | Callback fired periodically |
| DL-005 | Cancel download cleans up partial file | File removed, no orphan |
| DL-006 | Multiple concurrent downloads managed | Semaphore limits concurrency |
| DL-007 | Retry on transient network errors | Exponential backoff |
| DL-008 | Model variants (main, quantized) selectable | Correct repo/revision fetched |

### 2.4 Local Runners (`test_models_runners.py`)

| Test ID | Scenario | Expected |
|---------|----------|----------|
| RUN-001 | `OllamaRunner.start()` launches ollama serve | Process on 11434 |
| RUN-002 | `OllamaRunner.pull_model()` streams progress | Model appears in list |
| RUN-003 | `LMStudioRunner.start()` launches LM Studio CLI | Process on 1234 |
| RUN-004 | `LMStudioRunner.load_model()` loads via API | Model ready for inference |
| RUN-005 | `LlamaServerRunner.start()` launches llama-server | Router mode on 8090 |
| RUN-006 | `LlamaServerRunner.router_load()` swaps model | New model active |
| RUN-007 | `LocalRunners.get_runner()` returns correct type | Runner instance by name |
| RUN-008 | Runner stop cleans up processes | No zombies |
| RUN-009 | Runner health check via /v1/models | Responds with model list |
| RUN-010 | Multiple runners coexist | Independent ports |

### 2.5 llama.cpp Router (`test_models_llamacpp.py`)

| Test ID | Scenario | Expected |
|---------|----------|----------|
| LLR-001 | `command()` generates correct llama-server args | Includes --port, --model, --ctx-size |
| LLR-002 | Router mode: multiple --model flags | All models loaded |
| LLR-003 | Model swap via POST /v1/internal/model | Returns 200, model active |
| LLR-004 | GPU layer allocation per model | `--gpu-layers` per model |
| LLR-005 | Context size per model configurable | `--ctx-size` respected |
| LLR-006 | Draft model for speculative decoding | `--draft-model` arg |
| LLR-007 | Server metrics endpoint /metrics | Returns engine, live, requests |

---

## 3. Unit Tests: freellmapi_client.py

**Target:** `webui/freellmapi_client.py` (FreellmapiClient, FreellmapiServer)

### Test File Structure
```
tests/unit/
├── test_freellmapi_client.py       # Client HTTP operations
├── test_freellmapi_server.py       # Server lifecycle management
└── conftest.py
```

### 3.1 Client Operations (`test_freellmapi_client.py`)

| Test ID | Scenario | Expected |
|---------|----------|----------|
| FLC-001 | `health_check()` returns healthy status | `{status: "healthy", providers: [], models: []}` |
| FLC-002 | `health_check()` handles server down | `{status: "unhealthy", providers: [], models: []}` |
| FLC-003 | `health_check()` includes auth header | Authorization: Bearer sent |
| FLC-004 | `list_models()` returns transformed models | `[{id, name, provider, capabilities}]` |
| FLC-005 | `list_models(provider=X)` filters by provider | Only X's models returned |
| FLC-006 | `chat_completion()` sends correct payload | model, messages, stream |
| FLC-007 | `chat_completion(stream=True)` returns async generator | Yields chunks |
| FLC-008 | `chat_completion()` handles HTTP errors | RuntimeError with status |
| FLC-009 | `sync_catalog()` refreshes and caches catalog | Cache updated, fresh data |
| FLC-010 | `get_provider_status()` queries per-provider endpoint | Provider-specific health |
| FLC-011 | Cache TTL respected (5 min default) | Stale cache refreshed |
| FLC-012 | Thread-safe cache access | Concurrent calls safe |

### 3.2 Server Management (`test_freellmapi_server.py`)

| Test ID | Scenario | Expected |
|---------|----------|----------|
| FLS-001 | `ensure_installed()` detects existing install | Returns installed=True |
| FLS-002 | `install()` clones repo and npm installs | node_modules created |
| FLS-003 | `install()` fails gracefully without git/npm | Error returned |
| FLS-004 | `generate_config()` creates default config.json | All providers configured |
| FLS-005 | `generate_config(providers_config)` merges user config | User overrides applied |
| FLS-006 | `start()` launches server process | Process running, health passes |
| FLS-007 | `start()` waits for ready (30 retries) | Returns running state |
| FLS-008 | `start()` returns error if install failed | Error state |
| FLS-009 | `stop()` terminates process gracefully | Process killed, state stopped |
| FLS-010 | `restart()` stops then starts | New process, config reloaded |
| FLS-011 | `status()` returns current state | Running/stopped/exited |
| FLS-012 | `status()` includes health check | Health embedded |

---

## 4. Unit Tests: local_models.py (local runner detection)

**Note:** Local model detection logic is in `models.py` (LocalRunners, runners). This section covers the detection/start/stop/pull operations tested via the runner classes.

### Test File Structure
```
tests/unit/
├── test_local_detection.py         # Binary detection, version checks
├── test_local_lifecycle.py         # Start/stop/pull integration
└── conftest.py
```

### 4.1 Binary Detection (`test_local_detection.py`)

| Test ID | Scenario | Expected |
|---------|----------|----------|
| DET-001 | `LocalRunners.detect_ollama()` finds ollama in PATH | Returns path or None |
| DET-002 | `LocalRunners.detect_lmstudio()` finds LM Studio CLI | Returns path or None |
| DET-003 | `LocalRunners.detect_llamacpp()` finds llama-server | Returns path or None |
| DET-004 | Detection checks version compatibility | Min version enforced |
| DET-005 | Windows: checks common install locations | Program Files, AppData |
| DET-006 | Missing binary returns None gracefully | No exception |

### 4.2 Start/Stop/Pull (`test_local_lifecycle.py`)

| Test ID | Scenario | Expected |
|---------|----------|----------|
| LIF-001 | Ollama start -> health check -> model pull -> chat | Full flow works |
| LIF-002 | LM Studio start -> load model -> chat | Full flow works |
| LIF-003 | llama.cpp start (router) -> load 2 models -> swap -> chat | Router mode works |
| LIF-004 | Stop Ollama -> port freed -> restart works | Clean restart |
| LIF-005 | Pull model during active chat -> model available | No disruption |
| LIF-006 | Pull large model -> progress tracked -> checksum verified | Reliable download |
| LIF-007 | Concurrent pull + chat handled | No deadlock |
| LIF-008 | Crash during pull -> cleanup -> retry | Recovery works |

---

## 5. API Integration Tests

**Target:** REST API endpoints in `webui/app.py`, `webui/server.py`

### Test File Structure
```
tests/integration/
├── api/
│   ├── test_providers_api.py       # /api/providers/*
│   ├── test_chat_api.py            # /api/chat, /api/chat/stream
│   ├── test_models_api.py          # /api/models, /api/models/catalog
│   ├── test_sessions_api.py        # /api/sessions/*
│   ├── test_settings_api.py        # /api/settings
│   └── conftest.py                 # Test server, auth
```

### 5.1 Provider Endpoints (`test_providers_api.py`)

| Test ID | Endpoint | Method | Scenario | Expected |
|---------|----------|--------|----------|----------|
| API-P-001 | `/api/providers` | GET | List all providers | 200, array with metadata |
| API-P-002 | `/api/providers` | POST | Add custom provider | 201, provider saved |
| API-P-003 | `/api/providers` | POST | Add managed provider (OpenAI) | 201, key_status=none |
| API-P-004 | `/api/providers` | POST | Add local provider (Ollama) | 201, runner tracked |
| API-P-005 | `/api/providers` | POST | Add freellmapi provider | 201, server config generated |
| API-P-006 | `/api/providers/{name}` | DELETE | Remove custom provider | 200, key deleted |
| API-P-007 | `/api/providers/{name}` | DELETE | Remove config provider | 404/403 |
| API-P-008 | `/api/providers/{name}/key` | POST | Set API key | 200, key stored |
| API-P-009 | `/api/providers/{name}/key` | DELETE | Delete API key | 200, key removed |
| API-P-010 | `/api/providers/{name}/key` | GET | Get key status | 200, {source, hint} |
| API-P-011 | `/api/providers/{name}/health` | GET | Health check | 200, {status, latency} |
| API-P-012 | `/api/providers/{name}/models` | POST | Trigger model pull (local) | 202, pull started |
| API-P-013 | `/api/providers/freellmapi/start` | POST | Start freellmapi server | 200, server running |
| API-P-014 | `/api/providers/freellmapi/stop` | POST | Stop freellmapi server | 200, server stopped |
| API-P-015 | `/api/providers/freellmapi/sync` | POST | Sync catalog | 200, catalog updated |

### 5.2 Chat Completions (`test_chat_api.py`)

| Test ID | Endpoint | Method | Scenario | Expected |
|---------|----------|--------|----------|----------|
| API-C-001 | `/api/chat` | POST | Non-streaming completion | 200, {choices: [...]} |
| API-C-002 | `/api/chat/stream` | POST | Streaming completion (SSE) | 200, text/event-stream |
| API-C-003 | `/api/chat` | POST | With tools, tool calls returned | tool_calls in response |
| API-C-004 | `/api/chat` | POST | With images (vision models) | Image processed |
| API-C-005 | `/api/chat` | POST | KeSSie provider (conversation_id) | Memory maintained |
| API-C-006 | `/api/chat` | POST | Local provider (Ollama) | Response from local |
| API-C-007 | `/api/chat` | POST | freellmapi provider | Routed through proxy |
| API-C-008 | `/api/chat` | POST | Invalid provider | 400/404 |
| API-C-009 | `/api/chat` | POST | Missing API key | 401, key required |
| API-C-010 | `/api/chat` | POST | Model not found | 404 |
| API-C-011 | `/api/chat` | POST | Reasoning effort parameter | Effort applied |
| API-C-012 | `/api/chat/stream` | POST | Stream cancellation | Connection closed cleanly |

### 5.3 Model Catalog (`test_models_api.py`)

| Test ID | Endpoint | Method | Scenario | Expected |
|---------|----------|--------|----------|----------|
| API-M-001 | `/api/models/catalog` | GET | Full merged catalog | 200, all models |
| API-M-002 | `/api/models/catalog` | GET | Filter by provider | Provider's models only |
| API-M-003 | `/api/models/catalog` | GET | Filter by capability (vision) | Vision models only |
| API-M-004 | `/api/models/catalog` | GET | Include fit analysis | placement, layers |
| API-M-005 | `/api/models/local` | GET | Local runner models | Ollama/LM Studio models |
| API-M-006 | `/api/models/pull` | POST | Pull model (Ollama) | 202, progress endpoint |
| API-M-007 | `/api/models/pull/{id}` | GET | Pull progress | {progress, status} |
| API-M-008 | `/api/models/download` | POST | Download GGUF from HF | 202, download started |
| API-M-009 | `/api/models/download/{id}` | GET | Download progress | {bytes, total, checksum} |

---

## 6. Frontend Component Tests

**Target:** React components in `webui/static/js/` and HTML in `webui/static/index.html`

### Test File Structure
```
tests/frontend/
├── components/
│   ├── test_ModelsSettings.test.tsx    # Provider/Model config UI
│   ├── test_Chat.test.tsx              # Chat interface
│   ├── test_ModelSelector.test.tsx     # Model picker dropdown
│   ├── test_ProviderCard.test.tsx      # Provider display
│   └── test_SessionList.test.tsx       # Session sidebar
├── integration/
│   ├── test_settings_flow.test.tsx     # Settings -> Provider -> Model
│   └── test_chat_flow.test.tsx         # Chat -> Response -> Tool use
├── playwright/
│   ├── test_models_settings.spec.ts    # Playwright E2E for settings
│   ├── test_chat.spec.ts               # Playwright E2E for chat
│   └── test_model_selector.spec.ts     # Playwright E2E for selector
└── jest.config.js
```

### 6.1 ModelsSettings Component (`test_ModelsSettings.test.tsx`)

| Test ID | Scenario | Expected |
|---------|----------|----------|
| FE-M-001 | Renders provider list with status icons | All providers shown |
| FE-M-002 | "Add Provider" modal opens | Form displayed |
| FE-M-003 | Add managed provider (OpenAI) -> save | API called, list updated |
| FE-M-004 | Add custom provider -> save | API called, list updated |
| FE-M-005 | Add local provider (Ollama) -> auto-detect | Runner detected, started |
| FE-M-006 | Add freellmapi provider -> server starts | Server process launched |
| FE-M-007 | Edit provider base_url -> key cleared | Warning shown, key removed |
| FE-M-008 | Delete provider -> confirmation -> removed | API DELETE, list updated |
| FE-M-009 | Set API key -> masked input -> saved | Key stored, hint shown |
| FE-M-010 | Delete API key -> removed | Key status = none |
| FE-M-011 | Model selector shows catalog models | Models grouped by provider |
| FE-M-012 | Model fit badge shows GPU/CPU/split | Correct badge per model |
| FE-M-013 | Pull model button -> progress modal | Pull progress shown |
| FE-M-014 | Lean mode toggle for local providers | Setting persisted |

### 6.2 Chat Component (`test_Chat.test.tsx`)

| Test ID | Scenario | Expected |
|---------|----------|----------|
| FE-C-001 | Renders message list with user/assistant | Messages displayed |
| FE-C-002 | Input textarea accepts text | Typing works |
| FE-C-003 | Send button triggers API call | POST /api/chat |
| FE-C-004 | Streaming response renders incrementally | Chunks appended |
| FE-C-005 | Tool call displayed as card | Tool name, args, result |
| FE-C-006 | Tool result renders in message | Output shown |
| FE-C-007 | Image upload -> base64 -> sent with message | Image in request |
| FE-C-008 | Code block syntax highlighting | Highlighted |
| FE-C-009 | Copy message button works | Clipboard |
| FE-C-010 | Regenerate response -> new request | New API call |
| FE-C-011 | Conversation history loads on session switch | Messages restored |
| FE-C-012 | Effort selector (low/medium/high) | Parameter sent |

### 6.3 ModelSelector Component (`test_ModelSelector.test.tsx`)

| Test ID | Scenario | Expected |
|---------|----------|----------|
| FE-MS-001 | Dropdown opens on click | List visible |
| FE-MS-002 | Models grouped by provider | Optgroups |
| FE-MS-003 | Search filters models | Matching only |
| FE-MS-004 | Fit badge (GPU/CPU/Split) shown | Badge per model |
| FE-MS-005 | Capability icons (vision, tools) | Icons displayed |
| FE-MS-006 | Selected model highlighted | Visual feedback |
| FE-MS-007 | Keyboard navigation (arrows, enter) | Accessible |
| FE-MS-008 | Provider switch updates model list | Models filtered |
| FE-MS-009 | "Manage Models" link opens settings | Navigation |

### 6.4 Playwright E2E (`playwright/*.spec.ts`)

| Test ID | Scenario | Expected |
|---------|----------|----------|
| PW-001 | Settings page loads, providers listed | No console errors |
| PW-002 | Add OpenAI provider via UI -> appears in list | Form submit works |
| PW-003 | Add Ollama provider -> runner starts -> models appear | Full flow |
| PW-004 | Select model -> go to chat -> send message -> response | Integration works |
| PW-005 | Stream response renders in real-time | SSE working |
| PW-006 | Tool call executes -> result shown | Tool loop works |
| PW-007 | Switch provider mid-chat -> new provider used | Context switched |
| PW-008 | Pull model via UI -> progress -> model selectable | Pull works |

---

## 7. E2E Tests

**Target:** Full application flow from launch to chat response

### Test File Structure
```
tests/e2e/
├── test_app_launch.spec.ts         # App startup, config load
├── test_provider_config.spec.ts    # Provider setup flows
├── test_model_select_chat.spec.ts  # Model selection -> chat
├── test_session_persistence.spec.ts # Session save/restore
├── test_freellmapi_flow.spec.ts    # freellmapi specific
├── test_local_ai_flow.spec.ts      # Ollama/LM Studio/llama.cpp
└── fixtures/
    ├── test_workspace/             # Sample projects
    └── mock_servers/               # Mock API servers
```

### 7.1 App Launch (`test_app_launch.spec.ts`)

| Test ID | Scenario | Expected |
|---------|----------|----------|
| E2E-001 | Clean launch -> loads config.yaml + providers.json | Config merged |
| E2E-002 | Launch with existing workspace -> sessions restored | Session list populated |
| E2E-003 | Launch with missing config -> creates defaults | Default config created |
| E2E-004 | Launch -> health checks run for local runners | Ollama/LM Studio probed |
| E2E-005 | Launch -> freellmapi auto-start if configured | Server starts |

### 7.2 Provider Configuration (`test_provider_config.spec.ts`)

| Test ID | Scenario | Expected |
|---------|----------|----------|
| E2E-010 | Add OpenAI provider via API -> key set -> chat works | Full config flow |
| E2E-011 | Add Anthropic provider -> Claude adapter selected | Correct client |
| E2E-012 | Add custom OpenAI-compatible -> works | Generic client |
| E2E-013 | Add Ollama provider -> auto-start -> models listed | Runner managed |
| E2E-014 | Add LM Studio provider -> auto-start -> models listed | Runner managed |
| E2E-015 | Add llama.cpp provider -> router starts -> models loaded | Router mode |
| E2E-016 | Add freellmapi provider -> server installs -> starts | Node.js server |
| E2E-017 | Provider key from env var takes precedence | Env wins |
| E2E-018 | Provider key from keystore used when no env | Keystore fallback |
| E2E-019 | Delete provider -> key removed -> config saved | Cleanup |
| E2E-020 | Restart app -> custom providers persist | providers.json loaded |

### 7.3 Model Selection -> Chat (`test_model_select_chat.spec.ts`)

| Test ID | Scenario | Expected |
|---------|----------|----------|
| E2E-030 | Select GPT-4o -> send message -> response | Cloud provider |
| E2E-031 | Select local Ollama model -> send -> response | Local runner |
| E2E-032 | Select LM Studio model -> send -> response | Local runner |
| E2E-033 | Select llama.cpp model (router) -> swap -> response | Router swap |
| E2E-034 | Select freellmapi model -> routed -> response | Proxy works |
| E2E-035 | Switch model mid-conversation -> context preserved | History maintained |
| E2E-036 | Model with vision -> send image -> analyzed | Vision works |
| E2E-037 | Model with tools -> tool call -> result -> continue | Tool loop |
| E2E-038 | Streaming response -> chunks render -> complete | SSE works |
| E2E-039 | Reasoning effort (high) -> longer thinking -> response | Effort param |
| E2E-040 | KeSSie provider -> multi-turn -> memory recalled | Conversation_id |

### 7.4 Session Persistence (`test_session_persistence.spec.ts`)

| Test ID | Scenario | Expected |
|---------|----------|----------|
| E2E-050 | Create session -> chat -> restart -> session restored | Messages loaded |
| E2E-051 | Multiple sessions -> switch -> context isolated | Per-session history |
| E2E-052 | Session with tools -> restore -> tools available | Tool registry |
| E2E-053 | Session with local model -> restart -> runner restarts | Runner auto-start |

### 7.5 freellmapi Flow (`test_freellmapi_flow.spec.ts`)

| Test ID | Scenario | Expected |
|---------|----------|----------|
| E2E-060 | Enable freellmapi -> server installs (git clone + npm) | Install works |
| E2E-061 | freellmapi config -> multiple providers (OpenAI, Anthropic) | Multi-provider |
| E2E-062 | Chat via freellmapi -> routed to correct provider | Routing works |
| E2E-063 | freellmapi catalog sync -> models from all providers | Unified catalog |
| E2E-064 | freellmapi health check -> per-provider status | Granular health |
| E2E-065 | freellmapi restart -> config preserved | Persistent |

### 7.6 Local AI Flow (`test_local_ai_flow.spec.ts`)

| Test ID | Scenario | Expected |
|---------|----------|----------|
| E2E-070 | Ollama not installed -> prompt to install -> after install works | Install guide |
| E2E-071 | Ollama running -> model pull (llama3.2) -> chat | Pull + chat |
| E2E-072 | LM Studio running -> load model -> chat | Load + chat |
| E2E-073 | llama.cpp router -> load 2 models -> swap -> chat both | Router multi-model |
| E2E-074 | GPU fit analysis -> model placed on GPU/split/CPU | Fit respected |
| E2E-075 | Model download from HF -> checksum -> load -> chat | Download flow |
| E2E-076 | Lean mode local -> core tools only -> load more on demand | Lean works |
| E2E-077 | Server metrics -> live display (tokens/s, VRAM) | Metrics shown |

---

## 8. Installer Tests

**Target:** NSIS installer (`desktop/installer.nsi`), build scripts (`desktop/scripts/*.js`)

### Test File Structure
```
tests/installer/
├── test_clean_install.ps1          # Fresh install
├── test_update.ps1                 # Version upgrade
├── test_uninstall.ps1              # Clean removal
├── test_portable_mode.ps1          # Portable ZIP
├── test_file_associations.ps1      # .comet files
├── test_shortcuts.ps1              # Start Menu, Desktop
├── test_auto_updater.ps1           # Update check/download
└── fixtures/
    ├── installer_v1.0.0.exe        # Previous version
    └── portable_v1.0.0.zip         # Previous portable
```

### 8.1 Clean Install (`test_clean_install.ps1`)

| Test ID | Scenario | Expected |
|---------|----------|----------|
| INS-001 | Run installer -> accept license -> default path | Installs to Program Files |
| INS-002 | Custom install path -> installs there | Path respected |
| INS-003 | Create shortcuts (Start Menu, Desktop) | Shortcuts created |
| INS-004 | File associations (.comet) registered | Double-click opens |
| INS-005 | Auto-updater registered (scheduled task) | Task created |
| INS-006 | Uninstall entry in Add/Remove Programs | Entry present |
| INS-007 | Launch after install -> app starts | No errors |
| INS-008 | Workspace directory created in %APPDATA% | Config dir ready |
| INS-009 | Node.js bundled (if needed) | Node in app dir |
| INS-010 | freellmapi not pre-installed (on-demand) | Installed when needed |

### 8.2 Update (`test_update.ps1`)

| Test ID | Scenario | Expected |
|---------|----------|----------|
| INS-020 | Install v1.0.0 -> run v1.1.0 installer -> in-place upgrade | Files replaced |
| INS-021 | User config preserved (settings.json, providers.json) | Configs kept |
| INS-022 | Workspace projects preserved | Projects intact |
| INS-023 | Running app -> update prompt -> close -> update -> relaunch | Graceful |
| INS-024 | Version check via GitHub releases | Latest detected |
| INS-025 | Delta update (if supported) | Smaller download |
| INS-026 | Rollback on failed update | Previous version restored |

### 8.3 Uninstall (`test_uninstall.ps1`)

| Test ID | Scenario | Expected |
|---------|----------|----------|
| INS-030 | Run uninstaller -> all app files removed | Clean removal |
| INS-031 | Shortcuts removed | No dead links |
| INS-032 | File associations removed | .comet unregistered |
| INS-033 | Scheduled task (auto-updater) removed | Task gone |
| INS-034 | User data option: keep / remove | Both work |
| INS-035 | Uninstall entry removed | No ghost entry |

### 8.4 Portable Mode (`test_portable_mode.ps1`)

| Test ID | Scenario | Expected |
|---------|----------|----------|
| INS-040 | Extract portable ZIP -> run -> works | No install needed |
| INS-041 | Portable config in same folder | Self-contained |
| INS-042 | Portable freellmapi in subfolder | Bundled or downloaded |
| INS-043 | Multiple portable versions side-by-side | Isolated |
| INS-044 | Portable on USB -> run on different PC | Works |
| INS-045 | Portable update -> replace folder -> works | Simple update |

### 8.5 File Associations (`test_file_associations.ps1`)

| Test ID | Scenario | Expected |
|---------|----------|----------|
| INS-050 | Double-click .comet file -> opens in Comet | Association works |
| INS-051 | Right-click -> "Open with Comet" | Context menu |
| INS-052 | Drag .comet to Comet window -> opens | Drop handling |
| INS-053 | .comet file with workspace -> loads project | Workspace loaded |

---

## Test Infrastructure

### Shared Conftest (`tests/conftest.py`)

```python
# Key fixtures available across all test suites
@pytest.fixture
def temp_workspace():
    with tempfile.TemporaryDirectory() as tmp:
        yield tmp

@pytest.fixture
def mock_config(temp_workspace):
    return Config(workspace=temp_workspace, ...)

@pytest.fixture
def http_client(base_url):
    # Reuse test_webui.http helper
    ...

@pytest.fixture
def mock_ollama_server():
    # ThreadingHTTPServer mocking Ollama API
    ...

@pytest.fixture
def mock_lmstudio_server():
    ...

@pytest.fixture
def mock_llamacpp_server():
    ...

@pytest.fixture
def keystore_memory():
    keystore.use_memory()
    yield
    keystore.use_system()
```

### Test Helpers (`tests/test_webui.py`)

Reuse existing:
- `start_server(tmp)` -> (app, server, base_url)
- `http(method, url, data)` -> (status, body)
- `WebApp` test instance creation

### CI Integration (`.github/workflows/test.yml`)

```yaml
jobs:
  unit-tests:
    runs-on: windows-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with: {python-version: '3.12'}
      - run: pip install -r requirements-test.txt
      - run: pytest tests/unit -v --tb=short
      
  integration-tests:
    needs: unit-tests
    runs-on: windows-latest
    steps:
      - uses: actions/checkout@v4
      - run: pytest tests/integration -v --tb=short
      
  frontend-tests:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-node@v4
        with: {node-version: '20'}
      - run: cd webui && npm ci
      - run: npm test -- --coverage
      - run: npx playwright install --with-deps
      - run: npx playwright test tests/frontend/playwright
      
  e2e-tests:
    needs: [integration-tests, frontend-tests]
    runs-on: windows-latest
    timeout-minutes: 30
    steps:
      - uses: actions/checkout@v4
      - run: pytest tests/e2e -v --tb=long --maxfail=5
      
  installer-tests:
    runs-on: windows-latest
    if: github.event_name == 'release' || github.event_name == 'workflow_dispatch'
    steps:
      - uses: actions/checkout@v4
      - run: .\tests\installer\test_clean_install.ps1
      - run: .\tests\installer\test_update.ps1
      - run: .\tests\installer\test_uninstall.ps1
      - run: .\tests\installer\test_portable_mode.ps1
```

---

## Test Execution Commands

```bash
# Unit tests only
pytest tests/unit -v --tb=short

# Specific module
pytest tests/unit/test_providers_unit.py -v
pytest tests/unit/test_models_catalog.py -v
pytest tests/unit/test_freellmapi_client.py -v

# Integration tests
pytest tests/integration -v --tb=short

# Frontend (Jest)
cd webui && npm test

# Frontend (Playwright)
cd webui && npx playwright test tests/frontend/playwright

# E2E tests
pytest tests/e2e -v --tb=long --maxfail=5

# Installer tests (PowerShell)
.\tests\installer\test_clean_install.ps1
.\tests\installer\test_update.ps1
.\tests\installer\test_uninstall.ps1
.\tests\installer\test_portable_mode.ps1

# All tests (CI)
pytest tests/ -v --tb=short --ignore=tests/e2e --ignore=tests/installer
```

---

## Coverage Targets

| Area | Target Coverage |
|------|-----------------|
| providers.py | 90% |
| models.py | 85% |
| freellmapi_client.py | 90% |
| Local runners | 80% |
| API endpoints | 95% |
| Frontend components | 80% |
| E2E critical paths | 100% (smoke) |
| Installer | 100% (functional) |

---

## Dependencies

### Python Test Dependencies (`requirements-test.txt`)
```
pytest>=7.4
pytest-asyncio>=0.21
pytest-mock>=3.12
httpx>=0.25
websockets>=12.0
```

### Node Test Dependencies (`webui/package.json` devDependencies)
```
jest: ^29.7
@testing-library/react: ^14.2
@testing-library/jest-dom: ^6.4
jest-environment-jsdom: ^29.7
playwright: ^1.44
@playwright/test: ^1.44
```

---

## Notes

1. **Mock Strategy**: Use `ThreadingHTTPServer` for mocking local runners (Ollama, LM Studio, llama.cpp) and freellmapi. Avoid external dependencies.

2. **Keystore**: Always use `keystore.use_memory()` in tests to avoid Windows Credential Manager.

3. **Async Tests**: Use `pytest-asyncio` for async client methods (freellmapi chat_completion).

4. **Windows-Specific**: Installer tests require Windows. Use GitHub Actions `windows-latest` runner.

5. **Test Data**: Use fixture files in `tests/fixtures/` for model catalogs, provider configs, mock responses.

6. **Parallelization**: Unit tests can run in parallel (`pytest -n auto`). Integration/E2E should run sequentially.

7. **Flaky Test Mitigation**: Retry failed E2E tests once (`pytest-rerunfailures`). Increase timeouts for installer tests.