"""One-click run (step 4zc): a Dockerfile and a dev container. The server stays loopback-only by default; --bind and
--allow-host widen it only as far as they name (a Codespace's forwarded name, localhost on another port)."""

import http.client
import json
import pathlib
import sys
import threading

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import server  # noqa: E402

CS = "fuzzy-train-8000.app.github.dev"


def test_host_rules():
    assert server.host_ok("127.0.0.1:8000", 8000) and server.host_ok("LOCALHOST:8000", 8000)
    assert not server.host_ok("localhost:9000", 8000)                      # loopback: this port only
    assert not server.host_ok(CS, 8000)                                     # not allowed by default
    allowed = server.allowed_hosts([CS, "localhost"], env="")
    assert server.host_ok(CS, 8000, allowed) and server.host_ok(CS + ":443", 8000, allowed)
    assert server.host_ok("localhost:9000", 8000, allowed)                  # an allowed name, any port
    assert not server.host_ok("evil.example:8000", 8000, allowed)
    assert not server.host_ok("", 8000, allowed)
    assert server.allowed_hosts([], env=" A.example , ,b ") == {"a.example", "b"}
    assert server.hostname("[::1]:8000") == "[::1]"


@pytest.fixture(scope="module")
def site(tmp_path_factory):
    srv, world = server.serve(ROOT / "data" / "demo.rl", 0, quiet=True, cases_dir=tmp_path_factory.mktemp("cases"), office_uri="off", allow_hosts={CS})
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield srv.server_address[1]
    srv.shutdown()
    world.copies.close()


def get(port, path, host, method="GET", body=None, origin=None):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=30)
    h = {"Host": host}
    if body is not None:
        h["Content-Type"] = "application/json"
    if origin:
        h["Origin"] = origin
    c.request(method, path, body=json.dumps(body) if body is not None else None, headers=h)
    r = c.getresponse()
    out = r.status, r.read()
    c.close()
    return out


def test_allowed_name_is_served_others_refused(site):
    assert get(site, "/api/health", CS)[0] == 200
    assert get(site, "/", CS)[0] == 200
    assert get(site, "/api/health", "evil.example")[0] == 421


def test_page_writes_from_the_allowed_origin_only(site):
    q = {"query": "MATCH (n) RETURN count(n) AS n"}
    assert get(site, "/api/graph/cypher", CS, "POST", q, origin="https://" + CS)[0] == 200
    assert get(site, "/api/graph/cypher", CS, "POST", q, origin="https://evil.example")[0] == 403


def test_one_click_files():
    dc = json.loads((ROOT / ".devcontainer" / "devcontainer.json").read_text())
    assert 8000 in dc["forwardPorts"] and "requirements.txt" in dc["postCreateCommand"]
    start = (ROOT / ".devcontainer" / "start.sh").read_text()
    assert "--allow-host" in start and "CODESPACE_NAME" in start and "0.0.0.0" not in start
    df = (ROOT / "Dockerfile").read_text()
    assert '"--bind", "0.0.0.0"' in df and "EXPOSE 8000" in df and "USER " in df
    ignore = (ROOT / ".dockerignore").read_text().split()
    assert ".env" in ignore and ".git" in ignore and "cases" in ignore
    assert "web/dist/" not in (ROOT / ".gitignore").read_text().split()       # the front-end ships built
    assert (ROOT / "web" / "dist" / "index.html").is_file()
