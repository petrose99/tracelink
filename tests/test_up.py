"""The one-click start (tracelink/up.py): it never blocks the app, and says why when there is no office server."""

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tracelink import up  # noqa: E402


def test_turned_off_starts_nothing(monkeypatch):
    called = []
    monkeypatch.setattr(up, "compose", lambda *a: called.append(a) or (True, ""))
    assert "turned off" in up.start_office("off")
    assert called == []


def test_no_docker_says_so(monkeypatch):
    monkeypatch.setattr(up.shutil, "which", lambda _: None)
    assert up.compose("up", "-d", "office") == (False, "Docker is not installed")
    why = up.start_office(up.office.DEFAULT_URI, wait_s=0)
    assert "could not start it with docker compose (Docker is not installed)" == why


def test_other_server_is_not_started_by_compose(monkeypatch):
    called = []
    monkeypatch.setattr(up, "compose", lambda *a: called.append(a) or (True, ""))
    monkeypatch.setattr(up.office, "connect", lambda uri=None, read_only=True: None)
    said = []
    why = up.start_office("bolt://127.0.0.1:1", wait_s=0.01, say=said.append)
    assert called == [] and why.startswith("no answer from bolt://127.0.0.1:1")


def test_loads_only_when_needed(monkeypatch):
    class DB:
        def close(self):
            pass
    monkeypatch.setattr(up, "compose", lambda *a: (True, ""))
    monkeypatch.setattr(up.office, "connect", lambda uri=None, read_only=True: DB())
    runs = []
    monkeypatch.setattr(up.subprocess, "run", lambda args, cwd=None: runs.append(args) or type("P", (), {"returncode": 0}))
    monkeypatch.setattr(up.load_office, "holds_demo", lambda db: True)
    assert up.start_office(wait_s=1, say=lambda _: None) is None and runs == []
    monkeypatch.setattr(up.load_office, "holds_demo", lambda db: False)
    assert up.start_office(wait_s=1, say=lambda _: None) is None
    assert runs[0][1:4] == ["-m", "tracelink.load_office", "--uri"]


def test_compose_file_starts_office_then_app():
    c = (ROOT / "docker-compose.yml").read_text()
    app = c[c.index("\n  app:"):]
    assert "condition: service_healthy" in app and "TRACELINK_OFFICE: bolt://office:7687" in app
    assert "load_office --if-needed && exec python server.py" in app and '"127.0.0.1:${TRACELINK_PORT:-8000}:8000"' in app
    assert "healthcheck:" in c[:c.index("\n  app:")]
