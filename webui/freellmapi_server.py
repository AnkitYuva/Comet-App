"""freellmapi server - runs as a Node.js proxy server aggregating multiple LLM providers."""

import json
import os
import subprocess
import threading
import time
from typing import Any, Dict, List, Optional


FREELLM_API_PORT = 3001
FREELLM_API_URL = f"http://127.0.0.1:{FREELLM_API_PORT}"


class FreellmapiServer:
    """Manages the freellmapi Node.js server as a subprocess."""

    def __init__(self, app):
        self.app = app
        self.process: Optional[subprocess.Popen] = None
        self._lock = threading.Lock()
        self._port = FREELLM_API_PORT
        self._server_dir = os.path.join(getattr(app, 'workspace', '.'), "freellmapi", "server")
        self._config_path = os.path.join(self._server_dir, "config.json")

    def _get_node(self) -> str:
        """Find node executable."""
        node = subprocess.run(
            ["where", "node"], capture_output=True, text=True
        ).stdout.strip()
        if node:
            node = node.split("\r\n")[0].split("\n")[0]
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
        # Look in workspace freellmapi folder - prefer built dist version
        dist_index = os.path.join(self._server_dir, "dist", "index.js")
        if os.path.isfile(dist_index):
            return dist_index

        server_js = os.path.join(self._server_dir, "server.js")
        if os.path.isfile(server_js):
            return server_js

        # Check if freellmapi is installed globally via npm
        result = subprocess.run(
            ["where", "freellmapi"], capture_output=True, text=True
        ).stdout.strip()
        if result:
            freellmapi_cmd = result.split("\r\n")[0].split("\n")[0]
            if freellmapi_cmd:
                return freellmapi_cmd

        return None

    def ensure_installed(self) -> Dict[str, Any]:
        """Ensure freellmapi is installed (clone repo and npm install if needed)."""
        os.makedirs(self._server_dir, exist_ok=True)

        # Check if already installed
        if os.path.isfile(os.path.join(self._server_dir, "server.js")):
            # Check if node_modules exists
            if os.path.isdir(os.path.join(self._server_dir, "node_modules")):
                return {"installed": True, "path": self._server_dir}

        # Need to install
        return self.install()

    def install(self) -> Dict[str, Any]:
        """Clone freellmapi repo and run npm install."""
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
        npm = subprocess.run(
            ["where", "npm"], capture_output=True, text=True
        ).stdout.strip()
        if npm:
            npm = npm.split("\r\n")[0].split("\n")[0]
        if not npm:
            npm = subprocess.run(
                ["where", "npm.exe"], capture_output=True, text=True
            ).stdout.strip()
            if npm:
                npm = npm.split("\r\n")[0].split("\n")[0]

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

            # First check if there's already a freellmapi server running on the port
            # (could be from a previous run or manually started)
            try:
                import urllib.request
                import json as _json
                url = f"{self.base_url}/livez"
                req = urllib.request.Request(url)
                with urllib.request.urlopen(req, timeout=2) as resp:
                    if resp.status == 200:
                        health = _json.loads(resp.read().decode("utf-8"))
                        if health.get("status") == "ok":
                            # Server already running - adopt it
                            return {"state": "running", "port": self._port, "pid": "external", "adopted": True}
            except Exception:
                pass  # No server running, continue to start our own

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
                # Windows-specific flags - simplified to avoid "Access is denied"
                creationflags = 0
                if os.name == "nt":
                    # Only use CREATE_NEW_PROCESS_GROUP to allow proper signal handling
                    # DETACHED_PROCESS and CREATE_BREAKAWAY_FROM_JOB can cause "Access is denied" on some Windows configurations
                    creationflags = subprocess.CREATE_NEW_PROCESS_GROUP

                env = os.environ.copy()
                env["NODE_ENV"] = "development"
                env["PORT"] = str(self._port)

                self.process = subprocess.Popen(
                    [node, server_path],
                    cwd=self._server_dir,
                    env=env,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    creationflags=creationflags,
                )

                # Wait for server to be ready
                for _ in range(60):
                    time.sleep(0.5)
                    # Check if process is still running
                    if self.process.poll() is not None:
                        return {"state": "error", "error": "Server process exited early"}

                    # Check health using /livez (returns JSON, not HTML dashboard)
                    try:
                        import urllib.request
                        import json as _json
                        url = f"{self.base_url}/livez"
                        req = urllib.request.Request(url)
                        with urllib.request.urlopen(req, timeout=2) as resp:
                            if resp.status == 200:
                                health = _json.loads(resp.read().decode("utf-8"))
                                if health.get("status") == "ok":
                                    return {"state": "running", "port": self._port, "pid": self.process.pid}
                    except Exception:
                        pass

                return {"state": "starting", "port": self._port, "pid": self.process.pid}

            except Exception as e:
                return {"state": "error", "error": str(e)}

    def stop(self) -> Dict[str, Any]:
        """Stop freellmapi server."""
        with self._lock:
            if self.process and self.process.poll() is None:
                # Try graceful stop first
                self.process.terminate()
                try:
                    self.process.wait(timeout=5)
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
            # Check if there's a managed process
            managed_process = self.process
            if managed_process is not None:
                code = managed_process.poll()
                if code is None:
                    # Process is still running - check health
                    try:
                        import urllib.request
                        import json as _json
                        url = f"{self.base_url}/livez"
                        req = urllib.request.Request(url)
                        with urllib.request.urlopen(req, timeout=2) as resp:
                            health = _json.loads(resp.read().decode("utf-8"))
                            return {
                                "state": "running" if health.get("status") == "ok" else "starting",
                                "port": self._port,
                                "pid": managed_process.pid,
                                "health": health,
                            }
                    except Exception:
                        return {
                            "state": "starting",
                            "port": self._port,
                            "pid": managed_process.pid,
                            "health": {"status": "unhealthy", "providers": [], "models": []},
                        }
                # Managed process has exited - clear it and fall through to check external
                self.process = None

            # No managed process running - check if there's an external server on the port
            try:
                import urllib.request
                import json as _json
                url = f"{self.base_url}/livez"
                req = urllib.request.Request(url)
                with urllib.request.urlopen(req, timeout=2) as resp:
                    health = _json.loads(resp.read().decode("utf-8"))
                    if health.get("status") == "ok":
                        return {"state": "running", "port": self._port, "pid": "external", "health": health, "adopted": True}
            except Exception:
                pass

            return {"state": "stopped"}

    @property
    def base_url(self) -> str:
        """Get the base URL for the freellmapi server."""
        return f"http://127.0.0.1:{self._port}"

    def get_logs(self, lines: int = 50) -> str:
        """Get server logs."""
        return "Server logs to stdout/stderr. Check console output."