"""freellmapi client - communicates with the freellmapi proxy server."""

from __future__ import annotations

import json
import os
import subprocess
import threading
import time
import urllib.request
from typing import Any, Dict, List, Optional


FREELLM_API_PORT = 3000
FREELLM_API_URL = f"http://127.0.0.1:{FREELLM_API_PORT}"


class FreellmapiClient:
    """Client for freellmapi proxy server."""

    def __init__(self, base_url: str = FREELLM_API_URL, api_key: str = "") -> None:
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self._lock = threading.Lock()
        self._catalog_cache: Optional[Dict[str, Any]] = None
        self._cache_time = 0

    def get_catalog(self) -> Dict[str, Any]:
        """Get the model catalog from freellmapi server.

        Returns {models, providers, count}.
        """
        import urllib.request
        import json as _json

        url = f"{self.base_url}/v1/models"
        req = urllib.request.Request(url)
        if self.api_key:
            req.add_header("Authorization", f"Bearer {self.api_key}")

        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                data = _json.loads(resp.read().decode("utf-8"))
                models = data.get("data", [])
                # Also get providers info
                providers_url = f"{self.base_url}/api/providers"
                prov_req = urllib.request.Request(providers_url)
                if self.api_key:
                    prov_req.add_header("Authorization", f"Bearer {self.api_key}")
                try:
                    with urllib.request.urlopen(prov_req, timeout=5) as prov_resp:
                        providers = _json.loads(prov_resp.read().decode("utf-8"))
                except Exception:
                    providers = {}

                result = {
                    "models": models,
                    "providers": providers.get("providers", {}),
                    "count": len(models),
                }
                # Update cache
                with self._lock:
                    self._catalog_cache = result
                    self._cache_time = time.time()
                return result
        except Exception as e:
            return {"models": [], "providers": {}, "count": 0, "error": str(e)}

    def health_check(self) -> Dict[str, Any]:
        """Check if freellmapi server is healthy.

        Returns {status, providers, models} as requested.
        """
        try:
            url = f"{self.base_url}/health"
            req = urllib.request.Request(url)
            if self.api_key:
                req.add_header("Authorization", f"Bearer {self.api_key}")
            with urllib.request.urlopen(req, timeout=3) as resp:
                if resp.status == 200:
                    data = json.loads(resp.read().decode("utf-8"))
                    providers = data.get("providers", [])
                    models = data.get("models", [])
                    return {
                        "status": "healthy",
                        "providers": providers,
                        "models": models,
                    }
        except Exception as e:
            pass
        return {"status": "unhealthy", "providers": [], "models": []}

    def list_models(self, provider: Optional[str] = None) -> List[Dict[str, Any]]:
        """List all models, optionally filtered by provider.

        Returns [{id, name, provider, capabilities}].
        """
        catalog = self.get_catalog()
        models = catalog.get("models", [])
        # Transform to the requested format
        result = []
        for m in models:
            model_info = {
                "id": m.get("id", ""),
                "name": m.get("name", ""),
                "provider": m.get("provider", ""),
                "capabilities": m.get("capabilities", ["language"]),
            }
            if provider:
                if model_info["provider"] == provider:
                    result.append(model_info)
            else:
                result.append(model_info)
        return result

    def chat_completion(
        self, messages: List[Dict[str, Any]], model: str, stream: bool = False
    ) -> Any:
        """Send chat completion request through freellmapi.

        Returns an async generator that yields response chunks.
        """
        import asyncio

        url = f"{self.base_url}/v1/chat/completions"
        payload = {
            "model": model,
            "messages": messages,
            "stream": stream,
        }
        if self.api_key:
            payload["api_key"] = self.api_key

        def _run_sync():
            import urllib.request
            import json as _json

            req = urllib.request.Request(
                url,
                data=_json.dumps(payload).encode("utf-8"),
                headers={
                    "Content-Type": "application/json",
                },
                method="POST",
            )
            try:
                with urllib.request.urlopen(req, timeout=120) as resp:
                    result = _json.loads(resp.read().decode("utf-8"))
                    return result
            except urllib.error.HTTPError as e:
                error_body = e.read().decode("utf-8", "replace")
                raise RuntimeError(f"freellmapi error {e.code}: {error_body}") from e
            except Exception as e:
                raise RuntimeError(f"freellmapi request failed: {e}") from e

        # Run in asyncio event loop and return generator
        loop = asyncio.get_event_loop()

        async def _async_gen():
            # Run the sync call in a thread pool
            result = await loop.run_in_executor(None, _run_sync)
            # Yield the full result as a single chunk
            yield result

        return _async_gen()

    def sync_catalog(self) -> Dict[str, Any]:
        """Trigger catalog refresh from freellmapi server.

        Returns the fresh catalog data.
        """
        import urllib.request
        import json as _json

        url = f"{self.base_url}/v1/models"
        req = urllib.request.Request(url)
        if self.api_key:
            req.add_header("Authorization", f"Bearer {self.api_key}")

        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                data = _json.loads(resp.read().decode("utf-8"))
                models = data.get("data", [])
                # Also get providers info
                providers_url = f"{self.base_url}/api/providers"
                prov_req = urllib.request.Request(providers_url)
                if self.api_key:
                    prov_req.add_header("Authorization", f"Bearer {self.api_key}")
                try:
                    with urllib.request.urlopen(prov_req, timeout=5) as prov_resp:
                        providers = _json.loads(prov_resp.read().decode("utf-8"))
                except Exception:
                    providers = {}

                result = {
                    "models": models,
                    "providers": providers.get("providers", {}),
                    "count": len(models),
                }
                # Update cache
                with self._lock:
                    self._catalog_cache = result
                    self._cache_time = time.time()
                return result
        except Exception as e:
            return {"models": [], "providers": {}, "count": 0, "error": str(e)}

    def get_provider_status(self, provider: str) -> Dict[str, Any]:
        """Get status of a specific provider.

        Returns per-provider health status.
        """
        try:
            url = f"{self.base_url}/api/providers/{provider}/status"
            req = urllib.request.Request(url)
            if self.api_key:
                req.add_header("Authorization", f"Bearer {self.api_key}")
            with urllib.request.urlopen(req, timeout=5) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except Exception as e:
            return {"error": str(e)}


class FreellmapiServer:
    """Manages the freellmapi Node.js server as a subprocess."""

    def __init__(self, app):
        self.app = app
        self.process: Optional[subprocess.Popen] = None
        self._lock = threading.Lock()
        self._port = FREELLM_API_PORT
        self._server_dir = os.path.join(app.workspace, "freellmapi")
        self._config_path = os.path.join(self._server_dir, "config.json")

    def _get_node(self) -> str:
        """Find node executable."""
        import shutil
        node = shutil.which("node") or shutil.which("node.exe")
        if not node:
            # Check common Windows locations
            for path in [
                os.path.join(os.environ.get("PROGRAMFILES", ""), "nodejs", "node.exe"),
                os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "node", "node.exe"),
            ]:
                if os.path.isfile(path):
                    node = path
                    break
        return node or "node"

    def _get_freellmapi_path(self) -> Optional[str]:
        """Find freellmapi server entry point."""
        # Look in workspace freellmapi folder
        server_js = os.path.join(self._server_dir, "server.js")
        if os.path.isfile(server_js):
            return server_js

        # Check if freellmapi is installed globally via npm
        import shutil
        freellmapi_cmd = shutil.which("freellmapi") or shutil.which("freellmapi.cmd")
        if freellmapi_cmd:
            return freellmapi_cmd

        return None

    def ensure_installed(self) -> Dict[str, Any]:
        """Ensure freellmapi is installed (clone repo and npm install if needed)."""
        os.makedirs(self._server_dir, exist_ok=True)

        if os.path.isfile(os.path.join(self._server_dir, "server.js")):
            # Check if node_modules exists
            if os.path.isdir(os.path.join(self._server_dir, "node_modules")):
                return {"installed": True, "path": self._server_dir}

        # Need to install
        return self.install()

    def install(self) -> Dict[str, Any]:
        """Clone freellmapi repo and run npm install."""
        import shutil

        # Clone repo if not exists
        if not os.path.isfile(os.path.join(self._server_dir, "package.json")):
            try:
                result = subprocess.run(
                    ["git", "clone", "https://github.com/tashfeenahmed/freellmapi.git", "."],
                    cwd=self._server_dir,
                    capture_output=True,
                    text=True,
                    timeout=120,
                )
                if result.returncode != 0:
                    return {"installed": False, "error": f"Git clone failed: {result.stderr}"}
            except Exception as e:
                return {"installed": False, "error": f"Git clone error: {e}"}

        # Run npm install
        npm = shutil.which("npm") or shutil.which("npm.cmd")
        if not npm:
            return {"installed": False, "error": "npm not found. Install Node.js from nodejs.org"}

        try:
            result = subprocess.run(
                [npm, "install"],
                cwd=self._server_dir,
                capture_output=True,
                text=True,
                timeout=300,
            )
            if result.returncode != 0:
                return {"installed": False, "error": f"npm install failed: {result.stderr}"}
        except Exception as e:
            return {"installed": False, "error": f"npm install error: {e}"}

        return {"installed": True, "path": self._server_dir}

    def generate_config(self, providers_config: Dict[str, Any] = None) -> Dict[str, Any]:
        """Generate freellmapi config.json."""
        default_config = {
            "port": self._port,
            "providers": {
                "openai": {
                    "enabled": True,
                    "apiKeyEnv": "OPENAI_API_KEY",
                    "baseURL": "https://api.openai.com/v1",
                },
                "anthropic": {
                    "enabled": True,
                    "apiKeyEnv": "ANTHROPIC_API_KEY",
                    "baseURL": "https://api.anthropic.com/v1",
                },
                "google": {
                    "enabled": True,
                    "apiKeyEnv": "GOOGLE_API_KEY",
                    "baseURL": "https://generativelanguage.googleapis.com/v1beta",
                },
                "groq": {
                    "enabled": True,
                    "apiKeyEnv": "GROQ_API_KEY",
                    "baseURL": "https://api.groq.com/openai/v1",
                },
                "deepseek": {
                    "enabled": True,
                    "apiKeyEnv": "DEEPSEEK_API_KEY",
                    "baseURL": "https://api.deepseek.com/v1",
                },
                "openrouter": {
                    "enabled": True,
                    "apiKeyEnv": "OPENROUTER_API_KEY",
                    "baseURL": "https://openrouter.ai/api/v1",
                },
                "together": {
                    "enabled": True,
                    "apiKeyEnv": "TOGETHER_API_KEY",
                    "baseURL": "https://api.together.xyz/v1",
                },
                "fireworks": {
                    "enabled": True,
                    "apiKeyEnv": "FIREWORKS_API_KEY",
                    "baseURL": "https://api.fireworks.ai/inference/v1",
                },
                "perplexity": {
                    "enabled": True,
                    "apiKeyEnv": "PERPLEXITY_API_KEY",
                    "baseURL": "https://api.perplexity.ai",
                },
                "xai": {
                    "enabled": True,
                    "apiKeyEnv": "XAI_API_KEY",
                    "baseURL": "https://api.x.ai/v1",
                },
                "nvidia": {
                    "enabled": True,
                    "apiKeyEnv": "NVIDIA_API_KEY",
                    "baseURL": "https://integrate.api.nvidia.com/v1",
                },
                "sambanova": {
                    "enabled": True,
                    "apiKeyEnv": "SAMBANOVA_API_KEY",
                    "baseURL": "https://api.sambanova.ai/v1",
                },
                "cerebras": {
                    "enabled": True,
                    "apiKeyEnv": "CEREBRAS_API_KEY",
                    "baseURL": "https://api.cerebras.ai/v1",
                },
                "azure": {
                    "enabled": True,
                    "apiKeyEnv": "AZURE_OPENAI_API_KEY",
                    "baseURL": "",  # User must provide
                },
                "local": {
                    "enabled": True,
                    "baseURL": "http://127.0.0.1:8090/v1",
                    "models": [],
                },
                "ollama": {
                    "enabled": True,
                    "baseURL": "http://127.0.0.1:11434/v1",
                },
                "lmstudio": {
                    "enabled": True,
                    "baseURL": "http://127.0.0.1:1234/v1",
                },
            },
        }

        # Merge with user config if provided
        if providers_config:
            for provider_id, config in providers_config.items():
                if provider_id in default_config["providers"]:
                    default_config["providers"][provider_id].update(config)
                else:
                    default_config["providers"][provider_id] = config

        # Write config
        os.makedirs(self._server_dir, exist_ok=True)
        with open(self._config_path, "w", encoding="utf-8") as f:
            json.dump(default_config, f, indent=2)

        return default_config

    def start(self, config: Dict[str, Any] = None) -> Dict[str, Any]:
        """Start freellmapi server."""
        with self._lock:
            if self.process and self.process.poll() is None:
                return {"state": "running", "port": self._port, "pid": self.process.pid}

            # Ensure installed
            install_result = self.ensure_installed()
            if not install_result.get("installed"):
                return {"state": "error", "error": install_result.get("error")}

            # Generate config
            if config:
                self.generate_config(config)
            elif not os.path.isfile(self._config_path):
                self.generate_config()

            # Start server
            server_path = self._get_freellmapi_path()
            if not server_path:
                return {"state": "error", "error": "freellmapi server.js not found"}

            node = self._get_node()

            try:
                flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
                env = os.environ.copy()
                env["NODE_ENV"] = "production"
                env["PORT"] = str(self._port)

                if server_path.endswith(".js"):
                    self.process = subprocess.Popen(
                        [node, server_path],
                        cwd=self._server_dir,
                        env=env,
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                        creationflags=flags,
                    )
                else:
                    self.process = subprocess.Popen(
                        [server_path],
                        cwd=self._server_dir,
                        env=env,
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                        creationflags=flags,
                    )

                # Wait for server to be ready
                for _ in range(30):
                    time.sleep(0.5)
                    client = FreellmapiClient(
                        base_url=f"http://127.0.0.1:{self._port}", api_key=""
                    )
                    health = client.health_check()
                    if health.get("status") == "healthy":
                        return {"state": "running", "port": self._port, "pid": self.process.pid}

                return {"state": "starting", "port": self._port, "pid": self.process.pid}

            except Exception as e:
                return {"state": "error", "error": str(e)}

    def stop(self) -> Dict[str, Any]:
        """Stop freellmapi server."""
        with self._lock:
            if self.process and self.process.poll() is None:
                self.process.terminate()
                try:
                    self.process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    self.process.kill()
                self.process = None
            return {"state": "stopped"}

    def restart(self, config: Dict[str, Any] = None) -> Dict[str, Any]:
        """Restart freellmapi server."""
        self.stop()
        return self.start(config)

    def status(self) -> Dict[str, Any]:
        """Get server status."""
        with self._lock:
            if self.process is None:
                return {"state": "stopped"}
            code = self.process.poll()
            if code is not None:
                return {"state": "exited", "exit_code": code}
            client = FreellmapiClient(
                base_url=f"http://127.0.0.1:{self._port}", api_key=""
            )
            health = client.health_check()
            return {
                "state": "running" if health.get("status") == "healthy" else "starting",
                "port": self._port,
                "pid": self.process.pid,
                "health": health,
            }

    def get_logs(self, lines: int = 50) -> str:
        """Get server logs (not implemented - server logs to stdout/stderr)."""
        return "Server logs to stdout/stderr. Check console output."