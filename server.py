"""Serve the Tracelink front-end on the Relate store: the page, its case export and the case API (demo mode).

    python server.py                       # http://127.0.0.1:8000, store data/demo.rl
    python server.py --port 8010 --store data/other.rl

Everything is read from Relate through a read-only connection (agent/graph.py), so nothing here can change the graph.
At startup the nine relationship checks run once and the export is built in memory:

  /data/meta.json, /data/worklist.json, /data/cases/<ref>.json    what the front-end's static export would hold

The case API answers in demo mode (one synthetic world, "norvale"):

  /api/health                     mode and the store's build stamp
  /api/case/<ref>                 one firm: records by kind, checks that fired, direct neighbours
  /api/case/<ref>/relationships   its group cases with each check's proof records, and the data-gap list
  /api/case/<ref>/drawing         the Relationships drawing: dots, lines with their records, steps of 25
  /api/case/<ref>/outcomes        always empty: this server keeps no outcomes ledger
  /api/groups                     every case in queue order, without proofs
  /api/group/<key>                one case (key = member refs joined by +) with proofs

Anything else under /api answers JSON (404, or 503 for the graph explorer and saved views, which this server does not
offer yet), and every write is refused (405). The server listens on 127.0.0.1 only and answers only requests
addressed to this machine. It never reads data/planted.json.
"""

import argparse
import json
import mimetypes
import pathlib
import re
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import unquote, urlsplit

ROOT = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from agent.graph import Graph  # noqa: E402
from checks import run as checks  # noqa: E402
from tracelink import drawing as D  # noqa: E402
from tracelink.cases import Cases  # noqa: E402

DIST = ROOT / "web" / "dist"
WORLD = "norvale"
FIRM = re.compile(r"^NV-T-\d{1,6}\Z")
CASE_REF = re.compile(r"^NV-T-\d{1,6}(\+NV-T-\d{1,6}){0,49}\Z")
LOOPBACK = ("127.0.0.1", "localhost", "[::1]")


class World:
    """Everything the server answers, computed from the store once (drawings on first ask, then kept).

    A Relate connection belongs to the thread that opened it, so one worker thread opens the store and runs every
    query; request threads hand it work and wait."""

    def __init__(self, store):
        self.pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="relate")
        self.graph = self.pool.submit(Graph, store).result()   # read_only=True: Relate refuses any write
        self.db = self.graph.db
        self.lock = threading.Lock()
        ids = {iid: checks.load(iid)[0] for iid in checks.IDS}
        self.cases = self.pool.submit(lambda: Cases(self.db, self.graph.hits(), ids)).result()
        self.loaded = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(pathlib.Path(store).stat().st_mtime))
        self.static = {"meta.json": self.cases.meta, "worklist.json": self.cases.rows}
        self.memo = {}

    def stamp(self):
        return {"mode": "demo", "world": WORLD}

    def fired_of(self, tin):
        return self.cases.fired(tin)

    def _memo(self, key, make):
        with self.lock:
            if key not in self.memo:
                self.memo[key] = self.pool.submit(make).result()
            return self.memo[key]

    # ---------- answers: (status, body) ----------
    def health(self):
        return 200, {"graph": {"loadedAt": self.loaded, "commit": None, "families": None, "engine": "Relate"}}

    def _firm(self, ref):
        if not FIRM.match(ref):
            return 400, {"error": "case references here are firms, NV-T-nnn"}
        if ref not in self.cases.taxpayers:
            return 404, {"error": "no such case"}
        return None

    def case(self, ref):
        bad = self._firm(ref)
        if bad:
            return bad
        return 200, self._memo(("case", ref), lambda: D.graph_case(self.db, ref, self.fired_of))

    def relationships(self, ref):
        return self._firm(ref) or (200, self.cases.relationships(ref))

    def drawing(self, ref):
        bad = self._firm(ref)
        if bad:
            return bad
        d = self._memo(("drawing", ref), lambda: D.drawing(self.db, ref, self.cases.relationships(ref), self.fired_of))
        return 200, {"ref": ref, **d, "dataAsAt": self.loaded, "period": None}

    def outcomes(self, ref):
        if not CASE_REF.match(ref):
            return 400, {"error": "not a case reference"}
        return 200, {"ref": ref, "ledger": False, "outcomes": []}

    def groups(self):
        return 200, {"groups": [self.cases.group_answer(g, full=False) for g in self.cases.groups]}

    def group(self, key):
        if not CASE_REF.match(key):
            return 400, {"error": "not a group key"}
        g = self.cases.by_key.get(key)
        if g is None:
            return 404, {"error": "no such group case"}
        return 200, {"group": self.cases.group_answer(g)}

    def data(self, name):
        """The static export: meta.json, worklist.json, cases/<ref>.json."""
        if name in self.static:
            return self.static[name]
        m = re.fullmatch(r"cases/([^/]+)\.json", name)
        if m and CASE_REF.match(m.group(1)):
            return self.cases.cases.get(m.group(1))
        return None


def host_ok(host, port):
    """A request must name this machine at this port: a page elsewhere re-pointing its name here is refused."""
    return (host or "").strip().lower() in {f"{n}:{port}" for n in LOOPBACK}


def handler(world):
    class Handler(BaseHTTPRequestHandler):
        server_version = "TracelinkRelate/1"
        sys_version = ""

        def parse_request(self):
            if not super().parse_request():
                return False
            if not host_ok(self.headers.get("Host"), self.server.server_address[1]):
                self.close_connection = True
                self.json(421, {"error": "this server answers requests addressed to this machine only"})
                return False
            return True

        def body(self, code, data, ctype, cache="no-store"):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Cache-Control", cache)
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(data)

        def json(self, code, obj, api=True):
            if api:
                obj = {**world.stamp(), **obj}
            self.body(code, json.dumps(obj, default=str).encode(), "application/json; charset=utf-8")

        def do_GET(self):  # noqa: N802
            path = unquote(urlsplit(self.path).path)
            try:
                if path.startswith("/api/"):
                    return self.json(*self.api(path))
                if path.startswith("/data/"):
                    obj = world.data(path[len("/data/"):])
                    if obj is None:
                        return self.json(404, {"error": "not in the export"}, api=False)
                    return self.json(200, obj, api=False)
                return self.static(path)
            except Exception as e:      # noqa: BLE001 - one bad request never takes the server down
                sys.stderr.write(f"error on {path}: {type(e).__name__}: {e}\n")
                return self.json(500, {"error": "the server could not answer"})

        do_HEAD = do_GET

        def api(self, path):
            if path == "/api/health":
                return world.health()
            if path == "/api/groups":
                return world.groups()
            if path.startswith("/api/graph/") or path == "/api/views" or path.startswith("/api/views/"):
                return 503, {"error": "not on this server yet"}
            for pat, fn in ((r"/api/case/([^/]+)/relationships", world.relationships),
                            (r"/api/case/([^/]+)/drawing", world.drawing),
                            (r"/api/case/([^/]+)/outcomes", world.outcomes),
                            (r"/api/group/([^/]+)", world.group),
                            (r"/api/case/([^/]+)", world.case)):
                m = re.fullmatch(pat, path)
                if m:
                    return fn(m.group(1))
            return 404, {"error": "no such route"}

        def static(self, path):
            rel = "index.html" if path in ("/", "") else path.lstrip("/")
            f = (DIST / rel).resolve()
            if not f.is_relative_to(DIST.resolve()) or not f.is_file():
                return self.body(404, b"not found", "text/plain; charset=utf-8")
            ctype = mimetypes.guess_type(f.name)[0] or "application/octet-stream"
            if ctype.startswith("text/") or ctype in ("application/javascript", "application/json"):
                ctype += "; charset=utf-8"
            cache = "public, max-age=31536000, immutable" if rel.startswith("assets/") else "no-cache"
            return self.body(200, f.read_bytes(), ctype, cache)

        def refuse(self):
            self.json(405, {"error": "read-only: this server takes GET only"})

        do_POST = do_PUT = do_PATCH = do_DELETE = refuse

        def log_message(self, fmt, *args):  # the path only, never query strings
            sys.stderr.write("%s %s %s\n" % (self.command, urlsplit(self.path).path, args[1] if len(args) > 1 else ""))

    return Handler


def serve(store, port, quiet=False):
    world = World(store)
    srv = ThreadingHTTPServer(("127.0.0.1", port), handler(world))
    if quiet:
        srv.RequestHandlerClass.log_message = lambda *a: None
    return srv, world


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--store", default=str(ROOT / "data" / "demo.rl"))
    a = ap.parse_args(argv)
    if not (DIST / "index.html").is_file():
        sys.exit("web/dist is missing: run `npm run build` in web/ first")
    srv, world = serve(a.store, a.port)
    print(f"Tracelink on Relate: http://127.0.0.1:{a.port}/ (store {a.store}, {len(world.cases.hits)} hits, "
          f"{len(world.cases.groups)} cases)", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
