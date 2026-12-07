"""Record linkage in the case copy (step 4zu, part 3): the copy carries the entities over its register entries and
every match link on one; a match or entity that reaches outside the copy pulls the far entry and its firm in, stamped
as pulled; the sealed copy and its re-check carry the layer; and the case page can see records added or changed in
the office store since the copy, and pull them in (a sealed copy refuses)."""

import pathlib
import shutil
import sys
import threading

import pytest
import relate

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from checks import run as checks  # noqa: E402
from tracelink import casecopy as C  # noqa: E402
from tracelink import verify_case as V  # noqa: E402

DEMO = ROOT / "data" / "demo.rl"


@pytest.fixture(scope="module")
def demo():
    db = relate.connect(str(DEMO), read_only=True)
    yield db, checks.run(db)
    db.close()


def ids_of(db, q, p=None):
    return {r["id"] for r in db.execute(q, p or {})}


def test_every_entry_in_a_copy_has_its_entity_and_every_match_both_ends(demo, tmp_path):
    db, hits = demo
    for ref in ("NV-T-003", "NV-T-069", "NV-T-072", "NV-T-047"):
        cc = C.CaseCopy(ref, tmp_path)
        info = cc.make(db, "demo file", hits)
        copy = cc.open()
        entries = ids_of(copy, "MATCH (x) WHERE x:Person OR x:Taxpayer OR x:ForeignParty RETURN x.id AS id")
        resolved = ids_of(copy, "MATCH (:Entity)-[:RESOLVES]->(x) RETURN x.id AS id")
        assert entries <= resolved, ref
        # an entity in the copy has all its entries, as in the office store
        for r in copy.execute("MATCH (e:Entity) RETURN e.id AS id, e.recordIds AS rec"):
            got = ids_of(copy, "MATCH (:Entity {id: $e})-[:RESOLVES]->(x) RETURN x.id AS id", {"e": r["id"]})
            assert got == set(r["rec"]), (ref, r["id"])
        # every match link the office holds on a copied record is in the copy, with both ends
        here = ids_of(copy, "MATCH (n) WHERE n.id IS NOT NULL RETURN n.id AS id")
        want = {(r["a"], r["b"]) for r in db.execute(
            "MATCH (a)-[:MAY_BE_SAME]->(b) WHERE a.id IN $ids OR b.id IN $ids RETURN a.id AS a, b.id AS b",
            {"ids": sorted(here)})}
        got = {(r["a"], r["b"]) for r in copy.execute("MATCH (a)-[:MAY_BE_SAME]->(b) RETURN a.id AS a, b.id AS b")}
        assert want == got, ref
        assert len(list(copy.execute("MATCH (l:LinkageRun) RETURN l.cutoff AS c"))) == 1
        assert cc.check(hits)["same"], ref
        assert isinstance(info["matchedIn"], list)
        cc.close()


def test_a_match_leaving_the_slice_pulls_the_far_entry_and_its_firm(demo, tmp_path):
    """NV-T-072's director NV-P-036 is entered again as NV-P-068, who directs NV-T-073 (the re-registered firm): the
    copy of NV-T-072 holds both entries, the far firm, and marks them as pulled from the office store."""
    db, hits = demo
    cc = C.CaseCopy("NV-T-072", tmp_path)
    info = cc.make(db, "demo file", hits)
    assert {"NV-P-068", "NV-T-073"} <= set(info["matchedIn"])
    copy = cc.open()
    far = {r["id"]: r for r in copy.execute(
        "MATCH (n) WHERE n.pulledFrom IS NOT NULL RETURN n.id AS id, n.pulledFrom AS f, n.pulledSha256 AS s")}
    assert set(info["matchedIn"]) == set(far)
    assert all(r["f"] == "demo file" and len(r["s"]) == 64 for r in far.values())
    assert list(copy.execute("MATCH (:Person {id: 'NV-P-036'})-[m:MAY_BE_SAME]-(:Person {id: 'NV-P-068'}) "
                             "RETURN m.aboveCutoff AS c")) == [{"c": True}]
    assert list(copy.execute("MATCH (:Person {id: 'NV-P-068'})-[:DIRECTS]->(t:Taxpayer {id: 'NV-T-073'}) "
                             "RETURN count(*) AS n"))[0]["n"] == 1
    # the far firm came as a firm, not with its own records
    assert info["firms"] == C.firms_of(db, "NV-T-072", hits)[0] and "NV-T-073" not in info["firms"]
    cc.close()


def test_the_sealed_copy_carries_the_layer_and_its_recheck_reproduces_it(demo, tmp_path):
    db, hits = demo
    cc = C.CaseCopy("NV-T-072", tmp_path)
    cc.make(db, "demo file", hits)
    before = sorted((r["a"], r["b"], r["w"]) for r in cc.open().execute(
        "MATCH (a)-[m:MAY_BE_SAME]->(b) RETURN a.id AS a, b.id AS b, m.weight AS w"))
    cc.seal()
    r = V.verify(tmp_path / "NV-T-072.seal.json")
    assert r["ok"], r["problems"]
    again = relate.connect(str(tmp_path / "again.rl"))
    import json
    C.load(again, json.loads((tmp_path / "NV-T-072.json").read_text()))
    after = sorted((x["a"], x["b"], x["w"]) for x in again.execute(
        "MATCH (a)-[m:MAY_BE_SAME]->(b) RETURN a.id AS a, b.id AS b, m.weight AS w"))
    assert before == after and before
    assert ids_of(again, "MATCH (e:Entity) RETURN e.id AS id") >= {"ENT-NV-P-036"}
    again.close()


def test_office_changes_since_the_copy_are_seen_and_pulled_in(tmp_path):
    """A changed office store (a record changed, a record and a link added) shows as N new or changed records; "Pull
    them in" brings them in stamped as pulled and the count goes to 0; a sealed copy refuses."""
    office_path = tmp_path / "office.rl"
    shutil.copyfile(DEMO, office_path)
    office = relate.connect(str(office_path))
    hits = checks.run(office)
    lock = threading.Lock()

    def read(fn):
        with lock:
            return fn(office, "demo file")

    desk = C.Desk(tmp_path / "cases", read, hits)
    ref = "NV-T-072"
    assert desk.changes(ref) is None
    desk.open(ref)
    assert desk.changes(ref)["count"] == 0
    with lock:
        office.execute("MATCH (t:Taxpayer {id: $ref}) SET t.label = t.label + ' (renamed)'", {"ref": ref})
        # A record that fits the model: data/demo.rl carries it in Relate's db.ontology, which refuses one that doesn't.
        office.execute("MATCH (t:Taxpayer {id: $ref}) CREATE (t)-[:HOLDS {sourcePk: 'bank:new', status: 'observed'}]->"
                       "(:BankAccount {id: 'ACC-NEW-1', accountKind: 'current', bankBic: 'TESTXA00', country: 'XA'})",
                       {"ref": ref})
        office.flush()
    ch = desk.changes(ref)
    assert ch["new"] == ["ACC-NEW-1"] and ref in ch["changed"] and ch["count"] == len(ch["new"]) + len(ch["changed"])
    fp = desk.fingerprint(ref)
    got = desk.pull_changes(ref)
    assert got["left"] == 0 and "ACC-NEW-1" in got["pulled"] and ref in got["updated"]
    assert desk.changes(ref)["count"] == 0
    assert desk.fingerprint(ref) != fp          # Brief me's kept brief is not reused after a pull
    row = desk.run(ref, lambda db: [dict(r) for r in db.execute(
        "MATCH (t:Taxpayer {id: $ref}) RETURN t.label AS l, t.pulledFrom AS f", {"ref": ref})])
    assert row[0]["l"].endswith("(renamed)") and row[0]["f"] == "demo file"
    assert desk.run(ref, lambda db: list(db.execute(
        "MATCH (:Taxpayer {id: $ref})-[:HOLDS]->(a:BankAccount {id: 'ACC-NEW-1'}) RETURN a.pulledAt AS at",
        {"ref": ref})))[0]["at"]
    with lock:
        office.execute("MATCH (t:Taxpayer {id: $ref}) SET t.label = 'Renamed again'", {"ref": ref})
        office.flush()
    desk.seal(ref)
    assert desk.changes(ref)["sealed"] and desk.changes(ref)["count"] == 1
    with pytest.raises(ValueError):
        desk.pull_changes(ref)
    desk.close()
    office.close()


def test_server_says_what_changed_and_pulls_it_in(tmp_path):
    import server
    from test_casecopy import call
    srv, world = server.serve(DEMO, 0, quiet=True, cases_dir=tmp_path / "cases")
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    try:
        assert call(base, "/api/case/NV-T-072/since")[0] == 409
        assert call(base, "/api/case/NV-T-072/pull", "POST", {})[0] == 409
        st, c = call(base, "/api/case/NV-T-072/copy", "POST", {})
        assert st == 200 and {"NV-P-068", "NV-T-073"} <= set(c["matchedIn"])
        st, s = call(base, "/api/case/NV-T-072/since")
        assert st == 200 and s["count"] == 0 and s["new"] == [] and s["sealed"] is False
        st, p = call(base, "/api/case/NV-T-072/pull", "POST", {})
        assert st == 200 and p["left"] == 0 and p["copy"]["state"] == "open"
        assert call(base, "/api/case/NV-T-072/pull", "POST", {}, {"Origin": "http://evil.example"})[0] == 403
        call(base, "/api/case/NV-T-072/seal", "POST", {})
        assert call(base, "/api/case/NV-T-072/pull", "POST", {})[0] == 409
        assert call(base, "/api/case/NV-T-072/since")[1]["sealed"] is True
    finally:
        srv.shutdown()
        world.copies.close()


def test_a_pulled_far_entry_is_not_a_change_since_the_copy(demo, tmp_path):
    """4zu part 5: on NV-T-003 record matching lists NV-P-036/NV-P-068, and NV-P-068 is a far entry the copy pulled in.
    The pull stamps say where the copy got it, not what it says, so deciding the pair is not held up as 'changed'."""
    from tracelink import review as R
    db, hits = demo
    cc = C.CaseCopy("NV-T-003", tmp_path)
    cc.make(db, "demo file", hits)
    copy = cc.open()
    pulled = ids_of(copy, "MATCH (n) WHERE n.pulledFrom IS NOT NULL RETURN n.id AS id")
    assert pulled
    refs = sorted(pulled)
    assert R.versions(copy, refs) == R.versions(db, refs)
    copy.execute("MATCH (n {id: $id}) SET n.label = 'changed'", {"id": refs[0]})
    assert R.versions(copy, refs)[refs[0]] != R.versions(db, refs)[refs[0]]
    copy.close()
