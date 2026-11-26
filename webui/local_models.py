"""Local model runner management: detection, startup, health, catalog merging.

Provides a LocalModelManager class that wraps the existing runners (Ollama, LM Studio,
llama-server), integrates with Comet's hardware()/fit() for fit analysis, extends
autostart.py to auto-start configured runners on launch, and merges local models
with Comet's CATALOG (tagged as local).
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import time
import threading
from typing import Any, Dict, List, Optional

from .models import CATALOG, LocalRunners, find_files, located, fit, hardware as comet_hardware
from .machine import gpu, memory, snapshot
from .autostart import Autostart


PORT = 8090
OLLAMA_PORT = 11434
LMSTUDIO_PORT = 1234


def _runner_path(runner_type: str) -> str:
    """Return the expected binary path for a given runner type on this platform."""
    home = os.path.expanduser("~")
    if runner_type == "ollama":
        # Check common Windows locations
        paths = [
            shutil.which("ollama") or "",
            shutil.which("ollama.exe") or "",
            os.path.join(home, "Programs", "Ollama", "ollama.exe"),
            os.path.join(os.environ.get("PROGRAMFILES", ""), "Ollama", "ollama.exe"),
            os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "Ollama", "ollama.exe"),
        ]
        return next((p for p in paths if p and os.path.isfile(p)), "")
    elif runner_type == "lmstudio":
        paths = [
            shutil.which("lmstudio") or "",
            shutil.which("lmstudio.exe") or "",
            os.path.join(home, ".lmstudio", "lmstudio.exe"),
        ]
        return next((p for p in paths if p and os.path.isfile(p)), "")
    elif runner_type == "llama-server":
        paths = [
            shutil.which("llama-server") or "",
            shutil.which("llama-server.exe") or "",
            os.path.join(home, "llama.cpp", "llama-server.exe"),
            os.path.join(os.environ.get("PROGRAMFILES", ""), "llama.cpp", "llama-server.exe"),
        ]
        return next((p for p in paths if p and os.path.isfile(p)), "")
    return ""


class LocalModelManager:
    """Manages local model runners (Ollama, LM Studio, llama-server) and integrates
    with Comet's catalog and hardware model.

    Methods mirror the requested API:
      - detect_installed()    -> {ollama: path, lmstudio: path, llama_server: path}
      - start_runner(type, config)  -> process handle / status dict
      - stop_runner(type)       -> cleanup
      - health_check(type)      -> {healthy, models, version}
      - list_models(type)       -> [{id, name, size, capabilities}]
      - pull_model(type, model_id) -> progress stream dict
      - get_hardware_requirements(model_id) -> {vram_min, vram_recommended, ram_min}
    """

    def __init__(self, app=None):
        self.app = app
        self._runners: Optional[LocalRunners] = None
        self._lock = threading.Lock()
        self._autostart: Optional[Autostart] = None

    # ------------------------------------------------------------------ detect_installed

    def detect_installed(self) -> Dict[str, str]:
        """Detect which local model runners are installed and return their binary paths.

        Returns a dict mapping runner type to its binary path (empty string if not found):
          {ollama: path, lmstudio: path, llama_server: path}
        """
        with self._lock:
            return {
                "ollama": _runner_path("ollama"),
                "lmstudio": _runner_path("lmstudio"),
                "llama_server": _runner_path("llama-server"),
            }

    # ------------------------------------------------------------------ start_runner

    def start_runner(self, runner_type: str, config: Dict[str, Any] = None) -> Dict[str, Any]:
        """Start the specified local model runner.

        Args:
            runner_type: One of "ollama", "lmstudio", "llama-server".
            config: Optional runner-specific configuration.

        Returns a dict with status info including a process handle indicator.
        """
        with self._lock:
            if self._runners is None:
                from . import app as app_mod
                self._runners = LocalRunners(app_mod)

            if runner_type == "ollama":
                return self._runners.ollama.start()
            elif runner_type == "lmstudio":
                return self._runners.lmstudio.start()
            elif runner_type == "llama-server":
                return self._runners.llama_server.start()
            return {"state": "error", "error": f"Unknown runner type: {runner_type}"}

    # ------------------------------------------------------------------ stop_runner

    def stop_runner(self, runner_type: str) -> Dict[str, Any]:
        """Stop the specified local model runner.

        Args:
            runner_type: One of "ollama", "lmstudio", "llama-server".

        Returns a dict with cleanup status.
        """
        with self._lock:
            if runner_type == "ollama":
                return self._runners.ollama.stop() if self._runners else {"state": "stopped"}
            elif runner_type == "lmstudio":
                return self._runners.lmstudio.stop() if self._runners else {"state": "stopped"}
            elif runner_type == "llama-server":
                return self._runners.llama_server.stop() if self._runners else {"state": "stopped"}
            return {"state": "error", "error": f"Unknown runner type: {runner_type}"}

    # ------------------------------------------------------------------ health_check

    def health_check(self, runner_type: str) -> Dict[str, Any]:
        """Check the health of the specified runner.

        Returns {healthy, models, version} where:
          - healthy: bool indicating if the server responds
          - models: list of model summaries available from the runner
          - version: reported version string if available
        """
        with self._lock:
            if runner_type == "ollama":
                if self._runners is None:
                    from . import app as app_mod
                    self._runners = LocalRunners(app_mod)
                result = self._runners.ollama.health_check()
                models = self._runners.ollama.get_models()
                version = None
                # Extract version from the first model's details if available
                if models and models[0].get("details"):
                    version = models[0]["details"].get("family", "") or models[0]["details"].get("model_id", "")
                return {
                    "healthy": result.get("healthy", False),
                    "models": models,
                    "version": version,
                }
            elif runner_type == "lmstudio":
                if self._runners is None:
                    from . import app as app_mod
                    self._runners = LocalRunners(app_mod)
                result = self._runners.lmstudio.health_check()
                models = self._runners.lmstudio.get_models()
                return {
                    "healthy": result.get("healthy", False),
                    "models": models,
                    "version": None,  # LM Studio version not easily accessible via API
                }
            elif runner_type == "llama-server":
                if self._runners is None:
                    from . import app as app_mod
                    self._runners = LocalRunners(app_mod)
                result = self._runners.llama_server.health_check()
                models = self._runners.llama_server.get_models()
                # Extract version from the first model if available
                version = None
                if models and models[0]:
                    version = models[0].get("name", "")
                return {
                    "healthy": result.get("healthy", False),
                    "models": models,
                    "version": version,
                }
            return {"healthy": False, "models": [], "version": None, "error": f"Unknown runner type: {runner_type}"}

    # ------------------------------------------------------------------ list_models

    def list_models(self, runner_type: str) -> List[Dict[str, Any]]:
        """List models available from the specified runner.

        Returns a list of dicts with keys: id, name, size, capabilities.
        """
        with self._lock:
            if runner_type == "ollama":
                if self._runners is None:
                    from . import app as app_mod
                    self._runners = LocalRunners(app_mod)
                return self._runners.ollama.get_models()
            elif runner_type == "lmstudio":
                if self._runners is None:
                    from . import app as app_mod
                    self._runners = LocalRunners(app_mod)
                return self._runners.lmstudio.get_models()
            elif runner_type == "llama-server":
                if self._runners is None:
                    from . import app as app_mod
                    self._runners = LocalRunners(app_mod)
                return self._runners.llama_server.get_models()
            return []

    # ------------------------------------------------------------------ pull_model

    def pull_model(self, runner_type: str, model_id: str) -> Dict[str, Any]:
        """Pull/download a model from the specified runner.

        Args:
            runner_type: One of "ollama", "lmstudio", "llama-server".
            model_id: The model identifier to pull.

        Returns a dict with pull status and progress info.
        """
        with self._lock:
            if runner_type == "ollama":
                if self._runners is None:
                    from . import app as app_mod
                    self._runners = LocalRunners(app_mod)
                return self._runners.ollama.pull_model(model_id)
            elif runner_type == "llama-server":
                if self._runners is None:
                    from . import app as app_mod
                    self._runners = LocalRunners(app_mod)
                return self._runners.llama_server.pull_model(model_id)
            return {"status": "error", "error": f"Pull not supported for {runner_type}"}

    # ------------------------------------------------------------------ get_hardware_requirements

    def get_hardware_requirements(self, model_id: str) -> Dict[str, float]:
        """Get minimum and recommended hardware requirements for a model.

        Looks up the model in Comet's CATALOG and uses the fit() function's
        reasoning to infer VRAM and RAM minimums.

        Returns {vram_min, vram_recommended, ram_min} in GB.
        """
        # Find the model in the catalog
        model_entry = None
        for m in CATALOG:
            if m.get("id") == model_id or m.get("name") == model_id:
                model_entry = m
                break

        if model_entry is None:
            return {"vram_min": 0, "vram_recommended": 0, "ram_min": 0}

        # Use fit() to determine requirements based on typical hardware
        # We'll compute estimates from the model's size and kind
        size_gb = float(model_entry.get("size_gb", 0))
        kind = model_entry.get("kind", "dense")

        # Get a snapshot of current machine to base recommendations on
        try:
            hw_snapshot = comet_hardware(self.app.workspace if self.app else "")
        except Exception:
            hw_snapshot = {"vram_gb": 0, "ram_gb": 0}

        vram_gb = float(hw_snapshot.get("vram_gb") or 0)
        ram_gb = float(hw_snapshot.get("ram_gb") or 0)

        # Estimate minimum VRAM based on model size and kind
        if kind == "moe":
            # MOE models: shared layers on card, experts in memory
            # Minimum VRAM needed for shared layers (~10% of model)
            vram_min = max(4.0, size_gb * 0.1)
            # Recommended: enough for shared + some experts
            vram_recommended = max(vram_min, size_gb * 0.25)
        else:
            # Dense model: needs all layers on card or paged in memory
            vram_min = size_gb  # At minimum, the whole model needs to fit in VRAM or be paged
            vram_recommended = size_gb * 1.5  # Recommend some buffer

        # Minimum RAM: model size + overhead
        ram_min = max(4.0, size_gb + 2.0)

        # Cap recommendations at what the machine can provide
        if vram_gb > 0:
            vram_min = min(vram_min, vram_gb)
            vram_recommended = min(vram_recommended, vram_gb * 1.2)
        if ram_gb > 0:
            ram_min = min(ram_min, ram_gb)

        return {
            "vram_min": round(vram_min, 1),
            "vram_recommended": round(vram_recommended, 1),
            "ram_min": round(ram_min, 1),
        }

    # ------------------------------------------------------------------ integrate with autostart

    def extend_autostart(self, autostart: Autostart) -> None:
        """Extend the given Autostart instance to also auto-start local model runners.

        After Comet opens, any configured local runner that is not yet answering will be
        started in the background, following the same pattern as freellmapi integration.
        """
        self._autostart = autostart

        # Wanted runners based on Comet's config or default to checking installed runners
        wanted_runners = []

        # Check if the app config has provider start commands for local runners
        if self.app and hasattr(self.app, "config") and self.app.config.providers:
            for name, entry in self.app.config.providers.items():
                if isinstance(entry, dict) and str(entry.get("start_command") or "").strip():
                    # This is a provider with a start command - start it
                    wanted_runners.append(name)

        # Also check installed runners and add them if configured
        installed = self.detect_installed()
        for runner_type, path in installed.items():
            if not path:
                continue
            # Auto-start ollama and llama-server if installed
            if runner_type in ("ollama", "llama-server"):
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
                result = self.start_runner(runner_type)
                # Wait briefly for it to become available
                time.sleep(2)
                # Check if it's running and emit models event
                if runner_type == "ollama":
                    try:
                        from .app import _listening
                        if _listening(f"http://127.0.0.1:{OLLAMA_PORT}"):
                            # Emit models event so the model menu updates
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

    # ------------------------------------------------------------------ merge with catalog

    def merge_with_catalog(self, local_models: List[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
        """Merge local model runners' models with Comet's CATALOG, tagging local models.

        Returns a unified catalog where local models from runners are merged with
        Comet's internal CATALOG, marked with source="local" and appropriate fit info.

        Args:
            local_models: Optional list of model dicts from local runners. If None,
                         models will be fetched from all runners.

        Returns:
            A list of unified model entries with fit analysis and source info.
        """
        from .models import unify_catalog

        # If no local models provided, fetch from all runners
        if local_models is None:
            if self._runners is None:
                from . import app as app_mod
                self._runners = LocalRunners(app_mod)
            local_models = self._runners.get_all_models()

        # Get hardware info for fit analysis
        hw = {}
        try:
            if self.app:
                hw = comet_hardware(self.app.workspace)
            else:
                hw = comet_hardware(os.getcwd())
        except Exception:
            hw = {"vram_gb": 0, "ram_gb": 0, "disk_free_gb": None}

        # Build a mapping of local model IDs to entries
        local_by_id: Dict[str, Dict[str, Any]] = {}
        for runner_type, models in local_models.items():
            for m in models:
                mid = m.get("id", "") or m.get("name", "")
                if mid:
                    local_by_id[mid] = {
                        **m,
                        "source": "local",
                        "runner": runner_type,
                    }

        # Merge with Comet catalog using existing unify_catalog
        # We need to enrich the CATALOG entries with local model info
        unified = unify_catalog(hw)

        # Add/override with local models, marking them as local
        for mid, local_entry in local_by_id.items():
            # Find and update the matching catalog entry, or add as new local entry
            found = False
            for entry in unified:
                if entry.get("id") == mid or entry.get("name") == mid:
                    # Update existing entry to mark as local
                    entry["source"] = "local"
                    entry["runner"] = local_entry.get("runner", "unknown")
                    entry["path"] = local_entry.get("path", "")
                    entry["installed"] = True
                    found = True
                    break
            if not found:
                # Add as a new local entry
                local_entry["verdict"] = "unknown"
                local_entry["how"] = "Locally installed but not in Comet catalog"
                local_entry["installed"] = True
                local_entry["source"] = "local"
                unified.append(local_entry)

        return unified


# Provide a module-level instance for convenience
_local_model_manager: Optional[LocalModelManager] = None


def get_local_model_manager(app=None) -> LocalModelManager:
    """Get or create the singleton LocalModelManager instance."""
    global _local_model_manager
    if _local_model_manager is None:
        _local_model_manager = LocalModelManager(app)
    return _local_model_manager