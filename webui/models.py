"""Local models: what fits this computer, how to place it, and running it.

A model does not have to *fit* in fast memory; it has to be *placed*. A mixture-of-experts
model is large on disk and small per token: the shared layers go on the graphics card, the
experts stay in ordinary memory, and it runs at the speed of a much smaller model. A dense
model that does not fit the card whole is a different story: every layer is needed for every
token, and whatever is off the card is slow.

So this module looks at the machine (graphics memory, memory, free disk), holds a short list of
models with what is known about each, and says for each one, in plain words:

    whether it runs here and how (all on the card, card plus memory, or not at all, and why)
    the command that starts it, with the placement worked out for this machine
    what was reported about it and by whom, kept apart from what was measured here

It can also fetch a model file when you press Download (the file, where it comes from and its
size are shown first; an interrupted download carries on from where it stopped; the file is
checked against the publisher's checksum) and start or stop a `llama-server` you have
installed. Nothing here is downloaded or started on its own.

The ideas (look at the machine, recommend what fits and say why something does not, resumable
downloads, start/stop/status/logs, measurements named with their machine) follow the colibri
project's setup. The placement flags for mixture-of-experts models follow llama.cpp's
`--n-cpu-moe`. The code is written here.

Every number in the catalog is either copied from the publisher's page (and marked as theirs)
or measured on this machine. Estimates are called estimates.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import threading
import time
import urllib.request
from typing import Any, Dict, List, Optional

PORT = 8090            # the local model server (the app itself usually has 8080)
OLLAMA_PORT = 11434
LMSTUDIO_PORT = 1234
HUB = "https://huggingface.co"

# --------------------------------------------------------- local runners (Ollama, LM Studio, llama-server) ---

class LocalModelRunner:
    """Base class for local model runners (llama.cpp, Ollama, LM Studio, llama-server)."""

    def __init__(self, app, name: str, default_port: int, default_url: str):
        self.app = app
        self.name = name
        self.default_port = default_port
        self.default_url = default_url
        self._lock = threading.Lock()
        self.process: Optional[subprocess.Popen] = None
        self.running: Dict[str, Any] = {}

    def is_running(self) -> bool:
        """Check if the runner's server is responding."""
        try:
            with urllib.request.urlopen(f"{self.default_url}/health", timeout=1) as resp:
                return resp.status == 200
        except Exception:
            return False

    def get_models(self) -> List[Dict[str, Any]]:
        """List models available from this runner."""
        raise NotImplementedError

    def start(self) -> Dict[str, Any]:
        """Start the runner's server."""
        raise NotImplementedError

    def stop(self) -> Dict[str, Any]:
        """Stop the runner's server."""
        with self._lock:
            if self.process and self.process.poll() is None:
                self.process.terminate()
                try:
                    self.process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    self.process.kill()
                self.process = None
            self.running = {}
        return {"state": "stopped"}

    def status(self) -> Dict[str, Any]:
        """Get runner status."""
        if self.process is None:
            return {"state": "stopped"}
        code = self.process.poll()
        if code is not None:
            return {"state": "exited", "exit": code}
        return {"state": "running", "pid": self.process.pid, "url": self.default_url}


class OllamaRunner(LocalModelRunner):
    """Ollama local model runner (port 11434)."""

    def __init__(self, app):
        super().__init__(app, "ollama", OLLAMA_PORT, f"http://127.0.0.1:{OLLAMA_PORT}")
        self.api_url = f"http://127.0.0.1:{OLLAMA_PORT}/api"

    def get_models(self) -> List[Dict[str, Any]]:
        """List models from Ollama /api/tags."""
        try:
            with urllib.request.urlopen(f"{self.api_url}/tags", timeout=5) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            models = []
            for m in data.get("models", []):
                models.append({
                    "name": m.get("name", ""),
                    "size": m.get("size", 0),
                    "modified": m.get("modified_at", ""),
                    "digest": m.get("digest", ""),
                    "details": m.get("details", {}),
                    "source": "ollama",
                })
            return models
        except Exception:
            return []

    def pull_model(self, name: str) -> Dict[str, Any]:
        """Pull a model from Ollama library."""
        try:
            req = urllib.request.Request(
                f"{self.api_url}/pull",
                data=json.dumps({"name": name, "stream": False}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=300) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            return {"status": data.get("status", "unknown"), "digest": data.get("digest", "")}
        except Exception as exc:
            return {"status": "error", "error": str(exc)}

    def delete_model(self, name: str) -> bool:
        """Delete a model from Ollama."""
        try:
            req = urllib.request.Request(
                f"{self.api_url}/delete",
                data=json.dumps({"name": name}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="DELETE",
            )
            with urllib.request.urlopen(req, timeout=30) as resp:
                return resp.status == 200
        except Exception:
            return False

    def health_check(self) -> Dict[str, Any]:
        """Check if Ollama server is healthy."""
        try:
            with urllib.request.urlopen(f"{self.api_url}/tags", timeout=3) as resp:
                return {"healthy": True, "data": json.loads(resp.read().decode("utf-8"))}
        except Exception as e:
            return {"healthy": False, "error": str(e)}

    def start(self) -> Dict[str, Any]:
        """Start Ollama server."""
        with self._lock:
            if self.process and self.process.poll() is None:
                return self.status()
            # Check if already running
            if self.is_running():
                self.running = {"state": "running", "url": self.default_url, "models": self.get_models()}
                return self.running
            # Try to start ollama serve
            try:
                # On Windows, ollama.exe might be in PATH or AppData
                binary = shutil.which("ollama") or shutil.which("ollama.exe")
                if not binary:
                    # Common Windows install locations
                    for path in [
                        os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "Ollama", "ollama.exe"),
                        os.path.join(os.environ.get("PROGRAMFILES", ""), "Ollama", "ollama.exe"),
                    ]:
                        if os.path.isfile(path):
                            binary = path
                            break
                if not binary:
                    raise FileNotFoundError("Ollama not found. Install from https://ollama.com")

                flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
                self.process = subprocess.Popen(
                    [binary, "serve"],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    creationflags=flags,
                )
                # Wait for server to be ready
                for _ in range(30):
                    time.sleep(0.5)
                    if self.is_running():
                        break

                self.running = {"state": "running", "url": self.default_url, "models": self.get_models()}
                return self.running
            except Exception as exc:
                return {"state": "error", "error": str(exc)}

    def stop(self) -> Dict[str, Any]:
        """Stop Ollama server."""
        with self._lock:
            if self.process and self.process.poll() is None:
                self.process.terminate()
                try:
                    self.process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    self.process.kill()
                self.process = None
            self.running = {}
        return {"state": "stopped"}

    def get_model_info(self, model_name: str) -> Optional[Dict[str, Any]]:
        """Get info for a specific Ollama model."""
        try:
            models = self.get_models()
            for m in models:
                if m.get("name") == model_name:
                    return {
                        "name": m.get("name", ""),
                        "size": m.get("size", 0),
                        "digest": m.get("digest", ""),
                        "details": m.get("details", {}),
                        "source": "ollama",
                    }
            return None
        except Exception:
            return None


class LMStudioRunner(LocalModelRunner):
    """LM Studio local model runner (port 1234)."""

    def __init__(self, app):
        super().__init__(app, "lmstudio", LMSTUDIO_PORT, f"http://127.0.0.1:{LMSTUDIO_PORT}")
        self.api_url = f"http://127.0.0.1:{LMSTUDIO_PORT}/v1"

    def get_models(self) -> List[Dict[str, Any]]:
        """List models from LM Studio /v1/models."""
        try:
            with urllib.request.urlopen(f"{self.api_url}/models", timeout=5) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            models = []
            for m in data.get("data", []):
                models.append({
                    "id": m.get("id", ""),
                    "object": m.get("object", "model"),
                    "created": m.get("created", 0),
                    "owned_by": m.get("owned_by", "lmstudio"),
                    "source": "lmstudio",
                })
            return models
        except Exception:
            return []

    def get_loaded_model(self) -> Optional[str]:
        """Get currently loaded model in LM Studio."""
        try:
            # LM Studio doesn't have a standard /v1/models endpoint that shows loaded state
            # This would need LM Studio's specific API or checking the UI state
            return None
        except Exception:
            return None

    def health_check(self) -> Dict[str, Any]:
        """Check if LM Studio server is healthy."""
        try:
            with urllib.request.urlopen(f"{self.api_url}/models", timeout=3) as resp:
                return {"healthy": True, "data": json.loads(resp.read().decode("utf-8"))}
        except Exception as e:
            return {"healthy": False, "error": str(e)}

    def start(self) -> Dict[str, Any]:
        """LM Studio runs as a GUI app with local server - check if running."""
        with self._lock:
            if self.is_running():
                self.running = {"state": "running", "url": self.default_url, "models": self.get_models()}
                return self.running
            # LM Studio server starts with the GUI app
            # We can't easily start it programmatically - user must start LM Studio and enable "Local Server"
            return {"state": "not_started", "message": "Start LM Studio app and enable 'Local Server' in settings"}

    def stop(self) -> Dict[str, Any]:
        """LM Studio server stops with the GUI app."""
        with self._lock:
            if self.process and self.process.poll() is None:
                self.process.terminate()
                try:
                    self.process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    self.process.kill()
                self.process = None
            self.running = {}
        return {"state": "stopped"}

    def get_model_info(self, model_id: str) -> Optional[Dict[str, Any]]:
        """Get info for a specific LM Studio model."""
        try:
            models = self.get_models()
            for m in models:
                if m.get("id") == model_id:
                    return {
                        "id": m.get("id", ""),
                        "name": m.get("name", ""),
                        "source": "lmstudio",
                    }
            return None
        except Exception:
            return None


class LlamaServerRunner(LocalModelRunner):
    """llama-server/cpp runner local model runner."""

    def __init__(self, app):
        super().__init__(app, "llama-server", PORT, f"http://127.0.0.1:{PORT}/v1")
        self.api_url = f"http://127.0.0.1:{PORT}/v1"

    def get_models(self) -> List[Dict[str, Any]]:
        """List models loaded in llama-server."""
        try:
            with urllib.request.urlopen(f"{self.api_url}/models", timeout=5) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            models = []
            for m in data.get("data", []):
                models.append({
                    "id": m.get("id", ""),
                    "object": m.get("object", "model"),
                    "created": m.get("created", 0),
                    "owned_by": m.get("owned_by", "llama.cpp"),
                    "source": "llama-server",
                })
            return models
        except Exception:
            return []

    def health_check(self) -> Dict[str, Any]:
        """Check if llama-server is healthy."""
        try:
            with urllib.request.urlopen(f"{self.api_url}/health", timeout=3) as resp:
                return {"healthy": True, "data": json.loads(resp.read().decode("utf-8"))}
        except Exception as e:
            return {"healthy": False, "error": str(e)}

    def start(self) -> Dict[str, Any]:
        """Start llama-server with a default model."""
        with self._lock:
            if self.process and self.process.poll() is None:
                return self.status()
            # Check if already running
            if self.is_running():
                self.running = {"state": "running", "url": self.default_url, "models": self.get_models()}
                return self.running
            # Try to start llama-server
            try:
                binary = shutil.which("llama-server") or shutil.which("llama-server.exe")
                if not binary:
                    # Common Windows install locations
                    for path in [
                        os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "llama.cpp", "llama-server.exe"),
                        os.path.join(os.environ.get("PROGRAMFILES", ""), "llama.cpp", "llama-server.exe"),
                        shutil.which("llama-server"),
                    ]:
                        if os.path.isfile(path):
                            binary = path
                            break
                if not binary:
                    raise FileNotFoundError("llama-server not found. Install from https://github.com/ggerganov/llama.cpp")

                flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
                self.process = subprocess.Popen(
                    [binary],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    creationflags=flags,
                )
                # Wait for server to be ready
                for _ in range(30):
                    time.sleep(0.5)
                    if self.is_running():
                        break

                self.running = {"state": "running", "url": self.default_url, "models": self.get_models()}
                return self.running
            except Exception as exc:
                return {"state": "error", "error": str(exc)}

    def stop(self) -> Dict[str, Any]:
        """Stop llama-server."""
        with self._lock:
            if self.process and self.process.poll() is None:
                self.process.terminate()
                try:
                    self.process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    self.process.kill()
                self.process = None
            self.running = {}
        return {"state": "stopped"}

    def pull_model(self, name: str) -> Dict[str, Any]:
        """Pull/download a model for llama-server."""
        # For llama-server, pulling means finding/locating the model file
        # The model files are typically GGUF format and should already be available
        # or downloaded via the HuggingFace integration
        return {"status": "info", "message": "llama-server uses local GGUF files; use Comet download or place GGUF file in models folder"}

    def get_model_info(self, model_id: str) -> Optional[Dict[str, Any]]:
        """Get info for a specific model loaded in llama-server."""
        try:
            with urllib.request.urlopen(f"{self.api_url}/models", timeout=5) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            for m in data.get("data", []):
                if m.get("id") == model_id:
                    return {
                        "id": m.get("id", ""),
                        "name": m.get("name", ""),
                        "size": m.get("size", 0),
                        "context": m.get("context", 32768),
                        "source": "llama-server",
                    }
            return None
        except Exception:
            return None


class LocalRunners:
    """Manage all local model runners (llama.cpp, Ollama, LM Studio, llama-server)."""

    def __init__(self, app):
        self.app = app
        self.ollama = OllamaRunner(app)
        self.lmstudio = LMStudioRunner(app)
        self.llama_server = LlamaServerRunner(app)

    def get_all_runners(self) -> Dict[str, Any]:
        """Get status of all runners."""
        return {
            "ollama": self.ollama.status(),
            "lmstudio": self.lmstudio.status(),
            "llama-server": self.llama_server.status(),
        }

    def get_all_models(self) -> Dict[str, List[Dict[str, Any]]]:
        """Get models from all runners."""
        return {
            "ollama": self.ollama.get_models(),
            "lmstudio": self.lmstudio.get_models(),
            "llama-server": self.llama_server.get_models(),
        }

    def start_runner(self, runner: str) -> Dict[str, Any]:
        """Start a specific runner."""
        if runner == "ollama":
            return self.ollama.start()
        elif runner == "lmstudio":
            return self.lmstudio.start()
        elif runner == "llama-server":
            return self.llama_server.start()
        return {"state": "error", "error": f"Unknown runner: {runner}"}

    def stop_runner(self, runner: str) -> Dict[str, Any]:
        """Stop a specific runner."""
        if runner == "ollama":
            return self.ollama.stop()
        elif runner == "lmstudio":
            return self.lmstudio.stop()
        elif runner == "llama-server":
            return self.llama_server.stop()
        return {"state": "error", "error": f"Unknown runner: {runner}"}


# --------------------------------------------------------- Comet catalog ---

CATALOG: List[Dict[str, Any]] = [
    {
        "id": "qwen38-35b-a3b-q4km", "name": "Qwen3.8-35B-A3B Distill", "quant": "Q4_K_M",
        "kind": "moe", "params_b": 35, "active_b": 3, "layers": 40,
        "file": "Qwen3.8-35B-A3B-Q4_K_M.gguf", "size_gb": 21.71, "bytes": 21713462944,
        "sha256": "196103269085bc54c9b8f49ed21e9f53e1b56b465e8b796c6d8e31e06f63cfa5",
        "repo": "empero-ai/Qwen3.8-35B-A3B-Distill-GGUF", "license": "Apache-2.0",
        "runner": "stock", "runner_note": "needs a recent llama.cpp (Qwen3.6 mixture-of-experts support)",
        "context": 262144, "thinking": True,
        "sampling": {"temperature": 0.6, "top_p": 0.95, "top_k": 20},
        "issues_as_of": "2026-10-12",
        "issues": ["Every answer opens with a thinking block, so a finished answer takes longer than the tokens-a-second figure suggests."],
        "match": ["qwen3.8-35b-a3b", "qwen3.6-35b-a3b"],
        "reported": "about 50 tokens a second on an RTX 3060 12 GB with 16 GB of memory (one user's post); "
                    "30 on an RTX 3070 8 GB for the base model (colibri's benchmark table)",
    },
    {
        "id": "qwen38-35b-a3b-iq4xs", "name": "Qwen3.8-35B-A3B Distill", "quant": "IQ4_XS",
        "kind": "moe", "params_b": 35, "active_b": 3, "layers": 40,
        "file": "Qwen3.8-35B-A3B-IQ4_XS.gguf", "size_gb": 19.63, "bytes": 19627788160,
        "sha256": "b645af45431ef9b41f43cae51c9323b2d0ca84f23031d483d2105c643ae58d65",
        "repo": "empero-ai/Qwen3.8-35B-A3B-Distill-GGUF", "license": "Apache-2.0",
        "runner": "stock", "runner_note": "needs a recent llama.cpp (Qwen3.6 mixture-of-experts support)",
        "context": 262144, "thinking": True,
        "sampling": {"temperature": 0.6, "top_p": 0.95, "top_k": 20},
        "issues_as_of": "2026-10-12",
        "issues": ["Every answer opens with a thinking block, so a finished answer takes longer than the tokens-a-second figure suggests."],
        "match": [],
        "reported": "the publisher calls it near the Q4_K_M file's quality at about 2 GB less",
    },
    {
        "id": "bonsai2-27b-ptq1", "name": "Ternary Bonsai 2 27B", "quant": "PTQ1_0 (1.75 bits)",
        "kind": "dense", "params_b": 27, "active_b": 27, "layers": 64,
        "file": "Ternary-Bonsai-2-27B-PTQ1_0.gguf", "size_gb": 5.95, "bytes": 5946648928,
        "sha256": "53107f530aa52eb00912263ab1ee29bd199261c87cd7b4ad4ca1318c1fe33ee3",
        "repo": "prism-ml/Ternary-Bonsai-2-27B-gguf", "license": "Apache-2.0",
        "runner": "fork", "runner_note": "needs PrismML's build of llama.cpp (github.com/PrismML-Eng/llama.cpp); "
                                         "the ordinary llama.cpp cannot load this format",
        "context": 262144, "thinking": True,
        "sampling": {"temperature": 1.0, "top_p": 0.95, "top_k": 20, "min_p": 0.05},
        "efforts": {"off": "none", "low": "medium", "medium": "medium", "high": "xhigh"},
        "budget_field": "thinking_budget_tokens", "budgets": {"low": 1024},
        "issues_as_of": "2026-09-23",
        "issues": [
            "It thinks before it answers, and the thinking counts against the output limit: with a small limit the answer comes back empty.",
            "It accepts the effort words low, medium and xhigh; \"high\" is answered with an error, and \"low\" thinks about as long as the default.",
            "Tool calls sometimes come out malformed or repeat themselves; the publisher lists this as open.",
            "It needs exactly one system message, at the start.",
        ],
        "advice": "The smaller packing: pick it where memory is tightest. The publisher measures the other packing as about twice as fast at reading prompts on every card, which matters most for an agent.",
        "match": ["bonsai-2-27b", "bonsai2-27b"],
        "reported": "98.2% of the full-precision model's score on the publisher's own 14 benchmarks, and about 47 "
                    "tokens a second on an Apple M5 Max (the publisher's figures)",
    },
    {
        "id": "bonsai2-27b-pq2", "name": "Ternary Bonsai 2 27B", "quant": "PQ2_0 (2.13 bits)",
        "kind": "dense", "params_b": 27, "active_b": 27, "layers": 64,
        "file": "Ternary-Bonsai-2-27B-PQ2_0.gguf", "size_gb": 7.21, "bytes": 7206168928,
        "sha256": "3907dc1658db1f78a9826bf8d5bcb8dc65db0d466388937af57f2294fae62ec1",
        "repo": "prism-ml/Ternary-Bonsai-2-27B-gguf", "license": "Apache-2.0",
        "runner": "fork", "runner_note": "needs PrismML's build of llama.cpp (github.com/PrismML-Eng/llama.cpp); "
                                         "the ordinary llama.cpp cannot load this format",
        "context": 262144, "thinking": True,
        "sampling": {"temperature": 1.0, "top_p": 0.95, "top_k": 20, "min_p": 0.05},
        "efforts": {"off": "none", "low": "medium", "medium": "medium", "high": "xhigh"},
        "budget_field": "thinking_budget_tokens", "budgets": {"low": 1024},
        "issues_as_of": "2026-09-23",
        "issues": [
            "It thinks before it answers, and the thinking counts against the output limit: with a small limit the answer comes back empty.",
            "It accepts the effort words low, medium and xhigh; \"high\" is answered with an error, and \"low\" thinks about as long as the default.",
            "Tool calls sometimes come out malformed or repeat themselves; the publisher lists this as open.",
            "It needs exactly one system message, at the start.",
        ],
        "advice": "The packing to prefer for agent work when it fits: about twice as fast at reading prompts on every card the publisher measured, for 1.3 GB more.",
        "match": [],
        "reported": "the same weights in a packing that is larger and cheaper to unpack (the publisher's description)",
    },
    {
        "id": "qwen25-coder-14b-q4km", "name": "Qwen2.5-Coder 14B", "quant": "Q4_K_M",
        "kind": "dense", "params_b": 14, "active_b": 14, "layers": 48,
        "file": "", "size_gb": 8.99, "bytes": 0, "sha256": "", "repo": "", "license": "Apache-2.0",
        "runner": "stock", "runner_note": "any llama.cpp or LM Studio",
        "context": 32768, "thinking": False, "sampling": {}, "match": ["qwen2.5-coder-14b"],
        "measured": "21 to 27 tokens a second on this RTX 3060; 20 of 24 held-out tasks and 1 of 6 hard "
                    "function-writing tasks (October 2026)",
    },
    {
        "id": "qwen25-coder-32b-q4km", "name": "Qwen2.5-Coder 32B", "quant": "Q4_K_M",
        "kind": "dense", "params_b": 32, "active_b": 32, "layers": 64,
        "file": "", "size_gb": 19.85, "bytes": 0, "sha256": "", "repo": "", "license": "Apache-2.0",
        "runner": "stock", "runner_note": "any llama.cpp or LM Studio",
        "context": 32768, "thinking": False, "sampling": {}, "match": ["qwen2.5-coder-32b"],
    },
]


def entry(model_id: str) -> Optional[Dict[str, Any]]:
    return next((m for m in CATALOG if m["id"] == model_id), None)


def profile_for(model_id: str) -> Dict[str, Any]:
    """Find a model profile by ID or match pattern from CATALOG or SERVED_PROFILES.

    Returns the full profile dict if found, otherwise empty dict.
    """
    # Check CATALOG first
    for m in CATALOG:
        if m["id"] == model_id:
            return m
        if model_id in m.get("match", []):
            return m

    # Check SERVED_PROFILES
    for p in SERVED_PROFILES:
        if p["id"] == model_id:
            return p
        if model_id in p.get("match", []):
            return p

    return {}


def reasoning_params(profile: Dict[str, Any], level: str) -> Dict[str, Any]:
    """Get reasoning parameters for a model profile at a given effort level.

    Args:
        profile: Model profile dict with 'thinking', 'efforts', 'budget_field', 'budgets', 'auto_as'
        level: Effort level ("off", "low", "medium", "high", "max", "auto")

    Returns:
        Dict with reasoning parameters (reasoning_effort, thinking_budget_tokens, reasoning_budget_tokens, etc.)
    """
    if not profile or not profile.get("thinking"):
        return {}

    efforts = profile.get("efforts", {})
    budget_field = profile.get("budget_field")
    budgets = profile.get("budgets", {})
    auto_as = profile.get("auto_as", "medium")

    # Normalize level
    if level == "auto":
        level = auto_as

    # Get the effort word for this level
    effort_word = efforts.get(level)
    if effort_word is None:
        # Try 'auto' as fallback
        effort_word = efforts.get(auto_as, "medium")

    result: Dict[str, Any] = {}

    # Handle budget field (thinking_budget_tokens or reasoning_budget_tokens)
    if budget_field:
        if level == "off":
            # Off means no budget constraint
            result[budget_field] = None
        else:
            result[budget_field] = budgets.get(level, budgets.get("medium", 4096))

    # Handle reasoning_effort
    # For models that write effort into prompt (like Strata), use effort_word
    # For models that don't, may need different handling
    if level == "off":
        # If model has no word for "off", it thinks as little as it can
        off_word = efforts.get("off")
        if off_word:
            result["reasoning_effort"] = off_word
        else:
            result["reasoning_effort"] = efforts.get("low", "low")
    else:
        result["reasoning_effort"] = effort_word

    return result


#: Models served by something else (not downloaded here) whose own words for effort are known.
#: Strata's Qwen3.8-Flash-Next thinks at its highest by default; it takes none, low, medium, high.
#: Its template writes "Reasoning effort is set to low/xhigh" at the very start of the prompt, so moving
#: between those levels makes the server read the conversation again. Medium and none write
#: nothing there, so every level is medium (or none) with a thinking budget instead: the same start
#: every time, and the budget (reasoning_budget_tokens, which Strata closes the thinking at) sets the length.
SERVED_PROFILES = [
    {"id": "qwen3.8-flash-next", "match": ["qwen3.8-flash-next", "flash-next"], "thinking": True, "context": 262144,
     "efforts": {"off": "none", "low": "medium", "medium": "medium", "high": "medium"}, "calm": "medium",
     "budget_field": "reasoning_budget_tokens", "budgets": {"low": 1024, "medium": 4096, "high": 16384},
     "auto_as": "medium"},   # nothing sent would be the server's default level, with its own start
]

# --------------------------------------------------------- unified catalog ---


def unify_catalog(hw: Dict[str, Any], freellmapi_models: List[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
    """Unify Comet CATALOG, local runner models, and freellmapi models into a single catalog.

    Returns enriched model entries with fit analysis and source information.
    """
    from . import machine

    # Start with Comet's internal catalog
    unified = []

    for m in CATALOG:
        # Get fit analysis
        placement = fit(m, hw)

        # Find file location
        files = find_files(m["dir"] if hasattr(m, 'dir') else "")
        # Actually we need the models dir from the app context
        # For now, use the general find_files
        all_files = find_files(os.path.join(os.getcwd(), "models"))

        path = located(m, all_files)

        # Get source info
        source = m.get("source", "comet")

        # Add runner/model info from local runners
        runner_info = {}
        try:
            from .models import LocalRunners
            # We'll add this later when we have app context
            runner_info = {"runner": m.get("runner", "stock")}
        except Exception:
            pass

        unified.append({
            "id": m["id"],
            "name": m["name"],
            "quant": m.get("quant", ""),
            "kind": m.get("kind", "dense"),
            "params_b": m.get("params_b", 0),
            "active_b": m.get("active_b", 0),
            "layers": m.get("layers", 0),
            "file": m.get("file", ""),
            "size_gb": m.get("size_gb", 0),
            "bytes": m.get("bytes", 0),
            "sha256": m.get("sha256", ""),
            "repo": m.get("repo", ""),
            "license": m.get("license", ""),
            "runner": m.get("runner", "stock"),
            "runner_note": m.get("runner_note", ""),
            "context": m.get("context", 32768),
            "thinking": m.get("thinking", False),
            "sampling": m.get("sampling", {}),
            "match": m.get("match", []),
            "issues": list(m.get("issues") or []),
            "issues_as_of": m.get("issues_as_of", ""),
            "advice": m.get("advice", ""),
            "verdict": placement.get("verdict", "unknown"),
            "how": placement.get("how", ""),
            "why": placement.get("why", []),
            "flags": placement.get("flags", []),
            "context_adj": placement.get("context", 32768),
            "installed": bool(path),
            "path": path,
            "source": source,
            "unified": True,
        })

    # Add freellmapi models
    if freellmapi_models:
        for m in freellmapi_models:
            unified.append({
                "id": m.get("id", ""),
                "name": m.get("name", m.get("model", "")),
                "kind": "dense",
                "params_b": 0,
                "active_b": 0,
                "layers": 0,
                "file": "",
                "size_gb": 0,
                "bytes": 0,
                "sha256": "",
                "repo": m.get("provider", ""),
                "license": "",
                "runner": "freellmapi",
                "runner_note": "External provider model",
                "context": m.get("context", 32768),
                "thinking": False,
                "sampling": {},
                "match": [],
                "issues": [],
                "issues_as_of": "",
                "advice": "",
                "verdict": "unknown",
                "how": "External API model",
                "why": ["Available through freellmapi proxy"],
                "flags": [],
                "context_adj": m.get("context", 32768),
                "installed": False,
                "path": "",
                "source": m.get("provider", "freellmapi"),
                "unified": True,
                "freellmapi_info": m,
            })

    return unified


def fit(model: Dict[str, Any], hw: Dict[str, Any]) -> Dict[str, Any]:
    """How this model would run on this machine. Every figure in it is an estimate from sizes."""
    size = float(model["size_gb"])
    vram = float(hw.get("vram_gb") or 0)
    ram = float(hw.get("ram_gb") or 0)
    card = max(0.0, vram - 1.5)          # room for the context and the desktop
    spare_ram = max(0.0, ram - 4.0)      # room for Windows and the app
    out: Dict[str, Any] = {"verdict": "", "how": "", "why": [], "flags": [], "context": 32768}
    if not ram:
        out.update(verdict="unknown", how="This computer's memory could not be read, so nothing can be said.")
        return out
    if model["kind"] == "moe":
        if size + 1 > card + spare_ram:
            out.update(verdict="no", how="Does not run here.")
            out["why"].append(f"the whole {size:.1f} GB file must sit in graphics memory plus memory, and about "
                              f"{card + spare_ram:.0f} GB of that is free to use")
            return out
        if size <= card:
            out.update(verdict="gpu", how="Runs entirely on the graphics card.", flags=["-ngl", "99"])
            return out
        if vram < 4:
            out["ram_gb"] = round(size + 1.0, 1)
            out.update(verdict="cpu", how="Runs from memory on the processor. Only a few billion of its parameters "
                                          "are used per word, so this is usable, but slower than with a graphics card.",
                       flags=["-ngl", "0"])
            return out
        layers = int(model.get("layers") or 40)
        shared = size * 0.10                       # attention and shared layers: always on the card
        per_layer = size * 0.90 / layers           # the experts of one layer
        on_card = max(0, min(layers, int((card - shared) / per_layer)))
        cpu_layers = min(layers, layers - on_card + 2)   # two layers of margin
        out["ram_gb"] = round(size - (shared + per_layer * (layers - cpu_layers)) + 1.0, 1)
        out.update(
            verdict="split",
            how=(f"Runs with the shared layers and the experts of about {layers - cpu_layers} of {layers} layers on the "
                 f"graphics card and the rest in memory. Only about {model['active_b']} of its {model['params_b']} billion "
                 "parameters are used per word, so the part in memory costs little speed."),
            # weights kept off the card are loaded into memory outright: read through the file
            # mapping they are paged in and out, which llama.cpp itself warns is slow
            flags=["-ngl", "99", "--n-cpu-moe", str(cpu_layers), "--load-mode", "none"],
        )
        out["why"].append(f"needs about {out['ram_gb']:.0f} GB of free memory beside the card; this computer has {ram:.0f} GB in all")
        return out
    # a dense model: every layer is used for every word
    if size <= card:
        out.update(verdict="gpu", how="Runs entirely on the graphics card.", flags=["-ngl", "99"])
        if card - size < 1.0:
            out["why"].append("it fits with under 1 GB to spare, so keep the context small")
            out["context"] = 8192
        return out
    if size + 1 <= card + spare_ram and vram >= 4:
        layers = int(model.get("layers") or 32)
        on_card = max(1, int(layers * card / size))
        out["ram_gb"] = round(size * (1 - on_card / layers) + 1.0, 1)
        out.update(verdict="slow", how=(f"Loads, with about {on_card} of {layers} layers on the graphics card, but every "
                                        "layer is needed for every word, so the part in memory makes it slow."),
                   flags=["-ngl", str(on_card)])
        out["why"].append("measured here with a 14B model half off the card: 1 to 3 tokens a second")
        return out
    out.update(verdict="no", how="Does not run here.")
    out["why"].append(f"the {size:.1f} GB file needs more than the {card + spare_ram:.0f} GB this computer can give it")
    return out


def command(model: Dict[str, Any], placement: Dict[str, Any], path: str, binary: str = "llama-server",
            sleep_minutes: float = 0) -> List[str]:
    """The command that starts this model here, as a list of arguments."""
    args = [binary, "-m", path] + list(placement.get("flags") or [])
    if "--load-mode" not in args:
        # Measured here with a model wholly on the card: left to map the file, the server held 6.9 GB
        # of ordinary memory for nothing; loading it outright, 1 GB.
        args += ["--load-mode", "none"]
    # The server keeps finished conversations in memory to resume them, up to 8 GB unless told.
    # Measured: that took another 1.7 GB within four requests. One conversation needs little.
    args += ["--cache-ram", "1024"]
    # No compressed conversation cache (--cache-type-k/v q8_0). It came from a command posted for
    # another model; measured here, it makes Bonsai answer a long prompt with nothing but slashes,
    # where the plain cache answers correctly. Nothing is compressed unless it is measured to work.
    args += ["-c", str(placement.get("context") or 32768), "-fa", "on", "--jinja", "-np", "1"]
    flag = {"temperature": "--temp", "top_p": "--top-p", "top_k": "--top-k", "min_p": "--min-p"}
    for key, value in (model.get("sampling") or {}).items():
        if key in flag:
            args += [flag[key], str(value)]
    # replacing an old tool result in the middle of a conversation must not make the server read
    # everything after it again: let it shift what it already has
    args += ["--cache-reuse", "256", "-a", model["id"]]
    if sleep_minutes and sleep_minutes > 0:
        # free the graphics card and memory when nothing has asked for a while; it loads again on the next request
        args += ["--sleep-idle-seconds", str(int(sleep_minutes * 60))]
    args += ["--host", "127.0.0.1", "--port", str(PORT)]
    return args


_INI_KEYS = {"-ngl": "n-gpu-layers", "--n-cpu-moe": "n-cpu-moe", "-c": "c", "--temp": "temp", "--top-p": "top-p",
             "--top-k": "top-k", "--min-p": "min-p"}


def presets(rows: List[Dict[str, Any]], sleep_minutes: float = 0) -> str:
    """A llama-server presets file for several models: one section each, with its own placement.

    With this file the server runs as a router: it keeps one model loaded and swaps to another
    when a request names it.
    """
    lines = ["version = 1", "", "; written by Comet: settings shared by every model", "[*]",
             "flash-attn = on", "jinja = true", "parallel = 1",
             "cache-reuse = 256", "load-mode = none", "cache-ram = 1024"]
    if sleep_minutes and sleep_minutes > 0:
        lines.append(f"sleep-idle-seconds = {int(sleep_minutes * 60)}")
    for row in rows:
        m, placement = row["model"], row["placement"]
        lines += ["", f"[{m['id']}]", f"model = {row['path']}", f"c = {placement.get('context') or 32768}"]
        flags = list(placement.get("flags") or [])
        for key, value in zip(flags[::2], flags[1::2]):
            if key in _INI_KEYS:
                lines.append(f"{_INI_KEYS[key]} = {value}")
            elif key == "--load-mode":
                pass   # the same for every model: set once above
        for key, value in (m.get("sampling") or {}).items():
            lines.append(f"{key.replace('_', '-').replace('temperature', 'temp')} = {value}")
    return "\n".join(lines) + "\n"


def router_command(preset_path: str, binary: str = "llama-server", at_once: int = 1) -> List[str]:
    """Start llama-server with no model of its own: it loads whichever one a request names."""
    return [binary, "--models-preset", preset_path, "--models-max", str(max(1, int(at_once))),
            "--host", "127.0.0.1", "--port", str(PORT)]


def shown(args: List[str]) -> str:
    return " ".join(f'"{a}"' if " " in a else a for a in args)


# ------------------------------------------------------------------ files ---


def find_files(models_dir: str) -> Dict[str, str]:
    """GGUF files already on this computer, by file name. Looks where they usually are."""
    home = os.path.expanduser("~")
    roots = [models_dir, os.path.join(home, ".lmstudio", "models"), os.path.join(home, ".cache", "lm-studio", "models"),
             os.path.join(home, "colibri-models"), os.path.join(home, "models")]
    for part in os.environ.get("PATH", "").split(os.pathsep):   # LM Studio may live under another account's folder
        if ".lmstudio" in part:
            roots.append(os.path.join(part[:part.index(".lmstudio")], ".lmstudio", "models"))
    cached = _FILES.get(models_dir)
    if cached and time.monotonic() - cached[0] < 8.0:
        return dict(cached[1])
    found: Dict[str, str] = {}
    for root in roots:
        if not os.path.isdir(root):
            continue
        base_depth = root.rstrip(os.sep).count(os.sep)
        for folder, dirs, files in os.walk(root):
            if folder.count(os.sep) - base_depth >= 4:
                dirs[:] = []
            for name in files:
                if name.lower().endswith(".gguf") and name not in found:
                    found[name] = os.path.join(folder, name)
    _FILES[models_dir] = (time.monotonic(), dict(found))
    return found


_FILES: Dict[str, Any] = {}


def located(model: Dict[str, Any], files: Dict[str, str]) -> str:
    """Where this model's file is on this computer, or ""."""
    if model.get("file") and model["file"] in files:
        return files[model["file"]]
    if not model.get("file"):   # known by name only: any file that carries the name
        for name, path in files.items():
            low = name.lower().replace("_", "-")
            if any(tag in low for tag in model.get("match") or []) and "mmproj" not in low:
                return path
    return ""


def find_runner(setting: str = "", workspace: str = "", kind: str = "stock") -> str:
    """The llama-server program for a model, or "" when it is not installed.

    Two kinds are kept apart, because each can only run its own models: the ordinary llama.cpp
    ("stock", folders named llama-*) and PrismML's build ("fork", folders named prism-*), which
    the Bonsai files need. Looked for in Comet's own runners folder (newest first); for the
    ordinary kind also where you said it is and on the PATH.
    """
    prefix = "prism-" if kind == "fork" else "llama-"
    own: List[str] = []
    runners = os.path.join(workspace, "runners") if workspace else ""
    if runners and os.path.isdir(runners):
        for folder in sorted(os.listdir(runners), reverse=True):
            if folder.lower().startswith(prefix):
                for name in ("llama-server.exe", "llama-server"):
                    own.append(os.path.join(runners, folder, name))
    elsewhere = [setting, shutil.which("llama-server") or "", shutil.which("llama-server.exe") or ""] if kind != "fork" else []
    for candidate in own + elsewhere:
        if candidate and os.path.isfile(candidate):
            return candidate
    return ""


# ---------------------------------------------------------------- machine ---


def hardware(models_dir: str) -> Dict[str, Any]:
    from . import machine

    snap = machine.snapshot()
    gpu = snap.get("gpu") or {}
    try:
        os.makedirs(models_dir, exist_ok=True)
        disk_free = round(shutil.disk_usage(models_dir).free / 1024 ** 3, 1)
    except OSError:
        disk_free = None
    return {
        "gpu": gpu.get("name") or "", "vram_gb": gpu.get("total_gb"), "vram_used_gb": gpu.get("used_gb"),
        "ram_gb": (snap.get("memory") or {}).get("total_gb"), "ram_free_gb": (snap.get("memory") or {}).get("free_gb"),
        "cores": (snap.get("cpu") or {}).get("cores"), "disk_free_gb": disk_free,
    }


# ---------------------------------------------------------------- Models ---


class Models:
    """One per app: the catalog against this machine, downloads, and the model server."""

    def __init__(self, app):
        self.app = app
        self.dir = os.path.join(app.workspace, "models")
        self._lock = threading.Lock()
        self.download: Dict[str, Any] = {}     # the one download in progress, or the last one's outcome
        self._cancel = threading.Event()
        self.process: Optional[subprocess.Popen] = None
        self.running: Dict[str, Any] = {}
        self.router = False   # the server was started for several models and swaps between them
        self.hub = HUB
        self.runners = LocalRunners(self)
        import atexit

        # A model server holds many gigabytes of memory and VRAM. Started from here, it must not
        # outlive this program: the desktop app ends the whole process group, but `python webui.py`
        # stopped with Ctrl-C left llama-server running with nothing talking to it.
        atexit.register(self.stop)

    def _sleep(self) -> float:
        try:
            return max(0.0, float(self.app.settings.get("model_sleep_minutes", 15)))
        except (TypeError, ValueError):
            return 15.0

    def _announce(self) -> None:
        try:
            self.app.bus.emit("models", {}, transient=True)
        except Exception:  # noqa: BLE001
            pass

    # --------------------------------------------------------------- overview ---

    def overview(self) -> Dict[str, Any]:
        hw = hardware(self.dir)
        files = find_files(self.dir)
        setting = str(self.app.settings.get("llama_server_path") or "")
        runner = find_runner(setting, self.app.workspace)
        fork = find_runner(setting, self.app.workspace, "fork")
        rows = []
        for m in CATALOG:
            path = located(m, files)
            if path and not m["bytes"]:   # known by name only: its real size is the file's
                try:
                    m = dict(m, size_gb=round(os.path.getsize(path) / 1e9, 2))
                except OSError:
                    pass
            placement = fit(m, hw)
            part = os.path.join(self.dir, m["file"] + ".part") if m["file"] else ""
            row = {k: m.get(k) for k in ("id", "name", "quant", "kind", "params_b", "active_b", "size_gb", "repo",
                                             "license", "runner", "runner_note", "reported", "measured", "thinking", "file")}
            row.update(
                verdict=placement["verdict"], how=placement["how"], why=placement["why"],
                installed=bool(path), path=path,
                partial_gb=round(os.path.getsize(part) / 1e9, 2) if part and os.path.isfile(part) else 0,
                can_download=bool(m["file"] and m["repo"] and not path),
                enough_disk=hw["disk_free_gb"] is None or hw["disk_free_gb"] > m["size_gb"] + 5,
                source=f"{HUB}/{m['repo']}" if m["repo"] else "",
                command=shown(command(m, placement, path or os.path.join(self.dir, m["file"] or "model.gguf"),
                                      (fork if m.get("runner") == "fork" else runner) or "llama-server",
                                      self._sleep())) if placement["verdict"] not in ("no", "unknown") else "",
                runner_ready=bool(fork if m.get("runner") == "fork" else runner),
                issues=list(m.get("issues") or []), issues_as_of=m.get("issues_as_of", ""), advice=m.get("advice", ""),
                results=self.app.store.bench_results(m["id"]) if hasattr(self.app.store, "bench_results") else [],
            )
            rows.append(row)

        # Add Ollama and LM Studio models from runners
        ollama_models = self.runners.ollama.get_models()
        lmstudio_models = self.runners.lmstudio.get_models()
        llama_server_models = self.runners.llama_server.get_models()

        return {
            "hardware": hw,
            "models": rows,
            "runner": runner,
            "runner_found": bool(runner),
            "download": dict(self.download),
            "running": self.status(),
            "port": PORT,
            "folder": self.dir,
            "runners": {
                "llama.cpp": self.runners.ollama.status(),  # alias
                "ollama": self.runners.ollama.status(),
                "lmstudio": self.runners.lmstudio.status(),
                "llama-server": self.runners.llama_server.status(),
            },
            "ollama_models": ollama_models,
            "lmstudio_models": lmstudio_models,
            "llama_server_models": llama_server_models,
        }

    # ------------------------------------------------------- Ollama / LM Studio / llama-server ---

    def ollama_status(self) -> Dict[str, Any]:
        """Get Ollama server status and models."""
        return {
            "running": self.runners.ollama.is_running(),
            "url": self.runners.ollama.default_url,
            "models": self.runners.ollama.get_models(),
        }

    def ollama_start(self) -> Dict[str, Any]:
        """Start Ollama server."""
        return self.runners.ollama.start()

    def ollama_stop(self) -> Dict[str, Any]:
        """Stop Ollama server."""
        return self.runners.ollama.stop()

    def ollama_pull(self, name: str) -> Dict[str, Any]:
        """Pull a model from Ollama library."""
        return self.runners.ollama.pull_model(name)

    def ollama_delete(self, name: str) -> bool:
        """Delete a model from Ollama."""
        return self.runners.ollama.delete_model(name)

    def ollama_health_check(self) -> Dict[str, Any]:
        """Check Ollama server health."""
        return self.runners.ollama.health_check()

    def lmstudio_status(self) -> Dict[str, Any]:
        """Get LM Studio server status and models."""
        return {
            "running": self.runners.lmstudio.is_running(),
            "url": self.runners.lmstudio.default_url,
            "models": self.runners.lmstudio.get_models(),
        }

    def lmstudio_start(self) -> Dict[str, Any]:
        """Check LM Studio server (starts with LM Studio GUI)."""
        return self.runners.lmstudio.start()

    def lmstudio_stop(self) -> Dict[str, Any]:
        """LM Studio server stops with the GUI app."""
        return self.runners.lmstudio.stop()

    def lmstudio_health_check(self) -> Dict[str, Any]:
        """Check LM Studio server health."""
        return self.runners.lmstudio.health_check()

    def llama_server_status(self) -> Dict[str, Any]:
        """Get llama-server status and models."""
        return {
            "running": self.runners.llama_server.is_running(),
            "url": self.runners.llama_server.default_url,
            "models": self.runners.llama_server.get_models(),
        }

    def llama_server_start(self) -> Dict[str, Any]:
        """Start llama-server."""
        return self.runners.llama_server.start()

    def llama_server_stop(self) -> Dict[str, Any]:
        """Stop llama-server."""
        return self.runners.llama_server.stop()

    def llama_server_health_check(self) -> Dict[str, Any]:
        """Check llama-server health."""
        return self.runners.llama_server.health_check()

    def llama_server_pull(self, name: str) -> Dict[str, Any]:
        """Pull/download a model for llama-server."""
        return self.runners.llama_server.pull_model(name)

    def llama_server_get_model_info(self, model_id: str) -> Optional[Dict[str, Any]]:
        """Get info for a specific llama-server model."""
        return self.runners.llama_server.get_model_info(model_id)

    def all_runners_status(self) -> Dict[str, Any]:
        """Get status of all local runners."""
        return self.runners.get_all_runners()

    def all_models(self) -> Dict[str, Any]:
        """Get all models from all runners."""
        return self.runners.get_all_models()

    # -------------------------------------------------------------- download ---

    def start_download(self, model_id: str) -> Dict[str, Any]:
        m = entry(model_id)
        if m is None or not m["file"] or not m["repo"]:
            raise ValueError("that model has no file to download")
        with self._lock:
            if self.download.get("state") == "downloading":
                raise RuntimeError("another download is already running")
            hw = hardware(self.dir)
            part = os.path.join(self.dir, m["file"] + ".part")
            have = os.path.getsize(part) if os.path.isfile(part) else 0
            need = (m["bytes"] - have) / 1024 ** 3
            if hw["disk_free_gb"] is not None and hw["disk_free_gb"] < need + 2:
                raise RuntimeError(f"needs {need:.1f} GB free in {self.dir}; there is {hw['disk_free_gb']} GB")
            self._cancel.clear()
            self.download = {"id": model_id, "file": m["file"], "state": "downloading", "done": have,
                             "total": m["bytes"], "speed": 0.0, "error": "", "started": time.time()}
        threading.Thread(target=self._download, args=(m,), name="model-download", daemon=True).start()
        self._announce()
        return dict(self.download)

    def cancel_download(self) -> None:
        self._cancel.set()

    def _download(self, m: Dict[str, Any]) -> None:
        final = os.path.join(self.dir, m["file"])
        part = final + ".part"
        state = self.download
        try:
            os.makedirs(self.dir, exist_ok=True)
            have = os.path.getsize(part) if os.path.isfile(part) else 0
            if have < m["bytes"]:
                url = f"{self.hub}/{m['repo']}/resolve/main/{m['file']}"
                req = urllib.request.Request(url, headers={"Range": f"bytes={have}-", "User-Agent": "Comet"})
                with urllib.request.urlopen(req, timeout=60) as resp:
                    if have and resp.status != 206:   # the server sent the whole file again: start over
                        have = 0
                    with open(part, "ab" if have else "wb") as out:
                        mark, mark_at = have, time.time()
                        while True:
                            if self._cancel.is_set():
                                state.update(state="paused", done=have)
                                self._announce()
                                return
                            chunk = resp.read(1024 * 1024)
                            if not chunk:
                                break
                            out.write(chunk)
                            have += len(chunk)
                            now = time.time()
                            if now - mark_at >= 1.0:
                                state.update(done=have, speed=(have - mark) / (now - mark_at))
                                mark, mark_at = have, now
                                self._announce()
            state.update(done=have, state="checking")
            self._announce()
            if m["bytes"] and have != m["bytes"]:
                raise RuntimeError(f"the file is {have} bytes but should be {m['bytes']}; press Download to carry on")
            if m["sha256"]:
                digest = hashlib.sha256()
                with open(part, "rb") as fh:
                    for block in iter(lambda: fh.read(4 * 1024 * 1024), b""):
                        digest.update(block)
                if digest.hexdigest() != m["sha256"]:
                    os.replace(part, part + ".bad")
                    raise RuntimeError("the file does not match the publisher's checksum, so it was set aside "
                                       "(.part.bad) and not installed")
            os.replace(part, final)
            _FILES.clear()
            state.update(state="done", path=final)
            self.app.store.add_activity(None, "model", f"Downloaded {m['file']}", f"{m['size_gb']} GB from {m['repo']}")
        except Exception as exc:  # noqa: BLE001 - reported on the page
            state.update(state="failed", error=f"{type(exc).__name__}: {exc}"[:300])
        finally:
            self._announce()

    # ----------------------------------------------------------------- server ---

    def status(self) -> Dict[str, Any]:
        proc = self.process
        if proc is None:
            why = getattr(self, "stopped_for", "")
            return {"state": "stopped", "why": why} if why else {"state": "stopped"}
        code = proc.poll()
        if code is not None:
            out = dict(self.running, state="exited", exit=code, log=self.log_tail(12))
            return out
        if self.router:
            return self._router_status(proc)
        ready = self.running.get("ready")
        asleep = False
        try:   # /health and /props do not wake a sleeping model or reset its idle timer
            if not ready:
                with urllib.request.urlopen(f"http://127.0.0.1:{PORT}/health", timeout=0.8) as resp:
                    ready = resp.status == 200
                self.running["ready"] = ready
            if ready:
                with urllib.request.urlopen(f"http://127.0.0.1:{PORT}/props", timeout=0.8) as resp:
                    asleep = bool(json.loads(resp.read().decode("utf-8", "replace")).get("is_sleeping"))
        except Exception:  # noqa: BLE001 - still loading, or an older server without /props
            pass
        return dict(self.running, state="asleep" if asleep else "ready" if ready else "loading", pid=proc.pid)

    def _router_status(self, proc: subprocess.Popen) -> Dict[str, Any]:
        """Which of the several models is loaded, loading, asleep or not loaded right now."""
        each: Dict[str, str] = {}
        ready = False
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{PORT}/models", timeout=1.0) as resp:
                data = json.loads(resp.read().decode("utf-8", "replace"))
            ready = True
            for item in data.get("data") or []:
                status = item.get("status") or {}
                each[str(item.get("id"))] = "failed" if status.get("failed") else str(status.get("value") or "unloaded")
        except Exception:  # noqa: BLE001 - still starting
            pass
        self.running["ready"] = ready
        loaded = [k for k, v in each.items() if v in ("loaded", "sleeping")]
        return dict(self.running, state="ready" if ready else "loading", pid=proc.pid, router=True, each=each,
                    loaded=loaded)

    def start_router(self) -> Dict[str, Any]:
        """Start one server for every installed model that the ordinary llama.cpp can run."""
        if self.process is not None and self.process.poll() is None:
            raise RuntimeError("a model is already running; stop it first")
        runner = find_runner(str(self.app.settings.get("llama_server_path") or ""), self.app.workspace)
        if not runner:
            raise RuntimeError("llama-server is not installed (or not on the PATH). Install llama.cpp, or set its "
                               "location in Settings, Models.")
        hw = hardware(self.dir)
        files = find_files(self.dir)
        rows, left_out = [], []
        for m in CATALOG:
            path = located(m, files)
            if not path:
                continue
            if m.get("runner") != "stock":
                left_out.append(f"{m['name']} {m['quant']} (needs its publisher's own llama.cpp)")
                continue
            sized = dict(m, size_gb=round(os.path.getsize(path) / 1e9, 2)) if not m["bytes"] else m
            placement = fit(sized, hw)
            if placement["verdict"] in ("no", "unknown"):
                left_out.append(f"{m['name']} {m['quant']} (does not run here)")
                continue
            rows.append({"model": m, "path": path, "placement": placement})
        if len(rows) < 2:
            raise RuntimeError("switching needs at least two installed models the ordinary llama.cpp can run; "
                               f"{len(rows)} found")
        os.makedirs(self.dir, exist_ok=True)
        preset_path = os.path.join(self.dir, "models.ini")
        with open(preset_path, "w", encoding="utf-8") as fh:
            fh.write(presets(rows, self._sleep()))
        at_once = int(self.app.settings.get("models_at_once") or 1)
        args = router_command(preset_path, runner, at_once)
        log = self._open_log("$ " + shown(args))
        flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
        self.process = subprocess.Popen(args, stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                                        creationflags=flags)
        self.router = True
        ids = [r["model"]["id"] for r in rows]
        self.running = {"id": "", "name": f"{len(ids)} models, {at_once} loaded at a time", "command": shown(args),
                        "started": time.time(), "ready": False, "models": ids, "left_out": left_out}
        self.app.config.providers["local"] = {"base_url": f"http://127.0.0.1:{PORT}/v1", "api_key_env": "", "models": ids}
        self.app.store.add_activity(None, "model", f"Started {len(ids)} models to switch between", ", ".join(ids)[:300])
        self._announce()
        return self.status()

    def _router_call(self, action: str, model_id: str) -> None:
        if not self.router or self.process is None or self.process.poll() is not None:
            raise RuntimeError("the models are not running")
        if model_id not in (self.running.get("models") or []):
            raise ValueError("no such model")
        req = urllib.request.Request(f"http://127.0.0.1:{PORT}/models/{action}",
                                     data=json.dumps({"model": model_id}).encode("utf-8"),
                                     headers={"Content-Type": "application/json"}, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=5) as resp:
                resp.read()
        except Exception as exc:  # noqa: BLE001
            raise RuntimeError(f"the model server did not accept that ({type(exc).__name__})") from exc
        self._announce()

    def load(self, model_id: str) -> None:
        self._router_call("load", model_id)

    def unload(self, model_id: str) -> None:
        self._router_call("unload", model_id)

    def log_tail(self, lines: int = 40) -> str:
        try:
            with open(os.path.join(self.dir, "server.log"), "r", encoding="utf-8", errors="replace") as fh:
                return "".join(fh.readlines()[-lines:])
        except OSError:
            return ""

    def start(self, model_id: str) -> Dict[str, Any]:
        m = entry(model_id)
        if m is None:
            raise ValueError("no such model")
        if self.process is not None and self.process.poll() is None:
            raise RuntimeError("a model is already running; stop it first")
        runner = find_runner(str(self.app.settings.get("llama_server_path") or ""), self.app.workspace,
                             m.get("runner") or "stock")
        if not runner:
            if m.get("runner") == "fork":
                raise RuntimeError("this model needs PrismML's build of llama.cpp, which is not installed "
                                   "(it goes in the runners folder, in a folder named prism-...)")
            raise RuntimeError("llama-server is not installed (or not on the PATH). Install llama.cpp, or set its "
                               "location in Settings, Models.")
        path = located(m, find_files(self.dir))
        if not path:
            raise RuntimeError("the model file is not on this computer yet")
        hw = hardware(self.dir)
        placement = fit(m, hw)
        if placement["verdict"] in ("no", "unknown"):
            raise RuntimeError(placement["how"] + " " + "; ".join(placement["why"]))
        floor = float(self.app.settings.get("min_free_ram_gb") or 0)
        need = float(placement.get("ram_gb") or 0) + max(floor, 1.5)
        if hw["ram_free_gb"] is not None and hw["ram_free_gb"] < need:
            # found out the hard way: started with too little free, it loads, then the whole machine pages
            raise RuntimeError(
                f"this model needs about {placement.get('ram_gb') or 0:.0f} GB of free memory beside the graphics card, "
                f"with {max(floor, 1.5):.1f} GB left over for everything else, and {hw['ram_free_gb']} GB is free right "
                f"now. Close about {need - hw['ram_free_gb']:.0f} GB worth of other programs and try again.")
        args = command(m, placement, path, runner, self._sleep())
        log = self._open_log("$ " + shown(args))
        flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
        self.process = subprocess.Popen(args, stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                                        creationflags=flags)
        self.router = False
        self.stopped_for = ""
        self.running = {"id": model_id, "name": f"{m['name']} {m['quant']}", "command": shown(args),
                        "started": time.time(), "ready": False, "context": placement["context"]}
        # the app can talk to it straight away: a provider named "local"
        self.app.config.providers["local"] = {"base_url": f"http://127.0.0.1:{PORT}/v1", "api_key_env": "",
                                              "models": [m["id"]]}
        self.app.store.add_activity(None, "model", f"Started {m['name']} {m['quant']}", shown(args)[:300])
        self._watch_memory()
        self._announce()
        return self.status()

    def _watch_memory(self) -> None:
        """Stop the model server if it leaves the computer without memory.

        A model that does not quite fit still loads; then everything else is pushed to disk and
        the machine crawls. Free memory under the floor on three looks in a row, and the server
        is stopped with the reason recorded.
        """
        proc = self.process

        def watch() -> None:
            from . import machine

            low = 0
            while self.process is proc and proc is not None and proc.poll() is None:
                time.sleep(4)
                free = machine.memory().get("free_gb")
                low = low + 1 if free is not None and free < 0.6 else 0
                if low >= 3 and self.process is proc:
                    self.stop()
                    self.running = {}
                    self.stopped_for = (f"It was stopped to protect this computer: free memory fell to {free} GB "
                                        "while it was loaded. Close other programs, or use a smaller file.")
                    try:
                        self.app.store.add_activity(None, "model", "Stopped the model: the computer ran out of memory",
                                                    self.stopped_for, "error")
                    except Exception:  # noqa: BLE001
                        pass
                    self._announce()
                    return

        threading.Thread(target=watch, name="model-memory", daemon=True).start()

    def _open_log(self, first_line: str):
        """The model server's log, kept open only while that server runs."""
        self._close_log()
        os.makedirs(self.dir, exist_ok=True)
        self._log = open(os.path.join(self.dir, "server.log"), "w", encoding="utf-8", errors="replace")
        self._log.write(first_line + "\n")
        self._log.flush()
        return self._log

    def _close_log(self) -> None:
        log, self._log = getattr(self, "_log", None), None
        if log is not None:
            try:
                log.close()
            except OSError:
                pass

    def stop(self) -> Dict[str, Any]:
        proc, self.process = self.process, None
        if proc is not None and proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()
        self._close_log()
        self.running = {}
        self.router = False
        self._announce()
        return {"state": "stopped"}