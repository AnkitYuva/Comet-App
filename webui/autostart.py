"""Model servers that start with Comet.

A model server added in Settings > Models can carry a start command (its `start_command`, kept with
it in providers.json on this computer). When Comet opens, each one that is not answering yet is
started with that command, in the background. Comet does not wait for it: the model menu lists
the server's models once it answers. It is started on its own, outside Comet's group of
processes, so closing Comet leaves the model server running (it is often slow to load again).
What the command prints goes to <workspace>/webui/autostart-<name>.log.

Local model runner integration: LocalModelManager can auto-start configured Ollama, LM Studio,
or llama-server runners on Comet launch, following the same pattern as freellmapi integration.

freellmapi integration: When freellmapi is configured in config.yaml with enabled=true,
it can be auto-started as a Node.js proxy server that aggregates multiple LLM providers.
"""

from __future__ import annotations

import os
import subprocess
import sys
import threading
import time
from typing import Any, Dict, List


def _start(command: str, log_path: str, cwd: str) -> subprocess.Popen:
    log = open(log_path, "a", encoding="utf-8")   # handed to the child; the child keeps it open
    log.write(f"\n--- {time.strftime('%Y-%m-%d %H:%M:%S')}: {command}\n")
    log.flush()
    if sys.platform == "win32":
        flags = (subprocess.CREATE_NEW_PROCESS_GROUP | getattr(subprocess, "DETACHED_PROCESS", 0x8)
                 | getattr(subprocess, "CREATE_BREAKAWAY_FROM_JOB", 0x01000000))
        try:
            return subprocess.Popen(command, shell=True, cwd=cwd, stdin=subprocess.DEVNULL, stdout=log,
                                    stderr=subprocess.STDOUT, creationflags=flags)
        except OSError:   # a job that does not allow breaking away: start it without that
            flags &= ~getattr(subprocess, "CREATE_BREAKAWAY_FROM_JOB", 0x01000000)
            return subprocess.Popen(command, shell=True, cwd=cwd, stdin=subprocess.DEVNULL, stdout=log,
                                    stderr=subprocess.STDOUT, creationflags=flags)
    return subprocess.Popen(command, shell=True, cwd=cwd, stdin=subprocess.DEVNULL, stdout=log,
                            stderr=subprocess.STDOUT, start_new_session=True)


class Autostart:
    """One per app: which servers were started, and how each start went."""

    def __init__(self, app: Any) -> None:
        self.app = app
        self.state: Dict[str, Dict[str, Any]] = {}   # name -> {"state": starting|running|already|failed, ...}
        self._lock = threading.Lock()

    def wanted(self) -> List[str]:
        return [name for name, entry in (self.app.config.providers or {}).items()
                if isinstance(entry, dict) and str(entry.get("start_command") or "").strip()
                or entry.get("provider_type") == "freellmapi"]

    def start_all(self) -> None:
        """Start, in the background, every server with a start command that is not answering yet."""
        from .app import _listening

        for name in self.wanted():
            entry = self.app.config.providers[name]
            # Handle freellmapi specially - it uses a Node.js server
            if entry.get("provider_type") == "freellmapi":
                self._start_freellmapi_auto(name, entry)
                continue
            if _listening(entry.get("base_url") or ""):
                self._set(name, "already")
                continue
            path = os.path.join(self.app.webui_dir, f"autostart-{name}.log")
            try:
                proc = _start(entry["start_command"], path, os.path.expanduser("~"))
            except OSError as exc:
                self._set(name, "failed", error=str(exc))
                continue
            self._set(name, "starting", pid=proc.pid, log=path)
            threading.Thread(target=self._watch, args=(name, proc), daemon=True, name=f"autostart-{name}").start()

        # Start local model runners automatically after all other servers
        from .local_models import get_local_model_manager
        lmm = get_local_model_manager(self.app)
        lmm.extend_autostart(self)

    def _start_freellmapi_auto(self, name: str, entry: Dict[str, Any]) -> None:
        """Start freellmapi server automatically."""
        import subprocess
        import time as _time

        port = entry.get("port", 3001)
        base_url = f"http://127.0.0.1:{port}"
        api_key = entry.get("api_key_env", "")

        # Check if already listening
        from .app import _listening
        if _listening(base_url):
            self._set(name, "already")
            return

        # Start the freellmapi server using the FreellmapiServer class
        from .freellmapi_server import FreellmapiServer
        server = FreellmapiServer(self.app)

        # Generate config if needed
        config = {
            "port": port,
        }
        result = server.start(config)
        if result.get("state") == "running":
            self._set(name, "running", port=port, pid=result.get("pid"))
        else:
            # Wait a bit for it to start
            _time.sleep(5)
            if _listening(base_url):
                self._set(name, "running", port=port, pid=result.get("pid"))
            else:
                self._set(name, "failed", error=result.get("error", "Server did not start"))

    def _start_local_runners_auto(self, manager: Any) -> None:
        """Start local model runners (Ollama, LM Studio, llama-server) automatically.

        After Comet opens, any configured local runner that is not yet answering will be
        started in the background, following the same pattern as freellmapi integration.
        """
        from .local_models import get_local_model_manager, LocalModelManager

        lmm = get_local_model_manager(self.app)

        # Determine which runners to auto-start
        # Check configured providers for local runner start commands
        wanted_runners = []

        if self.app and hasattr(self.app, "config") and self.app.config.providers:
            for name, entry in self.app.config.providers.items():
                if isinstance(entry, dict) and str(entry.get("start_command") or "").strip():
                    # This is a provider with a start command
                    wanted_runners.append(name)

        # Also add default runners if installed
        installed = lmm.detect_installed()
        for runner_type, path in installed.items():
            if not path:
                continue
            # Auto-start ollama and llama-server by default if installed
            if runner_type in ("ollama", "llama-server") and runner_type not in wanted_runners:
                wanted_runners.append(runner_type)
            # Add lmstudio if explicitly configured
            if runner_type == "lmstudio" and str(entry.get("start_command") or "").strip():
                wanted_runners.append(runner_type)

        # Start each wanted runner that isn't already running
        for runner_type in wanted_runners:
            # Check if already listening/running
            if runner_type == "ollama":
                try:
                    from .app import _listening
                    if _listening(f"http://127.0.0.1:{OLLAMA_PORT}"):
                        continue
                except Exception:
                    pass
            elif runner_type == "llama-server":
                try:
                    from .app import _listening
                    if _listening(f"http://127.0.0.1:{PORT}"):
                        continue
                except Exception:
                    pass
            elif runner_type == "lmstudio":
                try:
                    from .app import _listening
                    if _listening(f"http://127.0.0.1:{LMSTUDIO_PORT}"):
                        continue
                except Exception:
                    pass

            # Start the runner
            try:
                result = lmm.start_runner(runner_type)
                # Wait briefly for it to become available
                time.sleep(2)
                # Check if it's running and emit models event
                if runner_type == "ollama":
                    try:
                        from .app import _listening
                        if _listening(f"http://127.0.0.1:{OLLAMA_PORT}"):
                            if self.app and hasattr(self.app, "bus"):
                                self.app.bus.emit("models", {}, transient=True)
                    except Exception:
                        pass
                elif runner_type == "llama-server":
                    try:
                        from .app import _listening
                        if _listening(f"http://127.0.0.1:{PORT}"):
                            if self.app and hasattr(self.app, "bus"):
                                self.app.bus.emit("models", {}, transient=True)
                    except Exception:
                        pass
                elif runner_type == "lmstudio":
                    try:
                        from .app import _listening
                        if _listening(f"http://127.0.0.1:{LMSTUDIO_PORT}"):
                            if self.app and hasattr(self.app, "bus"):
                                self.app.bus.emit("models", {}, transient=True)
                    except Exception:
                        pass
            except Exception as e:
                # Log but don't fail autostart
                import sys
                print(f"Auto-start failed for {runner_type}: {e}", file=sys.stderr)

    def _watch(self, name: str, proc: subprocess.Popen, limit: float = 1800.0) -> None:
        """Until the server answers (a big model can take minutes to load), or its start command fails."""
        from .app import _listening

        url = self.app.config.providers.get(name, {}).get("base_url") or ""
        deadline = time.monotonic() + limit
        while time.monotonic() < deadline:
            if _listening(url) and self._answers(url):
                self._set(name, "running")
                self.app._available = None   # the model menu asks again
                self.app.bus.emit("settings", {})
                return
            code = proc.poll()
            if code not in (None, 0):
                self._set(name, "failed", error=f"its start command ended with code {code}")
                return
            time.sleep(3)
        self._set(name, "failed", error="it did not answer within 30 minutes")

    @staticmethod
    def _answers(base_url: str) -> bool:
        import urllib.request

        try:
            with urllib.request.urlopen(base_url.rstrip("/") + "/models", timeout=5) as resp:
                return resp.status == 200
        except Exception:  # noqa: BLE001 - not up yet
            return False

    def _set(self, name: str, state: str, **extra: Any) -> None:
        with self._lock:
            before = self.state.get(name) or {}
            kept = {k: before[k] for k in ("pid", "log") if k in before and state != "already"}
            self.state[name] = dict(kept, **extra, state=state, at=time.strftime("%H:%M:%S"))

    def status(self) -> Dict[str, Dict[str, Any]]:
        with self._lock:
            return {k: dict(v) for k, v in self.state.items()}
