"""The no-install site (step 4m): Relate in the browser must give the same answers as Relate in Python.

web/src/relate/explorer.ts is a port of tracelink/graphapi.py. Here it runs under Node on Relate's WebAssembly build
(the same engine the page loads), on the dump tracelink/dump.py writes, and every answer is compared with the Python
Explorer and Cypher box on data/demo.rl: the nine checks' hits, the legend, search, node, expand, every Cypher
starter and practice answer, and the refusals. Then the site builder's files are checked.
"""

import json
import pathlib
import shutil
import subprocess
import sys

import pytest
import relate

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from checks import run as checks  # noqa: E402
from tracelink import dump as D  # noqa: E402
from tracelink import graphapi as G  # noqa: E402
from tracelink import casecopy as CC  # noqa: E402
from tracelink.site import guess_conf  # noqa: E402
from tracelink.site import copy_queries  # noqa: E402
from tracelink.site import explain_conf  # noqa: E402
from tracelink.site import route_conf  # noqa: E402
from tracelink import routes as RT  # noqa: E402
from agent import style as S  # noqa: E402

WEB = ROOT / "web"
NODE = shutil.which("node")
WASM = WEB / "node_modules" / "@relate" / "relate-wasm" / "relate_bg.wasm"
pytestmark = pytest.mark.skipif(not NODE or not WASM.exists(), reason="needs node and web/node_modules (npm ci)")


@pytest.fixture(scope="module")
def db():
    c = relate.connect(str(ROOT / "data" / "demo.rl"), read_only=True)
    yield c
    c.close()


@pytest.fixture(scope="module")
def files(db, tmp_path_factory):
    d = tmp_path_factory.mktemp("wasm")
    (d / "graph.json").write_text(json.dumps(D.dump(db)))
    full = checks.run(db)
    hits = [{"check": h["check"], "members": h["members"], "value": h["value"]} for h in full]
    (d / "checks.json").write_text(json.dumps({
        "dataAsAt": None, "hits": hits,
        "files": [{"id": i, "title": checks.load(i)[0], "cypher": checks.load(i)[2]} for i in checks.IDS],
        "copy": copy_queries(), "guess": guess_conf(), "explain": explain_conf(), "writing": S.conf(),
        "routes": route_conf(full)}))
    return d


def browser(files, reqs):
    (files / "req.json").write_text(json.dumps(reqs))
    out = subprocess.run([NODE, "--experimental-strip-types", "--no-warnings", str(WEB / "scripts" / "relate-parity.mjs"),
                          str(files / "graph.json"), str(files / "checks.json"), str(files / "req.json")],
                         capture_output=True, text=True, timeout=120, check=True)
    return json.loads(out.stdout)


def py(db, op, args):
    ex, box = G.Explorer(db), G.CypherBox(db)
    try:
        if op == "cypher":
            code, body = box.answer(args[0])
            body.pop("ms", None)
            return {"status": code, "body": json.loads(json.dumps(body, default=str))}
        body = ex.schema() if op == "schema" else getattr(ex, op)(*args)
    except G.BadRequest as e:
        return {"status": 400, "body": {"error": str(e)}}
    if body is None:
        return {"status": 404, "body": {"error": "no such node"}}
    return {"status": 200, "body": json.loads(json.dumps(body, default=str))}


def norm(a):
    """Rows the engine returns in its own order (ties in a sort) compare as sets: sort lists of nodes and lines by id."""
    b = json.loads(json.dumps(a))
    body = b["body"]
    for k in ("nodes", "relationships", "results"):
        if isinstance(body.get(k), list):
            body[k] = sorted(body[k], key=lambda x: x["id"])
    if isinstance(body.get("rows"), list):
        body["rows"] = sorted(body["rows"], key=json.dumps)
    return b


def test_dump_loads_into_relate_in_the_browser_and_the_nine_checks_agree(files):
    got = browser(files, [{"op": "checks", "args": []}])[0]["body"]
    want = json.loads((files / "checks.json").read_text())["hits"]
    assert got["same"] is True
    assert len(got["hits"]) == len(want) == 9


def test_explorer_answers_match_python(db, files):
    ids = ["NV-T-047", "NV-T-048", "NV-P-047", "NV-T-001", "PAY-00077", "NOPE-1", "bad id!", "NV-T-016", "NV-T-067"]
    agent = list(db.execute("MATCH (a:ClearingAgent) RETURN a.id AS id LIMIT 1"))[0]["id"]
    acct = list(db.execute("MATCH (b:BankAccount) RETURN b.id AS id LIMIT 1"))[0]["id"]
    ids += [agent, acct]
    reqs = [{"op": "schema", "args": []}]
    reqs += [{"op": "search", "args": [q, None]} for q in ("elm", "NV-T-04", "rosa", "pay-0007", "x", "zzzz",
                                                                   "Pie Trading", "AHRBOR PACKAGING", "Elm Minrals",
                                                                   "sable foods (pty)", "Rosa Lima", "pty ltd")]
    reqs += [{"op": "search", "args": ["nv", "3"]}, {"op": "search", "args": ["nv", "99"]}]
    reqs += [{"op": "node", "args": [i]} for i in ids]
    reqs += [{"op": "expand", "args": [i, None, None, "both", None]} for i in ids]
    reqs += [{"op": "expand", "args": ["NV-T-047", t, f, d, lim]} for t, f, d, lim in (
        ("PAID_FROM,HOLDS", None, "both", None), (None, "bank", "in", None), (None, "register", "out", "100"),
        (None, None, "both", "100"), (None, "nope", "both", None), (None, None, "sideways", None))]
    got, want = browser(files, reqs), [py(db, r["op"], r["args"]) for r in reqs]
    for r, g, w in zip(reqs, got, want):
        assert norm(g) == norm(w), r


def test_expand_order_matches_python_where_dates_differ(db, files):
    """Lines come latest first: the shown 25 of a big firm are the same 25, whatever order the engine read them in."""
    big = list(db.execute("MATCH (t:Taxpayer)-[r]-() RETURN t.id AS id, count(r) AS n ORDER BY n DESC LIMIT 1"))[0]["id"]
    g = browser(files, [{"op": "expand", "args": [big, None, None, "both", "10"]}])[0]["body"]
    w = py(db, "expand", [big, None, None, "both", "10"])["body"]
    key = lambda x: (x["status"], x["type"], x["date"] or (x["dates"] or {}).get("last") or x["validFrom"] or "")
    assert [key(x) for x in g["relationships"]] == [key(x) for x in w["relationships"]]
    assert (g["total"], g["more"]) == (w["total"], w["more"])


def test_cypher_box_matches_python(db, files):
    teach = json.loads((WEB / "src" / "cypherTeach.json").read_text())
    qs = [s["query"] for s in teach["starters"]] + [p["answer"] for p in teach["practice"]]
    qs += [
        "MATCH (t:Taxpayer {id: 'NV-T-047'})-[r]-(m) RETURN r",                    # lines alone: ends read after
        "MATCH p = (t:Taxpayer {id: 'NV-T-047'})-[:DIRECTS]-() RETURN p",           # a path
        "MATCH (t:Taxpayer) RETURN t.id, t.label ORDER BY t.id LIMIT 3",           # a table
        "MATCH (t:Taxpayer {id: 'NV-T-047'}) RETURN t, t.label",                  # mixed: table with captions
        "MATCH (a)-[r:SHARES_AGENT]->(b) RETURN a, r, b ORDER BY a.id, b.id LIMIT 3",                  # hidden lines dropped
        "MATCH (n) RETURN n ORDER BY n.id",                                                  # over 500 rows
        "MATCH (t:Taxpayer) CREATE (x:Taxpayer {id: 'X'}) RETURN x",               # refused by the filter
        "MATCH (t:Taxpayer) RETURN t; MATCH (n) RETURN n", "MATCH (t:Taxpayer)", "CALL dbms.components()",
        "CALL db.labels()", "MATCH (t:Taxpayer RETURN t", "MATCH (t:Taxpayer) RETURN t.`label` // SET x",
        "RETURN 'a;b' AS s;",
    ]
    reqs = [{"op": "cypher", "args": [q]} for q in qs]
    got, want = browser(files, reqs), [py(db, "cypher", r["args"]) for r in reqs]
    for q, g, w in zip(qs, got, want):
        g, w = norm(g), norm(w)
        if w["status"] != 200 and w["body"].get("refused") == "syntax" and "detail" in w["body"]:
            g["body"].pop("detail", None), w["body"].pop("detail", None)   # the engine's own words are not compared
        assert g == w, q


def test_a_write_past_the_filter_is_put_back(files):
    """Guard 2 in the browser: the page's Relate is writable, so a query that changed it is refused and the graph is
    loaded again as it was."""
    a = browser(files, [{"op": "run", "args": ["CREATE (x:Taxpayer {id: 'X'}) RETURN x"]}])[0]
    assert a["status"] == 400 and a["body"]["refused"] == "database"
    assert a["body"]["nodesAfter"] == json.loads((files / "graph.json").read_text())["nodes"]


def test_site_builder_writes_everything_the_page_reads(tmp_path):
    from tracelink import site as S
    if not (WEB / "dist" / "index.html").exists():
        pytest.skip("web/dist not built")
    out = S.build(tmp_path / "site", log=lambda *_: None)
    data = out / "data"
    assert 'name="tracelink-site"' in (out / "index.html").read_text()
    meta = json.loads((data / "meta.json").read_text())
    rows = json.loads((data / "worklist.json").read_text())
    for r in rows:
        assert (data / "cases" / f"{S.fname(r['ref'])}.json").exists()
    groups = json.loads((data / "api" / "groups.json").read_text())["groups"]
    assert groups and all((data / "api" / "group" / f"{S.fname(g['key'])}.json").exists() for g in groups)
    multi = [g for g in groups if g["nMembers"] > 1]      # 4zk: a group case's one drawing, as the page asks for it
    assert multi and all((data / "api" / "case" / S.fname(g["key"]) / "drawing.json").exists() for g in multi)
    brief = json.loads((data / "api" / "brief" / "NV-T-047.json").read_text())
    assert brief["mode"] == "offline" and brief["findings"] and brief["records"] and not brief.get("note")
    assert all(r in brief["records"] for f in brief["findings"] for r in f["refs"])
    for p in ("case/NV-T-047.json", "case/NV-T-047/relationships.json", "case/NV-T-047/drawing.json"):
        assert (data / "api" / p).exists(), p
    ck = json.loads((data / "checks.json").read_text())
    assert [f["id"] for f in ck["files"]] == checks.IDS and len(ck["hits"]) == 9
    assert json.loads((data / "graph.json").read_text())["nodes"] > 1000
    assert meta and not list(out.rglob("planted*"))
    assert not any("LLM_API_KEY=" in p.read_text(errors="ignore") for p in data.rglob("*.json"))
    # sh1 part 9: the demo's starting state, shipped read-only (showcase-ux.md §6)
    demo = json.loads((data / "demo-state.json").read_text())
    assert demo["madeBy"] == "demo setup" and set(demo["copies"]) == {"NV-T-048", "NV-T-067"}
    assert demo["closed"]["NV-T-048"]["recheck"]["holds"] is False
    assert demo["closed"]["NV-T-067"]["recheck"]["holds"] is True
    assert "NV-T-044" not in demo["copies"]               # the open copy with a change waiting stays on the server
    assert all(c["state"] == "sealed" and c["shipped"] and c["file"] is None for c in demo["copies"].values())
    assert str(tmp_path) not in (data / "demo-state.json").read_text() and "/tmp" not in (data / "demo-state.json").read_text()
    for ref, s in demo["sealed"].items():
        export, seal = data / s["export"], json.loads((data / s["seal"]).read_text())
        assert CC.sha256(export) == s["exportSha256"] == seal["exportSha256"] and s["sameChecks"]
        mem = relate.connect(":memory:")    # what the browser does with the shipped export: same as the officer's
        try:
            CC.load(mem, json.loads(export.read_text()))
            now = CC.case_hits(checks.run(mem), ref)
        finally:
            mem.close()
        key = lambda h: (h["check"], tuple(sorted(h["members"])), round(h["value"], 2))  # noqa: E731
        assert sorted(map(key, now)) == sorted(map(key, seal["result"])) == sorted(map(key, s["found"]))
    with pytest.raises(SystemExit):        # never deletes a folder it did not make
        (tmp_path / "other").mkdir()
        S.build(tmp_path / "other", log=lambda *_: None)


def test_check_the_sources_matches_python(files):
    """"Check the brief's sources" opens the same records in the browser as agent/graph.py does on the server."""
    from agent.graph import Graph
    g = Graph(ROOT / "data" / "demo.rl")
    ids = ["PAY-00077", "company-register:NV-T-047:NV-P-047", "taxpayer-register:NV-T-051", "CUS-00041",
           "FP-junoadvisory", "NV-A-002", "LED-00063", "INV-00003", "NV-T-047", "PAY-99999", "PAY-00077"]
    want = g.sources(ids)
    got = browser(files, [{"op": "sources", "args": [ids]}, {"op": "sources", "args": [[]]}])
    assert got[0]["status"] == 200 and got[0]["body"]["records"] == want
    assert [r["found"] for r in want] == [True] * 9 + [False]
    assert got[1]["status"] == 400


def test_dealings_match_python(db, files):
    """Who else a party deals with (4u): the same firms, ways, records and amounts in the browser as in Python."""
    ids = ["NV-P-047", "NV-T-047", "NOPE-1", "bad id!", "PAY-00077"]
    for cy in ("MATCH (a:ClearingAgent) RETURN a.id AS id", "MATCH (f:ForeignParty) RETURN f.id AS id",
               "MATCH (a:Address)<-[:LOCATED_AT]-(t) WITH a, count(t) AS c WHERE c > 1 RETURN a.id AS id",
               "MATCH (b:BankAccount)<-[:HOLDS]-(:ForeignParty) RETURN b.id AS id LIMIT 3",
               "MATCH (b:BankAccount)<-[:HOLDS]-(:Taxpayer) RETURN b.id AS id LIMIT 3"):
        ids += [r["id"] for r in db.execute(cy)]
    reqs = [{"op": "dealings", "args": [i]} for i in ids]
    got, want = browser(files, reqs), [py(db, r["op"], r["args"]) for r in reqs]
    for r, g, w in zip(reqs, got, want):
        assert g == w, r


def test_case_copy_in_the_browser_matches_python(db, files, tmp_path):
    """The browser picks the same records for a case copy as tracelink/casecopy.py, its copy holds the same graph, and
    the nine checks give the case the same findings on it."""
    hits = checks.run(db)
    refs = sorted({m for h in hits for m in h["members"]})[:6] + ["NV-T-063", "NV-T-072"]
    got = browser(files, [{"op": "casecopy", "args": [r]} for r in refs])
    for ref, g in zip(refs, got):
        assert g["status"] == 200, g
        ids, firms, why, far = CC.select(db, ref, hits, far=True)
        assert g["body"]["ids"] == ids and g["body"]["firms"] == firms and g["body"]["why"] == why
        assert g["body"]["matchedIn"] == far and g["body"]["pulled"] == far      # 4zu: marked as pulled there too
        if ref == "NV-T-072":
            assert {"NV-P-068", "NV-T-073"} <= set(far)
        cc = CC.CaseCopy(ref, tmp_path)
        cc.make(db, "demo file", hits)
        assert cc.counts() == {"nodes": g["body"]["nodes"], "relationships": g["body"]["relationships"]}
        mine = sorted((h["check"], tuple(h["members"]), h["value"]) for h in g["body"]["hits"])
        theirs = sorted((h["check"], tuple(h["members"]), h["value"]) for h in CC.case_hits(hits, ref))
        assert mine == theirs
        cc.close()


def test_routes_in_the_browser_match_python(db, files, tmp_path):
    """Routes (4zy): the browser folds Relate's chains on its case copy into the same routes, steps, words, hubs and
    closing blocks as tracelink/routes.py on the server's case copy."""
    hits = checks.run(db)
    names = {i: checks.load(i)[0] for i in checks.IDS}
    pairs = [("NV-T-047", "NV-T-048", None), ("NV-T-047", "NV-P-047", None), ("NV-T-043", "NV-T-044", None),
             ("NV-T-051", "NV-T-052", None), ("NV-T-041", "FP-atlasholdingsltd", None), ("NV-T-067", "NV-T-067", None),
             ("NV-T-037", "NV-T-038", None), ("NV-T-047", "PAY-00077", "NV-T-048"), ("NV-T-055", "NV-T-057", None),
             ("NV-T-043", "NV-A-002", None), ("NV-T-072", "NV-T-073", None), ("NV-T-047", "NOPE-1", None)]
    got = browser(files, [{"op": "routes", "args": [ref, a, b]} for ref, a, b in pairs])
    copies = {}
    try:
        for (ref, a, b), g in zip(pairs, got):
            if ref not in copies:
                copies[ref] = CC.CaseCopy(ref, tmp_path)
                copies[ref].make(db, "demo file", hits)
            want = RT.routes(copies[ref].open(), a, b or ref, ref, [h for h in hits if ref in h["members"]], names)
            assert g["status"] == 200
            assert g["body"] == json.loads(json.dumps(want)), (ref, a, b)
    finally:
        for c in copies.values():
            c.close()


def test_guesses_in_the_browser_match_python(db, files, tmp_path):
    """The scripted guesses for the demo cases, stored and tested in the browser, say the same as the server's, are
    refused for the same reasons, and leave the copy's own findings as they were."""
    from agent import propose as P
    from tracelink import guesses as GS
    from tracelink import review as RV
    hits = checks.run(db)
    bad = [{"tool": "propose_link", "args": {"a": "NV-T-043", "b": "NV-T-044", "type": "DIRECTS", "refs": ["CUS-00031"],
                                             "reason": "x"}},
           {"tool": "propose_link", "args": {"a": "FP-bluewatersupplyco", "b": "NV-T-043", "type": "OWNS",
                                             "refs": ["NOPE-9"], "reason": "x"}}]
    refs = sorted(json.loads(P.SCRIPT.read_text())["cases"])
    got = browser(files, [{"op": "guesses", "args": [r, bad if r == "NV-T-043" else []]} for r in refs])
    for ref, g in zip(refs, got):
        assert g["status"] == 200, g
        cc = CC.CaseCopy(ref, tmp_path)
        cc.make(db, "demo file", hits)
        res = P.investigate(lambda fn: fn(cc.open()), ref, cfg=False)
        for st in (bad if ref == "NV-T-043" else []):
            res["refused"].append({"error": P.Desk(lambda fn: fn(cc.open()), ref, "t").propose(
                "link", st["args"]["a"], st["args"]["b"], st["args"]["type"], st["args"]["refs"], "x")["error"]})
        py_gs = GS.listing(cc.open())
        assert [x["says"] for x in g["body"]["made"]] == [x["says"] for x in py_gs], ref
        for b, p in zip(g["body"]["made"], py_gs):
            for k in ("guessId", "kind", "a", "b", "refs", "reason", "by"):
                assert b[k] == p[k], (ref, k)
            assert b["whatIf"]["caseFirm"] == p["whatIf"]["caseFirm"]
            assert b["whyNot"] == RV.why_not(cc.open(), p), ref            # 4ze: same "why not" words
            assert sorted(b["records"]) == sorted(RV.cards(cc.open(), p["refs"])), ref
        assert g["body"]["refused"] == [r["error"] for r in res["refused"]]
        mine = sorted((h["check"], tuple(h["members"])) for h in g["body"]["hitsAfter"])
        assert mine == sorted((h["check"], tuple(h["members"])) for h in CC.case_hits(hits, ref))
        cc.close()


def test_an_officer_rejection_is_refused_the_same_way_in_the_browser(db, files, tmp_path):
    """4ze: a guess an officer rejected (here NV-P-050 directing NV-T-051, ruled on NV-T-051) is refused on NV-T-052,
    whose scripted guess it is, in the browser with the same words."""
    from agent import propose as P
    from tracelink import review as RV
    e = {"at": "2026-12-02T10:00:00Z", "officer": "o", "case": "NV-T-051", "guessId": "G-NV-T-051-9", "kind": "link",
         "type": "DIRECTS", "a": "NV-P-050", "b": "NV-T-051", "decision": "reject", "reason": "no such director"}
    got = browser(files, [{"op": "guesses", "args": ["NV-T-052", [], [e]]}])[0]
    cc = CC.CaseCopy("NV-T-052", tmp_path)
    cc.make(db, "demo file", checks.run(db))
    res = P.investigate(lambda fn: fn(cc.open()), "NV-T-052", cfg=False, rejected=[e])
    assert got["body"]["made"] == [] and got["body"]["refused"] == [r["error"] for r in res["refused"]]
    assert got["body"]["refused"][0] == RV.refusal(e)
    cc.close()


def test_explanations_in_the_browser_match_python(db, files, tmp_path):
    """Step 4zi: the scripted explanations of each demo case, tested on throwaway copies in the browser, list the same
    lines, records, missing items, guesses and check changes as the server's, and every copy is freed."""
    from tracelink import dump as Dmp
    from tracelink import explain as XP
    hits = checks.run(db)
    refs = sorted({h["members"][0] for h in hits}) + ["NV-T-001", "NV-T-002", "NV-T-010"]
    got = browser(files, [{"op": "explain", "args": [r]} for r in refs])
    for ref, g in zip(refs, got):
        assert g["status"] == 200, g
        b = g["body"]
        assert b["live"] == 0, ref                                   # every throwaway copy freed
        cc = CC.CaseCopy(ref, tmp_path)
        cc.make(db, "demo file", hits)
        p = XP.explain(Dmp.dump(cc.open()), ref)
        cc.close()
        assert {k: b["subject"][k] for k in ("o", "kind", "why", "xName", "oName")} == \
            {k: p["subject"][k] for k in ("o", "kind", "why", "xName", "oName")}, ref
        assert [e["key"] for e in b["explanations"]] == [e["key"] for e in p["explanations"]], ref
        for be, pe in zip(b["explanations"], p["explanations"]):
            for part in ("supports", "contradicts"):
                assert [(ln["text"], sorted(ln["refs"])) for ln in be[part]] == \
                    [(ln["text"], sorted(ln["refs"])) for ln in pe[part]], (ref, be["key"], part)
            assert be["missing"] == pe["missing"] and be["title"] == pe["title"] and be["guess"] == pe["guess"]
            assert be["inCopy"] == pe["inCopy"], (ref, be["key"])
            for part in ("added", "gone"):
                assert sorted((h["check"], tuple(h["members"])) for h in be["checks"][part]) == \
                    sorted((h["check"], tuple(h["members"])) for h in pe["checks"][part]), (ref, be["key"], part)


def test_the_writing_check_in_the_browser_matches_python(files):
    """Step 4zs: the same rules and the same =~ query on Relate in the browser give the same hits as the server's."""
    lines = ["It appears this payment is crucial.", "Overall, the firm clearly paid substantial sums.",
             "Elm Minerals (NV-T-047) paid 120,000 XTS on 2025-06-10.", "Why was the loan not declared?\nThe contract"]
    texts = [{"section": "findings", "index": i, "body": t} for i, t in enumerate(lines)]
    got = browser(files, [{"op": "writing", "args": [texts]}, {"op": "writing", "args": [[]]}])
    assert got[0]["status"] == 200, got[0]
    _v, want = S.check_alone(texts)
    assert got[0]["body"]["hits"] == want and len(want) == 5
    assert got[0]["body"]["texts"] == 4 and got[0]["body"]["rules"] == len(S.rules()["rules"])
    assert got[1]["status"] == 200 and got[1]["body"]["hits"] == []


def test_record_linkage_suggestions_in_the_browser_match_python(db, files, tmp_path):
    """4zu part 4: the matches listed at a cutoff and a weighed match say the same in the browser as on the server."""
    from tracelink import guesses as GS
    from tracelink import review as RV
    ruled = {"at": "2026-12-04T14:05:00Z", "officer": "o", "case": "NV-T-001", "guessId": "G-NV-T-001-1", "kind": "same",
             "type": None, "a": "NV-P-031", "b": "NV-P-067", "decision": "reject", "reason": "two people", "seq": 0}
    got = browser(files, [{"op": "matches", "args": ["NV-T-003", None, [["NV-P-065", "NV-P-003"], ["NV-P-003", "NV-P-065"]]]},
                          {"op": "matches", "args": ["NV-T-003", 30, []]},
                          {"op": "matches", "args": ["NV-T-031", None, [["NV-P-031", "NV-P-067"]], [ruled]]}])
    cc = CC.CaseCopy("NV-T-003", tmp_path)
    cc.make(db, "demo file", checks.run(db))
    cx = cc.open()

    def same(m):        # the browser's what-if findings carry no `why`/`refs` and take their own time (pre-existing)
        m = json.loads(json.dumps(m))
        for r in m["rows"]:
            w = r.get("whatIf")
            if w:
                w.pop("ms", None)
                for h in w["added"] + w["gone"]:
                    h.pop("why", None), h.pop("refs", None)
        return m
    before = same(GS.matches(cx, None, "NV-T-003"))
    assert any(r.get("whatIf") and r["whatIf"]["added"] for r in before["rows"])
    made, refused = [], []
    for a, b in (("NV-P-065", "NV-P-003"), ("NV-P-003", "NV-P-065")):
        try:
            made.append(GS.add_match(cx, "NV-T-003", a, b))
        except GS.Refused as e:
            refused.append(str(e))
    body = got[0]["body"]
    assert same(body["before"]) == before
    assert same(body["after"]) == same(GS.matches(cx, None, "NV-T-003"))
    assert body["refused"] == refused
    for b, p in zip(body["made"], made):
        for k in ("guessId", "kind", "a", "b", "refs", "reason", "by", "says", "matchReasons", "matchWeight"):
            assert b[k] == p[k], k
    assert same(got[1]["body"]["before"]) == same(GS.matches(cx, 30, "NV-T-003"))
    cc.close()
    cc = CC.CaseCopy("NV-T-031", tmp_path / "r")      # a pair an officer ruled out: listed as ruled, refused alike
    cc.make(db, "demo file", checks.run(db))
    cx = cc.open()
    RV.carry(cx, [ruled])
    b = got[2]["body"]
    assert same(b["before"]) == same(GS.matches(cx, None, "NV-T-031")) and b["before"]["ruled"][0]["reason"] == "two people"
    with pytest.raises(GS.Refused) as e:
        GS.add_match(cx, "NV-T-031", "NV-P-031", "NV-P-067")
    assert b["refused"] == [str(e.value)] and "ruled this out" in b["refused"][0]
    cc.close()
