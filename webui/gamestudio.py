"""Manage the Game Studio services behind Comet's in-app Game Studio screen."""

from __future__ import annotations

import atexit
import os
import shutil
import subprocess
import threading
import urllib.error
import urllib.request
from subprocess import Popen
from typing import Any, Dict, Optional

from procutil import start_shell, stop_tree


class GameStudioService:
    def __init__(self, app_root: str, log_path: str):
        self.studio_root = os.path.join(os.path.abspath(app_root), "studio")
        self.log_path = os.path.abspath(log_path)
        self._process: Optional[Popen] = None
        self._lock = threading.RLock()
        atexit.register(self.stop)

    def _dependencies(self) -> Dict[str, Any]:
        exists = os.path.isfile(os.path.join(self.studio_root, "package.json"))
        bun = shutil.which("bun")
        installed = bool(bun and os.path.isdir(os.path.join(self.studio_root, "node_modules")))
        return {
            "available": exists,
            "bun_installed": bool(bun),
            "dependencies_installed": installed,
            "setup_required": exists and bool(bun) and not installed,
        }

    @staticmethod
    def _probe(url: str) -> bool:
        try:
            with urllib.request.urlopen(url, timeout=0.7) as response:
                return 200 <= response.status < 400
        except (OSError, urllib.error.URLError, TimeoutError):
            return False

    def status(self) -> Dict[str, Any]:
        deps = self._dependencies()
        with self._lock:
            process = self._process
            process_running = bool(process and process.poll() is None)
            renderer_ready = self._probe("http://127.0.0.1:43120/")
            daemon_ready = self._probe("http://127.0.0.1:43110/health")
            ready = renderer_ready and daemon_ready
            error = None
            if not deps["available"]:
                error = "Game Studio source was not found in the Comet project."
            elif not deps["bun_installed"]:
                error = "Install Bun to run Game Studio."
            elif process and not process_running and not ready:
                error = (
                    f"Game Studio stopped unexpectedly (exit code {process.returncode}). "
                    f"See {self.log_path} for details."
                )
            elif deps["setup_required"] and not process_running:
                error = "Game Studio will install its dependencies the first time you open it."
            return {
                **deps,
                "running": process_running or renderer_ready or daemon_ready,
                "managed": process_running,
                "setup_running": process_running and deps["setup_required"],
                "ready": ready,
                "url": "http://127.0.0.1:43120",
                "error": error,
            }

    def start(self) -> Dict[str, Any]:
        with self._lock:
            current = self.status()
            if current["ready"] or current["managed"]:
                return current
            if not current["bun_installed"]:
                raise RuntimeError(current["error"] or "Install Bun to run Game Studio.")
            try:
                command = "bun run dev"
                if current["setup_required"]:
                    command = "bun install --frozen-lockfile && " + command
                self._process = start_shell(command, cwd=self.studio_root, sandbox="off")
            except OSError as exc:
                raise RuntimeError(f"Could not start Game Studio: {exc}") from exc
            threading.Thread(
                target=self._capture_output,
                args=(self._process,),
                name="game-studio-log",
                daemon=True,
            ).start()
            return self.status()

    def _capture_output(self, process: Popen) -> None:
        if process.stdout is None:
            return
        os.makedirs(os.path.dirname(self.log_path), exist_ok=True)
        try:
            with open(self.log_path, "a", encoding="utf-8", errors="replace") as log:
                for line in process.stdout:
                    log.write(line)
                    log.flush()
        except OSError:
            pass

    def stop(self) -> None:
        with self._lock:
            process = self._process
            self._process = None
        if process is not None and process.poll() is None:
            stop_tree(process)
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                stop_tree(process)
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    pass
            except OSError:
                pass
