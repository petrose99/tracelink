"""Step 4zk: a group case gets one drawing, seeded on every member firm at once.

/api/case/<group key>/drawing (key = member refs joined by +, sent as %2B) merges each member's own drawing: every
member is a seed ("This case"), the addressee is the one asked, and the dots that link two or more members (a shared
clearing agent, supplier, director, address) come in the first step with the members. The Graph page reads a "+" in
its query as a space; caseKey.ts reads it back."""

import json
import pathlib
import shutil
import subprocess
import sys
import threading
import urllib.error
import urllib.parse
import urllib.request

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import server  # noqa: E402

DRAW_NODE = {"key", "kind", "label", "ref", "seed", "family", "hub", "count", "group", "fired", "step"}
DRAW_EDGE = {"key", "from", "to", "label", "phrase", "status", "family", "n", "total", "records", "question", "step"}


@pytest.fixture(scope="module")
def site(tmp_path_factory):
    srv, world = server.serve(ROOT / "data" / "demo.rl", 0, quiet=True, cases_dir=tmp_path_factory.mktemp("cases"))
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    yield f"http://127.0.0.1:{srv.server_address[1]}", world
    srv.shutdown()


def get(base, path):
    try:
        with urllib.request.urlopen(base + path) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def groups(world):
    return [g for g in world.cases.groups if len(g["members"]) > 1]


def test_every_group_case_in_the_demo_draws(site):
    base, world = site
    gs = groups(world)
    assert len(gs) >= 5 and any(len(g["members"]) >= 3 for g in gs)
    for g in gs:
        code, d = get(base, f"/api/case/{g['key'].replace('+', '%2B')}/drawing")
        assert code == 200, (g["key"], d)
        assert d["ref"] == g["key"]
        assert all(DRAW_NODE <= set(n) for n in d["nodes"]) and all(DRAW_EDGE <= set(e) for e in d["edges"])
        keys = {n["key"] for n in d["nodes"]}
        assert all(e["from"] in keys and e["to"] in keys for e in d["edges"])
        seeds = {n["ref"] for n in d["nodes"] if n["seed"]}
        assert seeds == set(g["members"]), g["key"]
        assert [n["ref"] for n in d["nodes"] if n.get("asked")] == [g["addressee"]]
        assert d["seed"] == f"firm:{g['addressee']}" and d["members"][0] == d["seed"]
        # the members and what links them are all in the first picture, and the first picture joins every member
        first = {n["key"] for n in d["nodes"] if n["step"] == 0}
        assert set(d["members"]) | set(d["linking"]) <= first
        adj = {}
        for e in d["edges"]:
            if e["step"] == 0:
                adj.setdefault(e["from"], set()).add(e["to"])
                adj.setdefault(e["to"], set()).add(e["from"])
        seen, todo = {d["seed"]}, [d["seed"]]
        while todo:
            for k in adj.get(todo.pop(), ()):
                if k not in seen:
                    seen.add(k)
                    todo.append(k)
        assert set(d["members"]) <= seen, (g["key"], set(d["members"]) - seen)
        # a pair's own line is drawn once, never both ways
        pairs = [(frozenset((e["from"], e["to"])), e["label"]) for e in d["edges"]
                 if e["from"] in d["members"] and e["to"] in d["members"] and e["label"] not in ("Pays", "Invoices")]
        assert len(pairs) == len(set(pairs))


def test_r3_pair_draws_the_shared_agent_and_supplier_with_the_declarations(site):
    base, world = site
    code, d = get(base, "/api/case/NV-T-043%2BNV-T-044/drawing")
    assert code == 200
    assert {"thing:NV-A-002", "thing:FP-bluewatersupplyco"} <= set(d["linking"])
    for thing in ("thing:NV-A-002", "thing:FP-bluewatersupplyco"):
        lines = [e for e in d["edges"] if thing in (e["from"], e["to"])]
        ends = {e["from"] for e in lines} | {e["to"] for e in lines}
        assert {"firm:NV-T-043", "firm:NV-T-044"} <= ends
        assert all(r.startswith("CUS-") for e in lines for r in e["records"])
    proof = {x for h in world.cases.by_key["NV-T-043+NV-T-044"]["hits"] for x in h["refs"]}
    drawn = {r for e in d["edges"] for r in e["records"]} | {n["key"].split(":", 1)[1] for n in d["nodes"]}
    assert {x for x in proof if x.startswith("CUS-")} <= drawn


def test_the_one_firm_drawing_is_unchanged(site):
    base, _ = site
    code, d = get(base, "/api/case/NV-T-047/drawing")
    assert code == 200 and d["seed"] == "firm:NV-T-047"
    assert [n["ref"] for n in d["nodes"] if n["seed"]] == ["NV-T-047"] and "members" not in d


def test_group_drawing_refusals(site):
    base, _ = site
    assert get(base, "/api/case/NV-T-998%2BNV-T-999/drawing")[0] == 404
    assert get(base, "/api/case/NV-T-043%2Bx/drawing")[0] == 400


NODE = shutil.which("node")


@pytest.mark.skipif(NODE is None, reason="node not installed")
def test_graph_page_reads_a_plus_in_the_query_as_plus():
    js = """
import { caseQ, CASE_KEY, graphHref } from "%s";
const out = [];
for (const h of ["case=NV-T-043+NV-T-044&check=R3", "case=NV-T-043%%2BNV-T-044&check=R3", "case=NV-T-047", "case=NV-T-055+NV-T-056+NV-T-057"])
  out.push([caseQ(new URLSearchParams(h), "case"), CASE_KEY.test(caseQ(new URLSearchParams(h), "case"))]);
out.push([graphHref("NV-T-043+NV-T-044", "R3"), true]);
console.log(JSON.stringify(out));
""" % (ROOT / "web" / "src" / "caseKey.ts").as_uri()
    r = subprocess.run([NODE, "--experimental-strip-types", "--no-warnings", "--input-type=module", "-e", js],
                       capture_output=True, text=True, timeout=60, check=True)
    out = json.loads(r.stdout)
    assert out[:4] == [["NV-T-043+NV-T-044", True], ["NV-T-043+NV-T-044", True], ["NV-T-047", True],
                       ["NV-T-055+NV-T-056+NV-T-057", True]]
    assert out[4][0] == "#/graph?case=NV-T-043%2BNV-T-044&check=R3"
    back = urllib.parse.parse_qs(out[4][0].split("?", 1)[1])["case"][0]
    assert back == "NV-T-043+NV-T-044"
