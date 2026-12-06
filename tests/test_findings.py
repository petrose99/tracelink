"""Check results as nodes (step 4zt part 2): the nine checks' hits are written into Relate as Finding nodes and
checks/worklist.cypher groups them into cases and puts the cases in queue order. The Python grouping this replaced is
kept here, frozen, only to show that Relate gives the same worklist (demo world, seed 7, and a 600-firm world)."""

import pathlib
import sys

import pytest
import relate

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from checks import findings as F  # noqa: E402
from checks import run as checks  # noqa: E402
from tracelink import records as R  # noqa: E402
from tracelink.cases import SLOTS, Cases  # noqa: E402
from world.generate import build, write  # noqa: E402

OLD_MONEY = {"Bank payment", "Customs declaration", "Taxpayer account entry"}


def old_groups(hits, rec):
    """tracelink/cases.py Cases._groups before 4zt part 2 (b19c5dd), without the reason wording."""
    sets = {}
    for h in hits:
        sets.setdefault(tuple(h["members"]), []).append(h)
    out = []
    for members, hs in sets.items():
        hs = sorted(hs, key=lambda h: (-h["value"], h["check"]))
        amount = {m: 0.0 for m in members}
        for h in hs:
            if len(members) == 1:
                each = {members[0]: h["value"]}
            else:
                each = {m: 0.0 for m in members}
                for x in h["refs"]:
                    r = rec[x]
                    if r["kind"] in OLD_MONEY and r["party"] in each and r["amount"]:
                        each[r["party"]] += float(r["amount"])
            for m in members:
                amount[m] = max(amount[m], round(each[m], 2))
        ms = sorted(members, key=lambda m: (-amount[m], m))
        out.append({"key": "+".join(members), "members": ms, "amount": amount, "addressee": ms[0], "hits": hs,
                    "lead": hs[0]["check"], "value": hs[0]["value"]})
    out.sort(key=lambda g: (-g["value"], g["key"]))
    for i, g in enumerate(out, 1):
        g["position"] = i
        g["status"] = "slot" if i <= SLOTS else "queued"
    return out


def same(old, new):
    assert [g["key"] for g in new] == [g["key"] for g in old]
    for a, b in zip(old, new):
        assert b["members"] == a["members"], a["key"]
        assert b["amount"] == pytest.approx(a["amount"], abs=0.01), a["key"]
        assert [F.fid(h) for h in b["hits"]] == [F.fid(h) for h in a["hits"]], a["key"]
        for k in ("addressee", "lead", "value", "position", "status"):
            assert b[k] == a[k], (a["key"], k)


@pytest.fixture(scope="module")
def demo():
    db = relate.connect(str(ROOT / "data" / "demo.rl"), read_only=True)
    hits = checks.run(db)
    yield db, hits, Cases(db, hits, {i: checks.load(i)[0] for i in checks.IDS})
    db.close()


def test_relate_gives_the_old_worklist_on_the_demo(demo):
    db, hits, cs = demo
    same(old_groups(hits, cs.rec), cs.groups)
    assert any(len(g["members"]) > 1 for g in cs.groups) and any(g["status"] == "queued" for g in cs.groups)


def test_relate_gives_the_old_worklist_on_a_bigger_world(tmp_path):
    out = tmp_path / "w.rl"
    write(build(23, 600), out).close()
    db = relate.connect(str(out), read_only=True)
    try:
        hits = checks.run(db)
        cs = Cases(db, hits, {i: checks.load(i)[0] for i in checks.IDS})
        same(old_groups(hits, cs.rec), cs.groups)
        assert len(cs.groups) >= 9
    finally:
        db.close()


def test_relate_gives_the_old_worklist_on_overlaps_and_ties(demo):
    """More cases than the worlds raise: each member of a group case also on a case of its own, values tied across
    cases (order then by key) and within a case (order then by check), the same records cited by several findings."""
    db, hits, cs = demo
    extra = []
    for h in hits:
        if len(h["members"]) > 1:
            for m in h["members"]:
                extra.append({**h, "check": "R6" if h["check"] != "R6" else "R7", "members": [m],
                              "value": hits[0]["value"]})
            extra.append({**h, "check": "R1" if h["check"] != "R1" else "R2", "value": h["value"]})
    mix = hits + extra
    rec = R.lookup(db, [x for h in mix for x in h["refs"]])
    new = [{"key": r["key"], "members": [m["id"] for m in r["members"]],
            "amount": {m["id"]: m["amount"] for m in r["members"]}, "addressee": r["addressee"],
            "hits": [h for f in r["findings"] for h in mix if F.fid(h) == f], "lead": r["lead"], "value": r["value"],
            "position": r["position"], "status": r["status"]} for r in F.worklist(F.graph(mix, rec), SLOTS)]
    same(old_groups(mix, rec), new)
    assert len(new) > len(cs.groups)


def test_findings_are_nodes_with_their_records(demo):
    db, hits, cs = demo
    g = cs.findings
    n = [dict(r) for r in g.execute("MATCH (f:Finding) RETURN f.id AS id, f.check AS check, f.version AS v, "
                                     "size(f.members) AS m")]
    assert len(n) == len(hits)
    assert {x["v"] for x in n if x["check"] == "R1"} == {F.version("R1")} and len(F.version("R1")) == 12
    on = list(g.execute("MATCH (:Finding)-[o:ON]->(:Taxpayer) RETURN count(o) AS c"))[0]["c"]
    assert on == sum(len(h["members"]) for h in hits)
    cites = list(g.execute("MATCH (:Finding)-[c:CITES]->(:Record) RETURN count(c) AS c"))[0]["c"]
    assert cites == sum(len(h["refs"]) for h in hits)
    # A judge's question, answered from the findings: which checks fired on a firm, and on how many records.
    t = cs.groups[0]["addressee"]
    rows = [dict(r) for r in g.execute(
        "MATCH (f:Finding)-[:ON]->(:Taxpayer {id: $t}) OPTIONAL MATCH (f)-[:CITES]->(r:Record) "
        "RETURN f.check AS check, count(r) AS records ORDER BY check", {"t": t})]
    assert [r["check"] for r in rows] == cs.fired(t)


def test_changing_a_finding_in_relate_changes_the_worklist(demo):
    db, hits, cs = demo
    g = F.graph(hits, R.lookup(db, [x for h in hits for x in h["refs"]]))
    last = cs.groups[-1]
    g.execute("MATCH (f:Finding {key: $k}) SET f.value = 1.0e12", {"k": last["key"]})
    assert F.worklist(g, SLOTS)[0]["key"] == last["key"]


def old_diff(before, after, ref):
    """tracelink/guesses.py what_if's compare before 4zt part 2 (b19c5dd)."""
    k = lambda h: (h["check"], tuple(sorted(h["members"])))  # noqa: E731
    kb, ka = {k(h): h for h in before}, {k(h): h for h in after}
    mine = (lambda hs: sum(1 for h in hs if ref in h["members"])) if ref else (lambda hs: None)
    return {"added": [ka[x] for x in ka if x not in kb], "gone": [kb[x] for x in kb if x not in ka],
            "before": mine(before), "after": mine(after)}


def test_relate_says_what_a_guess_changes_as_the_old_compare_did(tmp_path, monkeypatch):
    """Every scripted guess for the demo cases: what checks/whatif.cypher says it adds and takes away, and the case
    firm's counts, are what the old Python compare said on the same findings."""
    import json
    from agent import propose as P
    from tracelink import casecopy as CC
    seen = []
    real = F.compare

    def spy(db, before, after, ref=None):
        got = real(db, before, after, ref)
        seen.append((old_diff(before, after, ref), got))
        return got
    monkeypatch.setattr(F, "compare", spy)
    db = relate.connect(str(ROOT / "data" / "demo.rl"), read_only=True)
    try:
        hits = checks.run(db)
        for ref in sorted(json.loads(P.SCRIPT.read_text())["cases"]):
            cc = CC.CaseCopy(ref, tmp_path)
            cc.make(db, "demo file", hits)
            P.investigate(lambda fn: fn(cc.open()), ref, cfg=False)
            cc.close()
        # 4zu part 5: no scripted guess merges two firms any more; this one makes a finding go (R4 on NV-T-047+048).
        from tracelink import guesses as GS
        cc = CC.CaseCopy("NV-T-047", tmp_path)
        cc.make(db, "demo file", hits)
        GS.what_if(cc.open(), {"kind": "same", "type": None, "a": "NV-T-047", "b": "NV-T-048", "guessId": "t"}, "NV-T-047")
        cc.close()
    finally:
        db.close()
    assert len(seen) >= 5 and any(new["added"] for _, new in seen) and any(new["gone"] for _, new in seen)
    for old, new in seen:
        assert [F.fid(h) for h in new["added"]] == [F.fid(h) for h in old["added"]]
        assert [F.fid(h) for h in new["gone"]] == [F.fid(h) for h in old["gone"]]
        assert (new["before"], new["after"]) == (old["before"], old["after"])
    # Without a case firm there are no counts; with no findings at all, nothing is added or gone.
    empty = relate.connect(":memory:")
    assert real(empty, [], [], None) == {"added": [], "gone": [], "before": None, "after": None}
    empty.close()
