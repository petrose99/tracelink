"""sh1 part 4: an amendment in the office's later batch that supersedes a record in an open case copy counts as a change
since the copy; "Pull them in" applies it to the copy (as world/corrections.py applies it to rows), stamps it as
pulled, keeps the Amendment, and runs the nine checks on the copy before and after; a decision that cites an amended
record waits until the amendment is in. The later batch is an in-memory Relate store here."""

import json
import pathlib
import sys
import threading

import pytest
import relate

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from checks import run as checks  # noqa: E402
from tracelink import casecopy as C  # noqa: E402
from tracelink import recheck as RC  # noqa: E402
from world import corrections as K  # noqa: E402
from world.generate import build  # noqa: E402

DEMO = ROOT / "data" / "demo.rl"


@pytest.fixture(scope="module")
def stage():
    return {a["id"]: a for a in K.corrections(build(7, registers=True), 7)}


@pytest.fixture()
def desk(tmp_path):
    office = relate.connect(str(DEMO), read_only=True)
    later = relate.connect(":memory:")
    hits = checks.run(office)
    lock = threading.Lock()

    def read(fn):
        with lock:
            return fn(office, "demo file")

    def amended(keys):
        with lock:
            return RC.amendments_for(later, keys)

    def add(amds):
        with lock:
            K.write(later, amds)
            later.flush()

    d = C.Desk(tmp_path / "cases", read, hits, amended=amended)
    d.add = add
    yield d
    d.close()
    later.close()
    office.close()


def _rows(db):
    """The copy as plain rows, less the pulled stamps, the Amendment nodes and the case work, for comparing."""
    nodes, links = RC.graph_rows(db)
    drop = set(C.PULL_STAMPS)
    keep = [n for n in nodes if not set(n["labels"]) & (set(C.AGENT_LABELS) | {"Amendment"})]
    ids = {n["props"].get("id") for n in keep}
    return (sorted(json.dumps({"l": sorted(n["labels"]), "p": {k: v for k, v in n["props"].items() if k not in drop}},
                              sort_keys=True, default=str) for n in keep),
            sorted(json.dumps({**lk, "al": sorted(lk["al"]), "bl": sorted(lk["bl"])}, sort_keys=True, default=str)
                   for lk in links if lk["s"] in ids and lk["e"] in ids))


def test_a_corrected_director_is_a_change_waiting_and_is_pulled_in_with_the_same_findings(desk, stage):
    ref, amd = "NV-T-043", stage["AMD-7-010"]
    desk.open(ref)
    ch = desk.changes(ref)
    assert ch["count"] == 0 and ch["amendments"] == []
    before = desk.run(ref, _rows)
    desk.add([amd, stage["AMD-7-001"]])           # 001 supersedes a record this copy does not hold
    ch = desk.changes(ref)
    assert [a["id"] for a in ch["amendments"]] == ["AMD-7-010"] and ch["count"] == 1
    assert "Hugo Quinn became a director of Kite Motors" in ch["amendments"][0]["what"]
    assert desk.amended_refs(ref, [amd["supersedes"]])["waiting"][0]["id"] == "AMD-7-010"
    fp = desk.fingerprint(ref)
    got = desk.pull_changes(ref)
    assert got["amended"] == ["AMD-7-010"] and got["same"] is True and got["line"] == "the same findings"
    assert got["left"] == 0 and desk.changes(ref)["count"] == 0
    assert desk.fingerprint(ref) != fp
    # The copy now is what corrections.apply makes of it, row for row.
    nodes, links = [], []
    for x in before[0]:
        n = json.loads(x)
        nodes.append({"labels": n["l"], "props": n["p"]})
    for x in before[1]:
        links.append(json.loads(x))
    n2, l2, done = K.apply_all(nodes, links, [amd])
    assert done == ["AMD-7-010"]
    want = (sorted(json.dumps({"l": sorted(n["labels"]), "p": n["props"]}, sort_keys=True, default=str) for n in n2),
            sorted(json.dumps(lk, sort_keys=True, default=str) for lk in l2))
    assert desk.run(ref, _rows) == want
    r = desk.run(ref, lambda db: [dict(x) for x in db.execute(
        "MATCH (:Person)-[d:DIRECTS {sourcePk: $pk}]->(:Taxpayer {id: $ref}) RETURN d.validFrom AS v, "
        "d.supersedes AS s", {"pk": amd["replacement"], "ref": ref})])
    assert [{**x, "v": str(x["v"])} for x in r] == [{"v": amd["set"]["validFrom"], "s": amd["supersedes"]}]
    assert desk.amended_refs(ref, [amd["supersedes"]]) == {"waiting": [], "pulled": {amd["supersedes"]}}


def test_a_disclosure_changes_the_findings_and_get_changes_keeps_it(desk):
    ref = "NV-T-047"
    desk.open(ref)
    ret = desk.run(ref, lambda db: [r["id"] for r in db.execute(
        "MATCH (:Taxpayer {id: $ref})-[:FILED]->(c:CitReturn) RETURN c.id AS id ORDER BY c.period DESC LIMIT 1",
        {"ref": ref})])[0]
    amd = K.disclosure(ret, "Elm Minerals", "NV-T-048", "Zephyr Pharma", "2026-02-16", seed=7)
    desk.add([amd])
    assert [a["id"] for a in desk.changes(ref)["amendments"]] == [amd["id"]]
    got = desk.pull_changes(ref)
    assert got["amended"] == [amd["id"]] and got["same"] is False
    assert "Zephyr Pharma" in got["line"] and ("gone" in got["line"] or "changed" in got["line"])
    assert got["check"]["same"] is False       # the office store does not apply amendments; the copy now does
    stamped = desk.run(ref, lambda db: [dict(r) for r in db.execute(
        "MATCH (c:CitReturn {id: $id})-[:DISCLOSES_RELATED]->(:Taxpayer {id: 'NV-T-048'}) "
        "RETURN c.pulledFrom AS f, c.supersedes AS s, c.amended AS a", {"id": amd["replacement"]})])
    assert stamped == [{"f": "demo file", "s": ret, "a": True}]
    desk.refresh(ref)                          # "Get changes" makes the copy again: the amendment is applied again
    assert desk.changes(ref)["count"] == 0
    assert desk.run(ref, lambda db: [r["id"] for r in db.execute(
        "MATCH (c:CitReturn {id: $id}) RETURN c.id AS id", {"id": amd["replacement"]})]) == [amd["replacement"]]


def test_a_sealed_copy_shows_the_amendment_but_takes_nothing(desk, stage):
    ref = "NV-T-043"
    desk.open(ref)
    desk.seal(ref)
    desk.add([stage["AMD-7-010"]])
    ch = desk.changes(ref)
    assert ch["sealed"] and [a["id"] for a in ch["amendments"]] == ["AMD-7-010"]
    with pytest.raises(ValueError):
        desk.pull_changes(ref)


def test_an_unreadable_later_batch_is_said_not_hidden(tmp_path):
    office = relate.connect(str(DEMO), read_only=True)
    lock = threading.Lock()

    def read(fn):
        with lock:
            return fn(office, "demo file")

    def broken(keys):
        raise RuntimeError("storage locked")
    d = C.Desk(tmp_path / "cases", read, checks.run(office), amended=broken)
    try:
        d.open("NV-T-043")
        ch = d.changes("NV-T-043")
        assert ch["amendments"] == [] and "storage locked" in ch["amendmentsError"]
        with pytest.raises(RuntimeError):
            d.pull_changes("NV-T-043")
    finally:
        d.close()
        office.close()


def test_server_counts_the_later_batch_file_and_pulls_it_in(tmp_path, stage):
    import server
    from test_casecopy import call
    cases = tmp_path / "cases"
    srv, world = server.serve(DEMO, 0, quiet=True, cases_dir=cases)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    try:
        assert call(base, "/api/case/NV-T-043/copy", "POST", {})[0] == 200
        assert call(base, "/api/case/NV-T-043/since")[1]["count"] == 0
        db = RC.open_store(cases)              # the later batch, as `python -m tracelink.recheck` writes it
        try:
            RC.write(db, [stage["AMD-7-010"]])
        finally:
            db.close()
        st, s = call(base, "/api/case/NV-T-043/since")
        assert st == 200 and s["count"] == 1 and s["amendments"][0]["id"] == "AMD-7-010"
        st, p = call(base, "/api/case/NV-T-043/pull", "POST", {})
        assert st == 200 and p["amended"] == ["AMD-7-010"] and p["same"] is True and p["left"] == 0
        assert call(base, "/api/case/NV-T-043/since")[1]["count"] == 0
    finally:
        srv.shutdown()
        world.copies.close()


def test_view_from_rows_is_the_stores_own_view():
    db = relate.connect(str(DEMO), read_only=True)
    try:
        ids = C.select(db, "NV-T-043", checks.run(db))[0]
        assert C.view_rows(C.rows(db, C.Q_NODES, {"ids": ids}), C.rows(db, C.Q_LINKS, {"ids": ids}), ids) \
            == C.view(db, ids)
    finally:
        db.close()


def test_a_decision_citing_an_amended_record_waits_until_it_is_pulled_in(tmp_path, monkeypatch):
    import server
    from agent import brief as B
    from test_casecopy import call
    from world.generate import write
    monkeypatch.setattr(B, "config", lambda: None)
    write(build(7), tmp_path / "w.rl").close()
    cases = tmp_path / "cases"
    srv, world = server.serve(tmp_path / "w.rl", 0, quiet=True, office_uri="off", cases_dir=cases)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    try:
        g = call(base, "/api/case/NV-T-043/guesses", "POST", {})[1]["guesses"][0]
        rec = g["refs"][0]
        label = world.copies.run("NV-T-043", lambda db: [r["l"] for r in db.execute(
            "MATCH (n {id: $id}) RETURN labels(n)[0] AS l", {"id": rec})])[0]
        amd = {"id": "AMD-T-1", "kind": "amended-return", "record": "node", "label": label, "source": "test",
               "supersedes": rec, "replacement": rec + "-A1", "set": {"amended": True}, "on": "2026-03-01",
               "what": f"the record {rec} was amended"}
        db = RC.open_store(cases)
        try:
            RC.write(db, [amd])
        finally:
            db.close()
        body = {"guessId": g["guessId"], "decision": "accept", "reason": "same supplier, same price", "seen": g["refs"]}
        st, e = call(base, "/api/case/NV-T-043/decide", "POST", body)
        assert st == 409 and {"id": rec, "state": "amended", "what": amd["what"], "on": amd["on"]} in e["changed"]
        assert call(base, "/api/case/NV-T-043/pull", "POST", {})[1]["amended"] == ["AMD-T-1"]
        st, d = call(base, "/api/case/NV-T-043/decide", "POST", body)
        assert st == 200 and d["guesses"][0]["status"] == "accepted"
    finally:
        srv.shutdown()
        world.copies.close()
