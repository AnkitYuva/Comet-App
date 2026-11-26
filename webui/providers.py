"""Model providers added in the app, and the API keys saved for them.

Providers from config.yaml stay as they are. Ones added in Settings > Models (any
OpenAI-compatible address, or a Claude-API proxy) are kept in <workspace>/webui/providers.json,
which holds no secrets. Keys go to Windows Credential Manager through keystore.py, never to a file.

Changing a saved provider's address removes its key, so a key can never be sent somewhere other
than where it was entered for.

Provider Types (from comet):
- managed: Built-in providers (OpenAI, Anthropic, Google, etc.) with predefined models
- custom: User-defined OpenAI-compatible endpoints
- local: Local model runners (llama.cpp, Ollama, LM Studio)
- plugin: Plugin-based providers (installed via plugin system)
- freellmapi: freellmapi proxy server (aggregates multiple providers)
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import threading
import time
import urllib.request
import urllib.error
from enum import Enum
from typing import Any, Dict, List, Optional
from dataclasses import dataclass, field, asdict

import keystore

NAME_RE = re.compile(r"[a-z0-9][a-z0-9_-]{0,31}")
CLIENTS = ("openai", "anthropic", "kessie", "gemini", "azure", "bedrock", "vertex", "ollama", "lmstudio", "freellmapi")


class ProviderType(str, Enum):
    """Provider type enumeration matching comet contracts."""
    MANAGED = "managed"
    CUSTOM = "custom"
    LOCAL = "local"
    PLUGIN = "plugin"
    FREELLAPI = "freellmapi"


class ProviderCapability(str, Enum):
    """Model capability enumeration matching comet."""
    LANGUAGE = "language"
    IMAGE = "image"
    VIDEO = "video"
    THREE_D = "3d"
    AUDIO = "audio"
    SPEECH = "speech"
    SOUND_EFFECT = "sound-effect"
    MUSIC = "music"


# Provider type definitions (mirroring comet contracts)
PROVIDER_TYPES = {
    "managed": {
        "name": "Managed",
        "description": "Pre-configured cloud providers with curated model lists",
        "requires_key": True,
        "supports_models_list": True,
        "icon": "cloud",
    },
    "custom": {
        "name": "Custom",
        "description": "Any OpenAI-compatible API endpoint",
        "requires_key": True,
        "supports_models_list": True,
        "icon": "link",
    },
    "local": {
        "name": "Local",
        "description": "Local model runners (llama.cpp, Ollama, LM Studio)",
        "requires_key": False,
        "supports_models_list": True,
        "icon": "cpu",
        "runners": ["llama.cpp", "ollama", "lmstudio"],
    },
    "plugin": {
        "name": "Plugin",
        "description": "Providers installed via plugin system",
        "requires_key": False,
        "supports_models_list": True,
        "icon": "puzzle",
    },
    "freellmapi": {
        "name": "freellmapi",
        "description": "Free LLM API proxy - aggregates multiple free providers",
        "requires_key": False,
        "supports_models_list": True,
        "icon": "network",
    },
}

# Managed provider definitions (from comet)
MANAGED_PROVIDERS = {
    "openai": {
        "id": "openai",
        "name": "OpenAI",
        "base_url": "https://api.openai.com/v1",
        "client": "openai",
        "env_var": "OPENAI_API_KEY",
        "models_endpoint": "/models",
        "capabilities": ["chat", "completion", "embeddings", "images", "audio"],
        "provider_capabilities": [ProviderCapability.LANGUAGE, ProviderCapability.IMAGE, ProviderCapability.AUDIO, ProviderCapability.SPEECH],
        "default_models": ["gpt-4o", "gpt-4o-mini", "gpt-4-turbo", "gpt-3.5-turbo"],
    },
    "anthropic": {
        "id": "anthropic",
        "name": "Anthropic",
        "base_url": "https://api.anthropic.com/v1",
        "client": "anthropic",
        "env_var": "ANTHROPIC_API_KEY",
        "models_endpoint": "/models",
        "capabilities": ["chat", "completion"],
        "provider_capabilities": [ProviderCapability.LANGUAGE],
        "default_models": ["claude-3-5-sonnet-20241022", "claude-3-5-haiku-20241022", "claude-3-opus-20240229"],
    },
    "google": {
        "id": "google",
        "name": "Google (Gemini)",
        "base_url": "https://generativelanguage.googleapis.com/v1beta",
        "client": "gemini",
        "env_var": "GOOGLE_API_KEY",
        "models_endpoint": "/models",
        "capabilities": ["chat", "completion", "embeddings"],
        "provider_capabilities": [ProviderCapability.LANGUAGE, ProviderCapability.IMAGE, ProviderCapability.AUDIO],
        "default_models": ["gemini-1.5-pro", "gemini-1.5-flash", "gemini-2.0-flash-exp"],
    },
    "azure": {
        "id": "azure",
        "name": "Azure OpenAI",
        "base_url": "",  # User must provide
        "client": "azure",
        "env_var": "AZURE_OPENAI_API_KEY",
        "models_endpoint": "/openai/deployments",
        "capabilities": ["chat", "completion", "embeddings"],
        "provider_capabilities": [ProviderCapability.LANGUAGE],
        "default_models": [],
        "requires_endpoint": True,
    },
    "groq": {
        "id": "groq",
        "name": "Groq",
        "base_url": "https://api.groq.com/openai/v1",
        "client": "openai",
        "env_var": "GROQ_API_KEY",
        "models_endpoint": "/models",
        "capabilities": ["chat", "completion"],
        "provider_capabilities": [ProviderCapability.LANGUAGE],
        "default_models": ["llama-3.3-70b-versatile", "llama-3.1-8b-instant", "mixtral-8x7b-32768"],
    },
    "deepseek": {
        "id": "deepseek",
        "name": "DeepSeek",
        "base_url": "https://api.deepseek.com/v1",
        "client": "openai",
        "env_var": "DEEPSEEK_API_KEY",
        "models_endpoint": "/models",
        "capabilities": ["chat", "completion"],
        "provider_capabilities": [ProviderCapability.LANGUAGE],
        "default_models": ["deepseek-chat", "deepseek-reasoner"],
    },
    "openrouter": {
        "id": "openrouter",
        "name": "OpenRouter",
        "base_url": "https://openrouter.ai/api/v1",
        "client": "openai",
        "env_var": "OPENROUTER_API_KEY",
        "models_endpoint": "/models",
        "capabilities": ["chat", "completion"],
        "provider_capabilities": [ProviderCapability.LANGUAGE],
        "default_models": [],
    },
    "together": {
        "id": "together",
        "name": "Together AI",
        "base_url": "https://api.together.xyz/v1",
        "client": "openai",
        "env_var": "TOGETHER_API_KEY",
        "models_endpoint": "/models",
        "capabilities": ["chat", "completion", "embeddings"],
        "provider_capabilities": [ProviderCapability.LANGUAGE],
        "default_models": [],
    },
    "fireworks": {
        "id": "fireworks",
        "name": "Fireworks AI",
        "base_url": "https://api.fireworks.ai/inference/v1",
        "client": "openai",
        "env_var": "FIREWORKS_API_KEY",
        "models_endpoint": "/models",
        "capabilities": ["chat", "completion"],
        "provider_capabilities": [ProviderCapability.LANGUAGE],
        "default_models": [],
    },
    "perplexity": {
        "id": "perplexity",
        "name": "Perplexity",
        "base_url": "https://api.perplexity.ai",
        "client": "openai",
        "env_var": "PERPLEXITY_API_KEY",
        "models_endpoint": "/models",
        "capabilities": ["chat", "completion"],
        "provider_capabilities": [ProviderCapability.LANGUAGE],
        "default_models": ["llama-3.1-sonar-large-128k-online", "llama-3.1-sonar-small-128k-online"],
    },
    "xai": {
        "id": "xai",
        "name": "xAI (Grok)",
        "base_url": "https://api.x.ai/v1",
        "client": "openai",
        "env_var": "XAI_API_KEY",
        "models_endpoint": "/models",
        "capabilities": ["chat", "completion"],
        "provider_capabilities": [ProviderCapability.LANGUAGE],
        "default_models": ["grok-2", "grok-2-mini"],
    },
    "nvidia": {
        "id": "nvidia",
        "name": "NVIDIA",
        "base_url": "https://integrate.api.nvidia.com/v1",
        "client": "openai",
        "env_var": "NVIDIA_API_KEY",
        "models_endpoint": "/models",
        "capabilities": ["chat", "completion"],
        "provider_capabilities": [ProviderCapability.LANGUAGE],
        "default_models": [],
    },
    "sambanova": {
        "id": "sambanova",
        "name": "SambaNova",
        "base_url": "https://api.sambanova.ai/v1",
        "client": "openai",
        "env_var": "SAMBANOVA_API_KEY",
        "models_endpoint": "/models",
        "capabilities": ["chat", "completion"],
        "provider_capabilities": [ProviderCapability.LANGUAGE],
        "default_models": [],
    },
    "cerebras": {
        "id": "cerebras",
        "name": "Cerebras",
        "base_url": "https://api.cerebras.ai/v1",
        "client": "openai",
        "env_var": "CEREBRAS_API_KEY",
        "models_endpoint": "/models",
        "capabilities": ["chat", "completion"],
        "provider_capabilities": [ProviderCapability.LANGUAGE],
        "default_models": [],
    },
}


# Local runner configurations with health check URLs
LOCAL_RUNNER_CONFIGS = {
    "ollama": {
        "name": "Ollama",
        "default_base_url": "http://127.0.0.1:11434/v1",
        "health_check_url": "http://127.0.0.1:11434/api/tags",
        "models_endpoint": "/api/tags",
        "start_commands": {
            "windows": "ollama serve",
            "darwin": "ollama serve",
            "linux": "ollama serve",
        },
        "install_url": "https://ollama.com/download",
        "capabilities": [ProviderCapability.LANGUAGE, ProviderCapability.IMAGE],
    },
    "lmstudio": {
        "name": "LM Studio",
        "default_base_url": "http://127.0.0.1:1234/v1",
        "health_check_url": "http://127.0.0.1:1234/v1/models",
        "models_endpoint": "/v1/models",
        "start_commands": {
            "windows": "lms server start",
            "darwin": "lms server start",
            "linux": "lms server start",
        },
        "install_url": "https://lmstudio.ai",
        "capabilities": [ProviderCapability.LANGUAGE, ProviderCapability.IMAGE],
    },
    "llama.cpp": {
        "name": "llama.cpp (llama-server)",
        "default_base_url": "http://127.0.0.1:8090/v1",
        "health_check_url": "http://127.0.0.1:8090/health",
        "models_endpoint": "/v1/models",
        "start_commands": {
            "windows": "llama-server -m <model_path> --host 127.0.0.1 --port 8090",
            "darwin": "llama-server -m <model_path> --host 127.0.0.1 --port 8090",
            "linux": "llama-server -m <model_path> --host 127.0.0.1 --port 8090",
        },
        "install_url": "https://github.com/ggerganov/llama.cpp",
        "capabilities": [ProviderCapability.LANGUAGE],
    },
}


@dataclass
class LocalProviderConfig:
    """Configuration for a local model runner (Ollama, LM Studio, llama.cpp)."""
    name: str
    runner: str  # "ollama", "lmstudio", "llama.cpp"
    base_url: str
    models: List[str] = field(default_factory=list)
    start_command: str = ""
    health_check_url: str = ""
    provider_type: str = ProviderType.LOCAL.value
    capabilities: List[str] = field(default_factory=list)
    is_running: bool = False
    process: Optional[subprocess.Popen] = field(default=None, repr=False)

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for JSON serialization."""
        return {
            "name": self.name,
            "runner": self.runner,
            "base_url": self.base_url,
            "models": self.models,
            "start_command": self.start_command,
            "health_check_url": self.health_check_url,
            "provider_type": self.provider_type,
            "capabilities": self.capabilities,
            "is_running": self.is_running,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "LocalProviderConfig":
        """Create from dictionary."""
        return cls(
            name=data.get("name", ""),
            runner=data.get("runner", ""),
            base_url=data.get("base_url", ""),
            models=data.get("models", []),
            start_command=data.get("start_command", ""),
            health_check_url=data.get("health_check_url", ""),
            provider_type=data.get("provider_type", ProviderType.LOCAL.value),
            capabilities=data.get("capabilities", []),
            is_running=data.get("is_running", False),
        )


@dataclass
class FreellmapiConfig:
    """Configuration for freellmapi proxy server."""
    name: str
    base_url: str
    api_key: str = ""
    enabled_providers: List[str] = field(default_factory=list)
    health_check_interval: int = 60  # seconds
    provider_type: str = ProviderType.FREELLAPI.value
    models: List[str] = field(default_factory=list)
    is_healthy: bool = False
    last_health_check: float = 0

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for JSON serialization (excluding sensitive api_key)."""
        return {
            "name": self.name,
            "base_url": self.base_url,
            "enabled_providers": self.enabled_providers,
            "health_check_interval": self.health_check_interval,
            "provider_type": self.provider_type,
            "models": self.models,
            "is_healthy": self.is_healthy,
            "last_health_check": self.last_health_check,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "FreellmapiConfig":
        """Create from dictionary."""
        return cls(
            name=data.get("name", ""),
            base_url=data.get("base_url", ""),
            api_key=data.get("api_key", ""),  # Will be loaded from keystore
            enabled_providers=data.get("enabled_providers", []),
            health_check_interval=data.get("health_check_interval", 60),
            provider_type=data.get("provider_type", ProviderType.FREELLAPI.value),
            models=data.get("models", []),
            is_healthy=data.get("is_healthy", False),
            last_health_check=data.get("last_health_check", 0),
        )


# Comet's built-in model catalog (merged with discovered models)
CATALOG = {
    # OpenAI
    "gpt-4o": {"provider": "openai", "capabilities": ["language", "image", "audio", "speech"], "context": 128000},
    "gpt-4o-mini": {"provider": "openai", "capabilities": ["language", "image", "audio", "speech"], "context": 128000},
    "gpt-4-turbo": {"provider": "openai", "capabilities": ["language", "image"], "context": 128000},
    "gpt-3.5-turbo": {"provider": "openai", "capabilities": ["language"], "context": 16384},
    "o1-preview": {"provider": "openai", "capabilities": ["language"], "context": 128000},
    "o1-mini": {"provider": "openai", "capabilities": ["language"], "context": 128000},
    # Anthropic
    "claude-3-5-sonnet-20241022": {"provider": "anthropic", "capabilities": ["language"], "context": 200000},
    "claude-3-5-haiku-20241022": {"provider": "anthropic", "capabilities": ["language"], "context": 200000},
    "claude-3-opus-20240229": {"provider": "anthropic", "capabilities": ["language"], "context": 200000},
    # Google
    "gemini-1.5-pro": {"provider": "google", "capabilities": ["language", "image", "audio"], "context": 2000000},
    "gemini-1.5-flash": {"provider": "google", "capabilities": ["language", "image", "audio"], "context": 1000000},
    "gemini-2.0-flash-exp": {"provider": "google", "capabilities": ["language", "image", "audio"], "context": 1000000},
    # Groq
    "llama-3.3-70b-versatile": {"provider": "groq", "capabilities": ["language"], "context": 128000},
    "llama-3.1-8b-instant": {"provider": "groq", "capabilities": ["language"], "context": 128000},
    "mixtral-8x7b-32768": {"provider": "groq", "capabilities": ["language"], "context": 32768},
    # DeepSeek
    "deepseek-chat": {"provider": "deepseek", "capabilities": ["language"], "context": 64000},
    "deepseek-reasoner": {"provider": "deepseek", "capabilities": ["language"], "context": 64000},
    # xAI
    "grok-2": {"provider": "xai", "capabilities": ["language"], "context": 128000},
    "grok-2-mini": {"provider": "xai", "capabilities": ["language"], "context": 128000},
    # Perplexity
    "llama-3.1-sonar-large-128k-online": {"provider": "perplexity", "capabilities": ["language"], "context": 128000},
    "llama-3.1-sonar-small-128k-online": {"provider": "perplexity", "capabilities": ["language"], "context": 128000},
}


class Providers:
    def __init__(self, app) -> None:
        self.app = app
        self.path = os.path.join(app.webui_dir, "providers.json")
        self._lock = threading.Lock()
        self._local_processes: Dict[str, subprocess.Popen] = {}
        self._health_check_threads: Dict[str, threading.Thread] = {}
        self._stop_health_checks: Dict[str, threading.Event] = {}
        self.custom: Dict[str, Dict[str, Any]] = {}
        try:
            with open(self.path, "r", encoding="utf-8") as fh:
                saved = json.load(fh)
        except (OSError, ValueError):
            saved = {}
        providers = app.config.providers
        for name, entry in (saved.items() if isinstance(saved, dict) else []):
            if NAME_RE.fullmatch(str(name)) and isinstance(entry, dict) and name not in providers:
                self.custom[name] = self._clean(entry)
                providers[name] = dict(self.custom[name])

    @staticmethod
    def _clean(entry: Dict[str, Any]) -> Dict[str, Any]:
        models = entry.get("models") if isinstance(entry.get("models"), list) else []
        return {
            "base_url": str(entry.get("base_url") or "")[:400],
            "api_key_env": "",
            "client": entry.get("client") if entry.get("client") in CLIENTS else "openai",
            "models": [str(m).strip()[:200] for m in models if str(m).strip()][:50],
            "vision": bool(entry.get("vision")),
            "max_tokens": max(0, min(200000, int(entry.get("max_tokens") or 0))),
            "context_window": max(0, min(1_000_000_000, int(entry.get("context_window") or 0))),
            "start_command": str(entry.get("start_command") or "").strip()[:1000],
            "provider_type": entry.get("provider_type", "custom"),
            "runner": entry.get("runner", ""),
            "health_check_url": entry.get("health_check_url", ""),
            "enabled_providers": entry.get("enabled_providers", []),
            "health_check_interval": entry.get("health_check_interval", 60),
            "capabilities": entry.get("capabilities", []),
            "managed_id": entry.get("managed_id", ""),
            "env_var": entry.get("env_var", ""),
        }

    def _save(self) -> None:
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(self.custom, fh, indent=2)
        os.replace(tmp, self.path)

    # ---------------------------------------------------------------- keys ---

    def key_status(self, name: str) -> Dict[str, Any]:
        """Where this provider's key comes from: the environment, Credential Manager, or nowhere."""
        entry = self.app.config.providers.get(name) or {}
        env_var = entry.get("api_key_env") if "api_key_env" in entry else entry.get("env_var", "COMET_API_KEY")
        if env_var and os.environ.get(env_var, "").strip():
            return {"source": "env", "env": env_var, "hint": keystore.hint(os.environ[env_var].strip())}
        stored = keystore.get(name)
        if stored:
            return {"source": "stored", "env": env_var or "", "hint": keystore.hint(stored)}
        return {"source": "", "env": env_var or "", "hint": ""}

    def set_key(self, name: str, key: str) -> Dict[str, Any]:
        if name not in self.app.config.providers:
            raise KeyError(name)
        key = str(key or "").strip()
        if not 8 <= len(key) <= 500 or any(c.isspace() for c in key):
            raise ValueError("That does not look like an API key (no spaces, 8 to 500 characters).")
        keystore.set(name, key)
        return self.key_status(name)

    def delete_key(self, name: str) -> Dict[str, Any]:
        if name not in self.app.config.providers:
            raise KeyError(name)
        keystore.delete(name)
        return self.key_status(name)

    # -------------------------------------------------------------- freellmapi keys ---

    def set_freellmapi_key(self, name: str, key: str) -> Dict[str, Any]:
        """Set freellmapi API key (stored in Windows Credential Manager)."""
        entry = self.app.config.providers.get(name)
        if not entry or entry.get("provider_type") != ProviderType.FREELLAPI.value:
            raise ValueError(f"Provider {name} is not a freellmapi provider")
        return self.set_key(name, key)

    def get_freellmapi_key(self, name: str) -> Optional[str]:
        """Get freellmapi API key from keystore."""
        entry = self.app.config.providers.get(name)
        if not entry or entry.get("provider_type") != ProviderType.FREELLAPI.value:
            return None
        key_status = self.key_status(name)
        if key_status["source"] == "env":
            return os.environ.get(key_status["env"], "")
        elif key_status["source"] == "stored":
            return keystore.get(name)
        return None

    # ----------------------------------------------------------- providers ---

    def save(self, name: str, base_url: str, models: List[str], client: str = "openai",
             key: str = "", vision: bool = False) -> Dict[str, Any]:
        """Add a provider, or change one added here before."""
        name = str(name or "").strip().lower()
        if not NAME_RE.fullmatch(name):
            raise ValueError("Name: lowercase letters, digits, - and _, up to 32 characters.")
        if name in self.app.config.providers and name not in self.custom:
            raise ValueError(f"{name!r} is set in config.yaml; choose another name.")
        base_url = str(base_url or "").strip().rstrip("/")
        if not re.fullmatch(r"https?://[^\s/]+(/\S*)?", base_url):
            raise ValueError("Address: an http:// or https:// URL, such as https://api.example.com/v1.")
        if isinstance(models, str):
            models = [m for m in re.split(r"[,\n]", models)]
        entry = self._clean({"base_url": base_url, "client": client, "models": list(models or []), "vision": vision})
        with self._lock:
            before = self.custom.get(name)
            for kept in ("start_command", "max_tokens", "context_window", "health_check_url",
                         "enabled_providers", "health_check_interval", "capabilities"):
                if before and before.get(kept) and not entry.get(kept):
                    entry[kept] = before[kept]
            if before and before.get("base_url") != entry["base_url"]:
                keystore.delete(name)
            self.custom[name] = entry
            self.app.config.providers[name] = dict(entry)
            self._save()
        if key:
            self.set_key(name, key)
        return {"name": name, **entry, "key": self.key_status(name)}

    def set_start(self, name: str, command: str) -> Dict[str, Any]:
        """The command that starts this server when Comet opens ("" for none). Servers added here only."""
        if name not in self.custom:
            raise KeyError(name)
        command = str(command or "").strip()
        if "\n" in command or "\r" in command or len(command) > 1000:
            raise ValueError("One command on one line, up to 1000 characters.")
        with self._lock:
            self.custom[name]["start_command"] = command
            self.app.config.providers[name]["start_command"] = command
            self._save()
        return {"name": name, "start_command": command}

    def remove(self, name: str) -> bool:
        with self._lock:
            if name not in self.custom:
                return False
            # Stop local provider if running
            self.stop_local_provider(name)
            # Stop health check if running
            self._stop_health_check(name)
            del self.custom[name]
            self.app.config.providers.pop(name, None)
            self._save()
        keystore.delete(name)
        if self.app.settings.get("default_provider") == name:
            self.app.update_settings({"default_provider": "", "default_model": ""})
        return True

    # ---------------------------------------------------------- provider types ---

    def get_provider_types(self) -> Dict[str, Any]:
        """Return all provider type definitions."""
        return PROVIDER_TYPES

    def get_managed_providers(self) -> Dict[str, Any]:
        """Return all managed provider definitions."""
        return MANAGED_PROVIDERS

    def get_local_runners(self) -> Dict[str, Any]:
        """Return all local runner configurations."""
        return LOCAL_RUNNER_CONFIGS

    def get_provider_capabilities(self) -> List[str]:
        """Return all provider capabilities."""
        return [c.value for c in ProviderCapability]

    # -------------------------------------------------------- managed providers ---

    def save_managed(self, provider_id: str, key: str = "", base_url: str = "") -> Dict[str, Any]:
        """Enable a managed provider with API key."""
        if provider_id not in MANAGED_PROVIDERS:
            raise ValueError(f"Unknown managed provider: {provider_id}")

        mp = MANAGED_PROVIDERS[provider_id]
        name = provider_id

        # Use provided base_url or default
        url = base_url or mp["base_url"]
        if mp.get("requires_endpoint") and not url:
            raise ValueError(f"{mp['name']} requires a custom endpoint URL")

        entry = self._clean({
            "base_url": url,
            "client": mp["client"],
            "models": mp.get("default_models", []),
            "vision": False,
        })
        entry["provider_type"] = ProviderType.MANAGED.value
        entry["managed_id"] = provider_id
        entry["env_var"] = mp.get("env_var", "")
        entry["capabilities"] = mp.get("capabilities", [])
        entry["provider_capabilities"] = [c.value for c in mp.get("provider_capabilities", [])]

        with self._lock:
            before = self.custom.get(name)
            if before and before.get("base_url") != entry["base_url"]:
                keystore.delete(name)
            self.custom[name] = entry
            self.app.config.providers[name] = dict(entry)
            self._save()

        if key:
            self.set_key(name, key)
        elif mp.get("env_var") and os.environ.get(mp["env_var"], "").strip():
            pass

        return {"name": name, **entry, "key": self.key_status(name), "provider_type": "managed"}

    # ----------------------------------------------------------- local providers ---

    def save_local(self, name: str, runner: str, base_url: str = "",
                   models: List[str] = None, start_command: str = "",
                   health_check_url: str = "") -> Dict[str, Any]:
        """Save a local model runner (llama.cpp, ollama, lmstudio)."""
        name = str(name or "").strip().lower()
        if not NAME_RE.fullmatch(name):
            raise ValueError("Name: lowercase letters, digits, - and _, up to 32 characters.")
        if name in self.app.config.providers and name not in self.custom:
            raise ValueError(f"{name!r} is set in config.yaml; choose another name.")

        valid_runners = list(LOCAL_RUNNER_CONFIGS.keys())
        if runner not in valid_runners:
            raise ValueError(f"Runner must be one of: {', '.join(valid_runners)}")

        runner_config = LOCAL_RUNNER_CONFIGS[runner]
        defaults = {
            "base_url": runner_config["default_base_url"],
            "health_check_url": runner_config["health_check_url"],
            "capabilities": runner_config["capabilities"],
        }

        url = base_url or defaults["base_url"]
        health_url = health_check_url or defaults["health_check_url"]

        entry = self._clean({
            "base_url": url,
            "client": "openai",
            "models": models or [],
            "vision": False,
        })
        entry["provider_type"] = ProviderType.LOCAL.value
        entry["runner"] = runner
        entry["start_command"] = start_command or runner_config["start_commands"].get(os.name, "")
        entry["health_check_url"] = health_url
        entry["capabilities"] = [c.value for c in defaults["capabilities"]]

        with self._lock:
            before = self.custom.get(name)
            if before and before.get("base_url") != entry["base_url"]:
                keystore.delete(name)
            self.custom[name] = entry
            self.app.config.providers[name] = dict(entry)
            self._save()

        return {"name": name, **entry, "key": self.key_status(name), "provider_type": "local"}

    def discover_local_providers(self) -> Dict[str, Any]:
        """Discover running local model runners on the system."""
        discovered = {}
        for runner_id, runner_config in LOCAL_RUNNER_CONFIGS.items():
            health_url = runner_config["health_check_url"]
            try:
                req = urllib.request.Request(health_url)
                req.add_header("User-Agent", "Comet")
                with urllib.request.urlopen(req, timeout=3) as resp:
                    if resp.status == 200:
                        data = json.loads(resp.read().decode("utf-8"))
                        models = []
                        if runner_id == "ollama":
                            for m in data.get("models", []):
                                model_name = m.get("name") or m.get("model")
                                if model_name:
                                    models.append(model_name)
                        else:
                            for m in data.get("data", []):
                                model_id = m.get("id") or m.get("name")
                                if model_id:
                                    models.append(model_id)
                        discovered[runner_id] = {
                            "name": runner_config["name"],
                            "runner": runner_id,
                            "base_url": runner_config["default_base_url"],
                            "health_check_url": health_url,
                            "models": models,
                            "capabilities": [c.value for c in runner_config["capabilities"]],
                            "is_running": True,
                        }
            except Exception:
                discovered[runner_id] = {
                    "name": runner_config["name"],
                    "runner": runner_id,
                    "base_url": runner_config["default_base_url"],
                    "health_check_url": health_url,
                    "models": [],
                    "capabilities": [c.value for c in runner_config["capabilities"]],
                    "is_running": False,
                    "install_url": runner_config["install_url"],
                }
        return discovered

    def start_local_provider(self, name: str) -> Dict[str, Any]:
        """Start a local provider's server process."""
        entry = self.app.config.providers.get(name)
        if not entry or entry.get("provider_type") != ProviderType.LOCAL.value:
            raise ValueError(f"Provider {name} is not a local provider")

        runner = entry.get("runner")
        runner_config = LOCAL_RUNNER_CONFIGS.get(runner)
        if not runner_config:
            raise ValueError(f"Unknown runner: {runner}")

        start_command = entry.get("start_command") or runner_config["start_commands"].get(os.name, "")
        if not start_command:
            raise ValueError(f"No start command configured for {runner}")

        # Check if already running
        if name in self._local_processes and self._local_processes[name].poll() is None:
            return {"name": name, "status": "already_running", "pid": self._local_processes[name].pid}

        try:
            # Start the process
            if os.name == "nt":
                process = subprocess.Popen(
                    start_command,
                    shell=True,
                    creationflags=subprocess.CREATE_NEW_PROCESS_GROUP,
                )
            else:
                process = subprocess.Popen(
                    start_command,
                    shell=True,
                    start_new_session=True,
                )

            self._local_processes[name] = process

            # Wait a bit and check health
            time.sleep(2)
            health_result = self.health_check(name)

            # Update entry
            with self._lock:
                self.custom[name]["is_running"] = health_result["healthy"]
                self.app.config.providers[name]["is_running"] = health_result["healthy"]
                self._save()

            return {"name": name, "status": "started" if health_result["healthy"] else "started_unhealthy", "pid": process.pid, "health": health_result}

        except Exception as e:
            return {"name": name, "status": "failed", "error": str(e)}

    def stop_local_provider(self, name: str) -> Dict[str, Any]:
        """Stop a local provider's server process."""
        if name not in self._local_processes:
            return {"name": name, "status": "not_running"}

        process = self._local_processes[name]
        if process.poll() is not None:
            del self._local_processes[name]
            return {"name": name, "status": "already_stopped"}

        try:
            if os.name == "nt":
                process.terminate()
            else:
                os.killpg(os.getpgid(process.pid), 15)  # SIGTERM

            # Wait for graceful shutdown
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                if os.name == "nt":
                    process.kill()
                else:
                    os.killpg(os.getpgid(process.pid), 9)  # SIGKILL
                process.wait()

            del self._local_processes[name]

            # Update entry
            with self._lock:
                if name in self.custom:
                    self.custom[name]["is_running"] = False
                    self.app.config.providers[name]["is_running"] = False
                    self._save()

            return {"name": name, "status": "stopped"}

        except Exception as e:
            return {"name": name, "status": "error", "error": str(e)}

    def health_check(self, name: str) -> Dict[str, Any]:
        """Check health of a provider (local or freellmapi)."""
        entry = self.app.config.providers.get(name)
        if not entry:
            return {"name": name, "healthy": False, "error": "Provider not found"}

        ptype = entry.get("provider_type", "custom")
        health_url = entry.get("health_check_url")

        if not health_url:
            # For managed/custom providers, try /models endpoint
            base_url = entry.get("base_url", "").rstrip("/")
            if base_url:
                health_url = f"{base_url}/models"
            else:
                return {"name": name, "healthy": False, "error": "No health check URL"}

        try:
            req = urllib.request.Request(health_url)
            req.add_header("User-Agent", "Comet")

            # Add auth if available
            key_status = self.key_status(name)
            api_key = None
            if key_status["source"] == "env":
                api_key = os.environ.get(key_status["env"], "")
            elif key_status["source"] == "stored":
                api_key = keystore.get(name)

            if api_key:
                req.add_header("Authorization", f"Bearer {api_key}")

            start = time.time()
            with urllib.request.urlopen(req, timeout=10) as resp:
                latency = (time.time() - start) * 1000
                data = json.loads(resp.read().decode("utf-8"))

                # Parse models from response
                models = []
                if ptype == ProviderType.LOCAL.value and entry.get("runner") == "ollama":
                    for m in data.get("models", []):
                        model_name = m.get("name") or m.get("model")
                        if model_name:
                            models.append(model_name)
                else:
                    for m in data.get("data", []):
                        model_id = m.get("id") or m.get("name")
                        if model_id:
                            models.append(model_id)

                # Update models in entry if discovered
                if models:
                    with self._lock:
                        if name in self.custom:
                            self.custom[name]["models"] = models
                            self.app.config.providers[name]["models"] = models
                            self._save()

                return {
                    "name": name,
                    "healthy": True,
                    "latency_ms": round(latency, 2),
                    "models": models,
                    "provider_type": ptype,
                }

        except urllib.error.HTTPError as e:
            return {"name": name, "healthy": False, "error": f"HTTP {e.code}: {e.reason}"}
        except urllib.error.URLError as e:
            return {"name": name, "healthy": False, "error": f"Connection error: {e.reason}"}
        except Exception as e:
            return {"name": name, "healthy": False, "error": str(e)}

    def start_health_monitoring(self, name: str, interval: int = None) -> Dict[str, Any]:
        """Start periodic health checks for a provider."""
        entry = self.app.config.providers.get(name)
        if not entry:
            raise ValueError(f"Provider {name} not found")

        ptype = entry.get("provider_type")
        if ptype not in (ProviderType.LOCAL.value, ProviderType.FREELLAPI.value):
            raise ValueError("Health monitoring only supported for local and freellmapi providers")

        check_interval = interval or entry.get("health_check_interval", 60)
        if name in self._health_check_threads:
            return {"name": name, "status": "already_monitoring"}

        stop_event = threading.Event()
        self._stop_health_checks[name] = stop_event

        def health_check_loop():
            while not stop_event.is_set():
                self.health_check(name)
                stop_event.wait(check_interval)

        thread = threading.Thread(target=health_check_loop, daemon=True)
        thread.start()
        self._health_check_threads[name] = thread

        return {"name": name, "status": "monitoring_started", "interval": check_interval}

    def _stop_health_check(self, name: str) -> None:
        """Stop health monitoring for a provider."""
        if name in self._stop_health_checks:
            self._stop_health_checks[name].set()
            del self._stop_health_checks[name]
        if name in self._health_check_threads:
            del self._health_check_threads[name]

    def stop_health_monitoring(self, name: str) -> Dict[str, Any]:
        """Stop periodic health checks for a provider."""
        if name not in self._health_check_threads:
            return {"name": name, "status": "not_monitoring"}

        self._stop_health_check(name)
        return {"name": name, "status": "monitoring_stopped"}

    # --------------------------------------------------------- freellmapi providers ---

    def save_freellmapi(self, name: str, base_url: str = "http://127.0.0.1:3000/v1",
                        api_key: str = "", enabled_providers: List[str] = None,
                        health_check_interval: int = 60) -> Dict[str, Any]:
        """Save freellmapi proxy server as a provider."""
        name = str(name or "").strip().lower()
        if not NAME_RE.fullmatch(name):
            raise ValueError("Name: lowercase letters, digits, - and _, up to 32 characters.")
        if name in self.app.config.providers and name not in self.custom:
            raise ValueError(f"{name!r} is set in config.yaml; choose another name.")

        base_url = str(base_url or "").strip().rstrip("/")
        if not re.fullmatch(r"https?://[^\s/]+(/\S*)?", base_url):
            raise ValueError("Address: an http:// or https:// URL.")

        entry = self._clean({
            "base_url": base_url,
            "client": "freellmapi",
            "models": [],
            "vision": False,
        })
        entry["provider_type"] = ProviderType.FREELLAPI.value
        entry["enabled_providers"] = enabled_providers or []
        entry["health_check_interval"] = health_check_interval
        health_base_url = base_url[:-3] if base_url.endswith("/v1") else base_url
        entry["health_check_url"] = f"{health_base_url}/health"

        with self._lock:
            before = self.custom.get(name)
            if before and before.get("base_url") != entry["base_url"]:
                keystore.delete(name)
            self.custom[name] = entry
            self.app.config.providers[name] = dict(entry)
            self._save()

        if api_key:
            self.set_key(name, api_key)

        return {"name": name, **entry, "key": self.key_status(name), "provider_type": "freellmapi"}

    def fetch_freellmapi_providers(self, name: str) -> List[str]:
        """Fetch available providers from freellmapi server."""
        entry = self.app.config.providers.get(name)
        if not entry or entry.get("provider_type") != ProviderType.FREELLAPI.value:
            raise ValueError(f"Provider {name} is not a freellmapi provider")

        base_url = entry.get("base_url", "").rstrip("/")
        if not base_url:
            return []

        server_base_url = base_url[:-3] if base_url.endswith("/v1") else base_url
        providers_url = f"{server_base_url}/api/providers"
        req = urllib.request.Request(providers_url)
        req.add_header("User-Agent", "Comet")

        api_key = self.get_freellmapi_key(name)
        if api_key:
            req.add_header("Authorization", f"Bearer {api_key}")

        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                return data.get("providers", [])
        except Exception:
            return []

    def set_freellmapi_enabled_providers(self, name: str, providers: List[str]) -> Dict[str, Any]:
        """Set which providers are enabled in freellmapi."""
        entry = self.app.config.providers.get(name)
        if not entry or entry.get("provider_type") != ProviderType.FREELLAPI.value:
            raise ValueError(f"Provider {name} is not a freellmapi provider")

        with self._lock:
            self.custom[name]["enabled_providers"] = providers
            self.app.config.providers[name]["enabled_providers"] = providers
            self._save()

        return {"name": name, "enabled_providers": providers}

    # -------------------------------------------------------- model catalog ---

    def get_model_catalog(self) -> Dict[str, Any]:
        """Get merged model catalog: built-in + discovered local + freellmapi models."""
        catalog = dict(CATALOG)

        # Add discovered local models
        for name, entry in self.app.config.providers.items():
            ptype = entry.get("provider_type", "custom")
            models = entry.get("models", [])

            if ptype == ProviderType.LOCAL.value and models:
                runner = entry.get("runner", "")
                for model in models:
                    key = f"{runner}:{model}"
                    catalog[key] = {
                        "provider": name,
                        "provider_type": "local",
                        "runner": runner,
                        "model": model,
                        "capabilities": entry.get("capabilities", ["language"]),
                        "context": entry.get("context_window", 0) or 4096,
                    }

            elif ptype == ProviderType.FREELLAPI.value and models:
                for model in models:
                    key = f"freellmapi:{model}"
                    catalog[key] = {
                        "provider": name,
                        "provider_type": "freellmapi",
                        "model": model,
                        "capabilities": ["language"],
                        "context": entry.get("context_window", 0) or 4096,
                    }

        return catalog

    def get_models_by_capability(self, capability: str) -> List[Dict[str, Any]]:
        """Get all models that support a specific capability."""
        catalog = self.get_model_catalog()
        results = []
        for model_id, info in catalog.items():
            caps = info.get("capabilities", [])
            if capability in caps:
                results.append({"model_id": model_id, **info})
        return results

    def get_models_by_provider_type(self, provider_type: str) -> List[Dict[str, Any]]:
        """Get all models for a specific provider type."""
        catalog = self.get_model_catalog()
        results = []
        for model_id, info in catalog.items():
            if info.get("provider_type") == provider_type:
                results.append({"model_id": model_id, **info})
        return results

    # ---------------------------------------------------------------- listing ---

    def list_all(self) -> Dict[str, Any]:
        """List all providers with their types and status."""
        result = {
            "managed": {},
            "custom": {},
            "local": {},
            "plugin": {},
            "freellmapi": {},
        }

        for name, entry in self.app.config.providers.items():
            ptype = entry.get("provider_type", "custom")
            provider_info = {**entry, "key": self.key_status(name)}

            # Add health status for local and freellmapi
            if ptype in (ProviderType.LOCAL.value, ProviderType.FREELLAPI.value):
                provider_info["health"] = self.health_check(name)

            if ptype == ProviderType.MANAGED.value:
                result["managed"][name] = provider_info
            elif ptype == ProviderType.LOCAL.value:
                result["local"][name] = provider_info
            elif ptype == ProviderType.FREELLAPI.value:
                result["freellmapi"][name] = provider_info
            elif ptype == ProviderType.PLUGIN.value:
                result["plugin"][name] = provider_info
            else:
                result["custom"][name] = provider_info

        return result

    def fetch_models(self, name: str) -> List[str]:
        """Fetch available models from a provider's /models endpoint."""
        entry = self.app.config.providers.get(name)
        if not entry:
            raise KeyError(name)

        base_url = entry.get("base_url", "").rstrip("/")
        if not base_url:
            return []

        # Get API key
        key_status = self.key_status(name)
        api_key = None
        if key_status["source"] == "env":
            api_key = os.environ.get(key_status["env"], "")
        elif key_status["source"] == "stored":
            api_key = keystore.get(name)

        models_url = f"{base_url}/models"
        req = urllib.request.Request(models_url)
        if api_key:
            req.add_header("Authorization", f"Bearer {api_key}")
        req.add_header("User-Agent", "Comet")

        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                models = []
                for m in data.get("data", []):
                    model_id = m.get("id") or m.get("name")
                    if model_id:
                        models.append(model_id)
                return models
        except Exception:
            return []

    def refresh_all_models(self) -> Dict[str, List[str]]:
        """Refresh models for all providers that support it."""
        results = {}
        for name, entry in self.app.config.providers.items():
            if entry.get("supports_models_list", True) or entry.get("provider_type") in (ProviderType.LOCAL.value, ProviderType.FREELLAPI.value):
                models = self.fetch_models(name)
                if models:
                    with self._lock:
                        if name in self.custom:
                            self.custom[name]["models"] = models
                            self.app.config.providers[name]["models"] = models
                            self._save()
                    results[name] = models
        return results

    def post_local_model_action(self, name: str, action: str, model: str = "") -> Dict[str, Any]:
        """Perform model action (pull) on local provider (Ollama/LM Studio)."""
        entry = self.app.config.providers.get(name)
        if not entry or entry.get("provider_type") != ProviderType.LOCAL.value:
            raise ValueError(f"Provider {name} is not a local provider")

        runner = entry.get("runner")
        base_url = entry.get("base_url", "").rstrip("/")

        if action == "pull":
            # Get model name from entry or use a default
            model = str(model or "").strip()
            models = entry.get("models", [])
            if not model and not models:
                return {"name": name, "status": "error", "error": "No model specified to pull"}

            if not model:
                model = models[0]

            if runner == "ollama":
                if base_url.endswith("/v1"):
                    base_url = base_url[:-3]
                return self._pull_ollama_model(base_url, model)
            elif runner == "lmstudio":
                return self._pull_lmstudio_model(base_url, model)
            else:
                return {"name": name, "status": "error", "error": f"Model pull not supported for runner: {runner}"}
        else:
            return {"name": name, "status": "error", "error": f"Unknown action: {action}"}

    def _pull_ollama_model(self, base_url: str, model: str) -> Dict[str, Any]:
        """Pull a model using Ollama API."""
        # Ollama uses /api/pull endpoint
        pull_url = f"{base_url}/api/pull"
        payload = {"name": model}
        req = urllib.request.Request(
            pull_url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json", "User-Agent": "Comet"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=300) as resp:
                # Ollama streams the response, read line by line
                last_line = ""
                for line in resp:
                    last_line = line.decode("utf-8").strip()
                return {"status": "success", "model": model, "last_status": last_line}
        except urllib.error.HTTPError as e:
            error_body = e.read().decode("utf-8", "replace")
            return {"status": "error", "error": f"HTTP {e.code}: {error_body}"}
        except Exception as e:
            return {"status": "error", "error": str(e)}

    def _pull_lmstudio_model(self, base_url: str, model: str) -> Dict[str, Any]:
        """Pull/load a model using LM Studio API (if supported)."""
        # LM Studio doesn't have a standard pull API, but we can check if model is available
        # For now, just return info that manual action is needed
        return {
            "status": "manual_required",
            "model": model,
            "message": "LM Studio model loading must be done through the LM Studio UI. Please load the model there first.",
        }

    def get_freellmapi_catalog(self, name: str) -> Dict[str, Any]:
        """Sync and get catalog from freellmapi provider."""
        entry = self.app.config.providers.get(name)
        if not entry or entry.get("provider_type") != ProviderType.FREELLAPI.value:
            raise ValueError(f"Provider {name} is not a freellmapi provider")

        base_url = entry.get("base_url", "").rstrip("/")
        if not base_url:
            return {"models": [], "providers": {}, "count": 0, "error": "No base URL configured"}

        try:
            # Get models from freellmapi
            models_url = f"{base_url}/models" if base_url.endswith("/v1") else f"{base_url}/v1/models"
            req = urllib.request.Request(models_url)
            req.add_header("User-Agent", "Comet")

            api_key = self.get_freellmapi_key(name)
            if api_key:
                req.add_header("Authorization", f"Bearer {api_key}")

            with urllib.request.urlopen(req, timeout=10) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                models = data.get("data", [])

            # Also get providers info
            server_base_url = base_url[:-3] if base_url.endswith("/v1") else base_url
            providers_url = f"{server_base_url}/api/providers"
            req2 = urllib.request.Request(providers_url)
            req2.add_header("User-Agent", "Comet")
            if api_key:
                req2.add_header("Authorization", f"Bearer {api_key}")

            providers_data = {}
            try:
                with urllib.request.urlopen(req2, timeout=5) as resp2:
                    providers_data = json.loads(resp2.read().decode("utf-8"))
            except Exception:
                pass

            # Update models in entry
            model_ids = [m.get("id", "") for m in models if m.get("id")]
            with self._lock:
                if name in self.custom:
                    self.custom[name]["models"] = model_ids
                    self.app.config.providers[name]["models"] = model_ids
                    self._save()

            return {
                "models": models,
                "providers": providers_data.get("providers", {}),
                "count": len(models),
            }
        except Exception as e:
            return {"models": [], "providers": {}, "count": 0, "error": str(e)}