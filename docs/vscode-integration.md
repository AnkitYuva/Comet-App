# VS Code Integration with Comet

This guide shows how to configure VS Code to use Comet as an AI model provider via either:
1. **OpenAI-compatible API** (recommended for most VS Code extensions)
2. **MCP (Model Context Protocol)** (for advanced tool access)

---

## Quick Start

1. Start Comet: `python -m webui.server` (or run the Comet desktop app)
2. Note the port (default: 8080)
3. Configure VS Code with one of the methods below

---

## Method 1: OpenAI-Compatible API (Recommended)

This works with any VS Code extension that supports OpenAI-compatible endpoints (e.g., Continue, Cline, CodeGPT, GitHub Copilot Chat with custom endpoints).

### Settings.json Configuration

Add to your VS Code `settings.json` (User or Workspace):

```json
{
  "continue.models": [
    {
      "title": "Comet (Local)",
      "provider": "openai",
      "model": "gpt-4o",
      "apiBase": "http://localhost:8080/v1",
      "apiKey": "your-comet-api-key",
      "contextLength": 128000
    }
  ],
  "continue.embeddingsProvider": {
    "provider": "openai",
    "model": "text-embedding-3-small",
    "apiBase": "http://localhost:8080/v1",
    "apiKey": "your-comet-api-key"
  }
}
```

### For Cline Extension

```json
{
  "cline.apiProvider": "openai",
  "cline.openAiBaseUrl": "http://localhost:8080/v1",
  "cline.openAiApiKey": "your-comet-api-key",
  "cline.openAiModelId": "gpt-4o"
}
```

### For CodeGPT Extension

```json
{
  "codegpt.provider": "openai",
  "codegpt.openaiApiKey": "your-comet-api-key",
  "codegpt.openaiBaseUrl": "http://localhost:8080/v1",
  "codegpt.model": "gpt-4o"
}
```

### Getting Your API Key

1. Open Comet Settings (gear icon → Settings)
2. Go to **API Key** section
3. Generate or set your API key
4. Copy it to VS Code settings

**Or via config.yaml:**
```yaml
# config.yaml
api_key: "your-secret-api-key"
```

**Or via environment variable:**
```bash
export COMET_API_KEY="your-secret-api-key"
```

---

## Method 2: MCP (Model Context Protocol)

MCP gives VS Code access to Comet's **tools** (not just chat):
- List all models across providers
- Chat with any model
- Check provider health/status
- Get model catalogs

### VS Code MCP Configuration

Add to your VS Code `settings.json`:

```json
{
  "mcp.servers": {
    "comet": {
      "command": "python",
      "args": ["-m", "webui.mcpserver", "--stdio"],
      "cwd": "C:/path/to/Comet",
      "env": {
        "COMET_API_KEY": "your-comet-api-key"
      }
    }
  }
}
```

### Alternative: HTTP/SSE Transport

```json
{
  "mcp.servers": {
    "comet-http": {
      "url": "http://localhost:8765/mcp",
      "headers": {
        "Authorization": "Bearer your-comet-api-key"
      }
    }
  }
}
```

Then start Comet's MCP server:
```bash
# Stdio (for local VS Code)
python -m webui.mcpserver --stdio

# HTTP/SSE (for remote VS Code)
python -m webui.mcpserver --http --port 8765
```

### Available MCP Tools

Once connected, VS Code can use these tools:

| Tool | Description |
|------|-------------|
| `chat_completion` | Send chat completion to any model |
| `list_models` | List models from a provider or all |
| `list_providers` | List all configured providers |
| `get_provider_status` | Get detailed provider status |
| `get_model_catalog` | Get full model catalog |

### Available MCP Resources

| Resource URI | Description |
|--------------|-------------|
| `provider://{name}/models` | Models for a specific provider |
| `provider://{name}/health` | Health status for a provider |

### Available MCP Prompts

| Prompt | Description |
|--------|-------------|
| `chat` | Start a chat with a specific model |
| `list_models` | List all available models |

---

## Complete Example: Continue.dev with Comet

### 1. Configure Comet

Start Comet and ensure you have providers configured (Ollama, LM Studio, OpenAI, Anthropic, etc.)

### 2. Set API Key in Comet

In Comet Settings → API Key, generate a key (e.g., `cmk_abc123...`)

### 3. VS Code settings.json

```json
{
  "continue.models": [
    {
      "title": "Comet - GPT-4o (OpenAI)",
      "provider": "openai",
      "model": "openai:gpt-4o",
      "apiBase": "http://localhost:8080/v1",
      "apiKey": "cmk_abc123...",
      "contextLength": 128000
    },
    {
      "title": "Comet - Claude 3.5 Sonnet (Anthropic)",
      "provider": "openai",
      "model": "anthropic:claude-3-5-sonnet-20241022",
      "apiBase": "http://localhost:8080/v1",
      "apiKey": "cmk_abc123...",
      "contextLength": 200000
    },
    {
      "title": "Comet - Llama 3.1 70B (Ollama)",
      "provider": "openai",
      "model": "ollama:llama3.1:70b",
      "apiBase": "http://localhost:8080/v1",
      "apiKey": "cmk_abc123...",
      "contextLength": 128000
    }
  ],
  "continue.embeddingsProvider": {
    "provider": "openai",
    "model": "text-embedding-3-small",
    "apiBase": "http://localhost:8080/v1",
    "apiKey": "cmk_abc123..."
  },
  "continue.tabAutocompleteModel": {
    "title": "Comet - Code Llama",
    "provider": "openai",
    "model": "ollama:codellama:7b",
    "apiBase": "http://localhost:8080/v1",
    "apiKey": "cmk_abc123..."
  }
}
```

### 4. Use in VS Code

- Open Continue panel (Ctrl+L)
- Select a model from the dropdown
- Start coding with any provider Comet has configured!

---

## Model Naming Convention

Comet exposes models with the format: `{provider}:{model}`

Examples:
- `openai:gpt-4o`
- `anthropic:claude-3-5-sonnet-20241022`
- `ollama:llama3.1:70b`
- `lmstudio:qwen2.5-coder:32b`
- `freellmapi:gpt-4o-mini`

---

## Authentication Options

### Option 1: API Key (Recommended)

Set in Comet settings or config.yaml. Used for both OpenAI-compatible and MCP endpoints.

### Option 2: No Auth (Local Only)

For local development only - leave `api_key` empty and bind to localhost:

```json
{
  "continue.models": [
    {
      "title": "Comet (No Auth)",
      "provider": "openai",
      "model": "openai:gpt-4o",
      "apiBase": "http://localhost:8080/v1",
      "apiKey": "dummy",  // Required by some extensions but ignored
      "contextLength": 128000
    }
  ]
}
```

---

## Troubleshooting

### "Model not found" error

1. Check Comet's model catalog: `GET http://localhost:8080/api/models/catalog`
2. Ensure the provider is configured and healthy in Comet Settings
3. Use the exact model ID from the catalog

### "Invalid API key" error

1. Verify the API key matches in Comet Settings and VS Code
2. Check for extra spaces or quotes in settings.json
3. Restart VS Code after changing settings

### Connection refused

1. Ensure Comet is running: `python -m webui.server`
2. Check the port (default 8080, check Comet startup logs)
3. Try `http://127.0.0.1:8080/v1` instead of `localhost`

### MCP not connecting

1. Check Comet MCP server is running: `python -m webui.mcpserver --stdio`
2. Verify the path to Comet in `cwd` is correct
3. Check VS Code MCP logs: Output → MCP

---

## Advanced: Custom Provider Routing

Comet automatically routes requests based on the model prefix. You can also specify a provider explicitly:

```json
{
  "model": "gpt-4o",
  "provider": "openai"
}
```

This is useful when the same model name exists across providers.

---

## Security Notes

- The API key provides access to all configured providers
- Use HTTPS in production (configure Comet with TLS)
- For remote access, use Tailscale VPN or similar
- Rotate API keys periodically
- Monitor usage in Comet's Usage dashboard

---

## See Also

- [Comet Configuration](config.md)
- [Provider Setup](providers.md)
- [MCP Protocol Specification](https://modelcontextprotocol.io)
- [OpenAI API Reference](https://platform.openai.com/docs/api-reference)