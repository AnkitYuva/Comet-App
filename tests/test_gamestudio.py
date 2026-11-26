import json
import os
import threading
import urllib.request
from http.server import ThreadingHTTPServer

from webui.app import WebApp
from webui.gamestudio import GameStudioService
from webui.server import WebHandler


class _FakeProcess:
    stdout = None

    def __init__(self):
        self.returncode = None

    def poll(self):
        return self.returncode

    def wait(self, timeout):
        self.returncode = 0
        return self.returncode


def _service(tmp_path, monkeypatch):
    studio = tmp_path / "studio"
    studio.mkdir()
    (studio / "package.json").write_text("{}", encoding="utf-8")
    (studio / "node_modules").mkdir()
    monkeypatch.setattr("webui.gamestudio.shutil.which", lambda _: "bun")
    return GameStudioService(str(tmp_path), str(tmp_path / "game-studio.log"))


def test_status_reports_embedded_services_ready(tmp_path, monkeypatch):
    service = _service(tmp_path, monkeypatch)
    monkeypatch.setattr(service, "_probe", lambda _: True)

    status = service.status()

    assert status["ready"] is True
    assert status["running"] is True
    assert status["managed"] is False
    assert status["url"] == "http://127.0.0.1:43120"


def test_web_app_initializes_game_studio(tmp_path, monkeypatch):
    workspace = tmp_path / "workspace"
    config = tmp_path / "config.yaml"
    config.write_text(
        "agent_name: TestAgent\n"
        f'workspace: "{workspace}"\n'
        'provider: "fake"\n'
        "providers:\n"
        '  fake:\n'
        '    base_url: "http://127.0.0.1:9/v1"\n'
        '    api_key_env: ""\n',
        encoding="utf-8",
    )
    monkeypatch.setenv("CODEMONKEY_NO_MCP", "1")

    app = WebApp(str(config), default_project=str(tmp_path))

    assert isinstance(app.game_studio, GameStudioService)
    assert app.game_studio.studio_root == os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "studio"
    )


def test_start_launches_the_studio_services_only_once(tmp_path, monkeypatch):
    service = _service(tmp_path, monkeypatch)
    monkeypatch.setattr(service, "_probe", lambda _: False)
    process = _FakeProcess()
    starts = []
    monkeypatch.setattr("webui.gamestudio.start_shell", lambda *args, **kwargs: starts.append(args) or process)
    monkeypatch.setattr("webui.gamestudio.stop_tree", lambda _: None)

    first = service.start()
    second = service.start()

    assert first["managed"] is True
    assert second["managed"] is True
    assert len(starts) == 1
    service.stop()


def test_first_start_installs_studio_dependencies(tmp_path, monkeypatch):
    service = _service(tmp_path, monkeypatch)
    (tmp_path / "studio" / "node_modules").rmdir()
    monkeypatch.setattr(service, "_probe", lambda _: False)
    starts = []
    process = _FakeProcess()
    monkeypatch.setattr("webui.gamestudio.start_shell", lambda *args, **kwargs: starts.append(args) or process)
    monkeypatch.setattr("webui.gamestudio.stop_tree", lambda proc: setattr(proc, "returncode", 0))

    status = service.start()

    assert status["setup_running"] is True
    assert starts == [("bun install --frozen-lockfile && bun run dev",)]
    service.stop()


def test_game_studio_routes_are_served_by_comet():
    class Studio:
        def status(self):
            return {"ready": True, "url": "http://127.0.0.1:43120"}

        def start(self):
            return {"ready": True, "url": "http://127.0.0.1:43120"}

    class Handler(WebHandler):
        app = type("App", (), {"game_studio": Studio()})()

        def _addressed_here(self):
            return True

        def _ask_for_key(self, path, query):
            return False

        def _own_origin(self):
            return True

        def _has_key(self):
            return True

        def _remote(self):
            return False

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = "http://127.0.0.1:" + str(server.server_port)
    try:
        with urllib.request.urlopen(base + "/api/game-studio", timeout=5) as response:
            assert json.loads(response.read())["ready"] is True
        request = urllib.request.Request(
            base + "/api/game-studio/start",
            data=b"{}",
            method="POST",
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(request, timeout=5) as response:
            assert json.loads(response.read())["ready"] is True
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)
