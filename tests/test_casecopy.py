"""The case's own working copy: copied out of the office store into a Relate file, keyed on lasting record keys,
the nine checks give the same findings for the case on the copy as on the office store, and a sealed copy carries
a fingerprint and a plain export that rebuilds the same graph."""

import hashlib
import json
import pathlib
import sys
import threading
import urllib.error
import urllib.request

import pytest
import relate

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import server  # noqa: E402
from checks import run as checks  # noqa: E402
from tracelink import casecopy as C  # noqa: E402
from tracelink import office as O  # noqa: E402
from world.generate import build, write  # noqa: E402


@pytest.fixture(scope="module", params=[7, 11])
def world(request, tmp_path_factory):
    d = tmp_path_factory.mktemp(f"cc{request.param}")
    write(build(request.param), d / "w.rl").close()
    db = relate.connect(str(d / "w.rl"), read_only=True)
    yield request.param, db, checks.run(db), d
    db.close()


def firms(db):
    return [r["id"] for r in db.execute("MATCH (t:Taxpayer) RETURN t.id AS id ORDER BY id")]


def test_every_firm_copy_gives_the_same_findings(world):
    seed, db, hits, d = world
    out = d / "copies"
    for f in firms(db):
        cc = C.CaseCopy(f, out)
        info = cc.make(db, "demo file", hits)
        r = cc.check(hits)
        cc.close()
        assert r["same"], (seed, f)
        assert r["findings"] == len(C.case_hits(hits, f))
        assert f in info["firms"] and info["records"] > 0


def test_peers_on_a_finding_come_with_their_records(world):
    _, db, hits, d = world
    h = next(h for h in hits if len(h["members"]) >= 2)
    ref = h["members"][0]
    ids, fs, why = C.select(db, ref, hits)
    assert set(h["members"]) <= set(fs)
    assert set(h["members"]) - {ref} <= set(why["peers"])
    assert set(h["refs"]) <= set(ids)          # every record the finding cites is in the copy


def test_copy_is_keyed_on_lasting_keys_and_equals_the_source(world):
    _, db, hits, d = world
    ref = sorted({m for h in hits for m in h["members"]})[0]
    cc = C.CaseCopy(ref, d / "keys")
    cc.make(db, "demo file", hits)
    copy = cc.open()
    rows = list(copy.execute("MATCH (n) WHERE n.id IS NOT NULL RETURN n.id AS id, properties(n) AS p"))
    ids = [r["id"] for r in rows]
    assert len(ids) == len(set(ids))
    src = {r["id"]: r["p"] for r in db.execute("MATCH (n) WHERE n.id IN $ids RETURN n.id AS id, properties(n) AS p",
                                               {"ids": ids})}
    assert all(src[r["id"]] == r["p"] for r in rows)
    meta = list(copy.execute("MATCH (c:CaseCopy) RETURN c.case AS case, c.source AS s, c.firms AS f"))
    assert meta == [{"case": ref, "s": "demo file", "f": C.firms_of(db, ref, hits)[0]}]
    assert list(copy.execute("MATCH (g:GraphMeta) RETURN count(g) AS n"))[0]["n"] == 1
    # each link in the copy is a link in the source between the same two records
    links = list(copy.execute("MATCH (a)-[r]->(b) RETURN a.id AS a, type(r) AS t, b.id AS b"))
    n = list(db.execute("MATCH (a)-[r]->(b) WHERE a.id IN $ids AND b.id IN $ids RETURN count(r) AS n", {"ids": ids}))
    assert len(links) == n[0]["n"]
    cc.close()


def test_seal_fingerprints_the_file_and_the_export_rebuilds_it(world, tmp_path):
    _, db, hits, d = world
    ref = sorted({m for h in hits for m in h["members"]})[-1]
    cc = C.CaseCopy(ref, tmp_path)
    cc.make(db, "demo file", hits)
    before = cc.counts()
    s = cc.seal()
    assert cc.db is None and cc.sealed
    assert s["sha256"] == hashlib.sha256((tmp_path / f"{ref}.rl").read_bytes()).hexdigest()
    text = (tmp_path / f"{ref}.json").read_text()
    assert s["exportSha256"] == hashlib.sha256(text.encode()).hexdigest()
    assert {"nodes": s["nodes"], "relationships": s["relationships"]} == before
    again = relate.connect(str(tmp_path / "again.rl"))
    C.load(again, json.loads(text))
    assert O.totals(again) == before
    assert O.same_hits(C.case_hits(checks.run(again), ref), C.case_hits(hits, ref))
    again.close()
    # sealed: opened read-only, reading leaves the bytes alone, and it is never made again
    sealed = C.CaseCopy(ref, tmp_path)
    with pytest.raises(Exception):
        sealed.open().execute("CREATE (:X {id: 'x'})")
    sealed.close()
    assert C.sha256(tmp_path / f"{ref}.rl") == s["sha256"]
    with pytest.raises(ValueError):
        sealed.make(db, "demo file", hits)
    assert sealed.seal() == s


def test_desk_gives_each_copy_its_own_thread(tmp_path):
    db = relate.connect(str(ROOT / "data" / "demo.rl"), read_only=True)
    hits = checks.run(db)
    lock = threading.Lock()

    def read(fn):
        with lock:
            return fn(db, "demo file")

    desk = C.Desk(tmp_path, read, hits)
    a = desk.open("NV-T-047")
    assert a["state"] == "open" and a["check"]["same"]
    assert desk.open("NV-T-047")["copiedAt"] == a["copiedAt"]          # kept, not copied again
    names = {desk.run(r, lambda _c: threading.current_thread().name) for r in ("NV-T-047", "NV-T-061")
             if desk.open(r)}
    assert names == {"case-NV-T-047_0", "case-NV-T-061_0"}
    assert desk.status("NV-T-003")["state"] == "none"
    assert desk.seal("NV-T-003") is None
    s = desk.seal("NV-T-047")
    assert s["state"] == "sealed" and len(s["seal"]["sha256"]) == 64
    desk.close()
    assert C.Desk(tmp_path, read, hits).status("NV-T-047")["state"] == "sealed"    # a restart keeps the seal


def test_desk_summary_counts_case_files_and_sealed(tmp_path):
    db = relate.connect(str(ROOT / "data" / "demo.rl"), read_only=True)
    hits = checks.run(db)
    lock = threading.Lock()
    desk = C.Desk(tmp_path, lambda fn: fn(db, "demo file"), hits)
    assert desk.summary() == {"total": 0, "sealed": 0}
    desk.open("NV-T-047")
    assert desk.summary() == {"total": 1, "sealed": 0}
    desk.open("NV-T-061")
    assert desk.summary() == {"total": 2, "sealed": 0}
    desk.seal("NV-T-047")
    assert desk.summary() == {"total": 2, "sealed": 1}
    desk.close()


# ---------- the server ----------

@pytest.fixture(scope="module")
def site(tmp_path_factory):
    d = tmp_path_factory.mktemp("ccsrv")
    write(build(7), d / "w.rl").close()
    srv, world = server.serve(d / "w.rl", 0, quiet=True, cases_dir=d / "cases")
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}", world, d / "cases"
    srv.shutdown()
    world.copies.close()


def call(base, path, method="GET", body=None, headers=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(base + path, data=data, method=method,
                                 headers={"Content-Type": "application/json", **(headers or {})})
    try:
        with urllib.request.urlopen(req) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def test_server_copies_checks_and_seals_a_case(site):
    base, world, folder = site
    ref = world.cases.hits[0]["members"][0]
    st, none = call(base, f"/api/case/{ref}/copy")
    assert st == 200 and none["state"] == "none" and none["file"] == str(folder.resolve() / f"{ref}.rl")
    st, a = call(base, f"/api/case/{ref}/copy", "POST", {})
    assert st == 200 and a["state"] == "open" and a["check"]["same"] is True
    assert a["source"] == world.office["engine"] and a["records"] > 0 and (folder / f"{ref}.rl").is_file()
    assert call(base, f"/api/case/{ref}/copy", "POST", {})[1]["copiedAt"] == a["copiedAt"]
    st, s = call(base, f"/api/case/{ref}/seal", "POST", {})
    assert st == 200 and s["state"] == "sealed"
    assert s["seal"]["sha256"] == C.sha256(folder / f"{ref}.rl")
    assert call(base, f"/api/case/{ref}/copy")[1]["state"] == "sealed"


def test_server_health_includes_case_files(site):
    base, _, _ = site
    st, h = call(base, "/api/health")
    assert st == 200
    cf = h["caseFiles"]
    assert cf["total"] >= 1 and cf["sealed"] >= 1


def test_server_case_copy_refusals(site):
    base, world, _ = site
    assert call(base, "/api/case/NV-X-1/copy")[0] == 400
    assert call(base, "/api/case/NV-T-99999/copy", "POST", {})[0] == 404
    other = next(t for t in sorted(world.cases.taxpayers) if world.copies.status(t)["state"] == "none")
    assert call(base, f"/api/case/{other}/seal", "POST", {})[0] == 409
    assert call(base, f"/api/case/{other}/copy", "POST", {}, {"Origin": "http://evil.example"})[0] == 403
    assert call(base, f"/api/case/{other}/copy", "DELETE")[0] == 405


def test_bolt_copy_equals_the_demo_file_copy(tmp_path):
    """Needs the office store with the demo world (docker compose up -d office && python -m tracelink.load_office)."""
    demo = relate.connect(str(ROOT / "data" / "demo.rl"), read_only=True)
    neo = O.connect()
    if neo is None or not O.has_world(neo) or O.totals(neo) != O.totals(demo):
        pytest.skip("no office store with the demo world")
    try:
        nh, dh = checks.run(neo), checks.run(demo)
        for ref in ("NV-T-047", "NV-T-021"):
            a, b = C.CaseCopy(ref, tmp_path / "neo"), C.CaseCopy(ref, tmp_path / "demo")
            a.make(neo, neo.engine, nh)
            b.make(demo, "demo file", dh)
            assert a.counts() == b.counts() and a.check(nh)["same"]
            assert O.same_hits(checks.run(a.open()), checks.run(b.open()))
            a.close()
            b.close()
    finally:
        neo.close()
