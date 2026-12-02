"""Step 4y: point at a line of the case brief, see its records in the case drawing.

The page's rule (web/src/claimPoint.ts litFor), mirrored here: a line lights every drawn line whose records include
one it cites (and both ends), every dot that is a cited record, and for a cited record not drawn as a line, the
parties its card names. Tested on the offline brief of every flagged firm against that firm's drawing, as the static
site and server.py serve them: every line lights something, and every bank payment or register row it cites is a
lit line."""

import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import server  # noqa: E402
from agent import brief as A  # noqa: E402


def lit_for(d, refs, records):
    want = set(refs)
    nodes, edges, drawn = set(), set(), set()

    def dot(i):
        return next((n for n in d["nodes"] if n.get("ref") == i or n["key"] in (f"firm:{i}", f"thing:{i}")), None)

    for e in d["edges"]:
        hit = [r for r in e["records"] if r in want]
        if hit:
            edges.add(e["key"]); nodes.update((e["from"], e["to"])); drawn.update(hit)
    for r in refs:
        n = dot(r)
        if n:
            nodes.add(n["key"]); drawn.add(r); continue
        if r in drawn:
            continue
        link = (records.get(r) or {}).get("link")
        for end in (link["from"], link["to"]) if link else ():
            m = dot(end)
            if m:
                nodes.add(m["key"])
    return nodes, edges, [r for r in refs if r in drawn], [r for r in refs if r not in drawn]


@pytest.fixture(scope="module")
def world():
    return server.World(ROOT / "data" / "demo.rl")


def lines(b):
    for part in ("findings", "may_say", "ask"):
        for i, f in enumerate(b.get(part) or []):
            yield f"{part}:{i}", f.get("text") or f.get("question"), f["refs"]


def test_every_brief_line_lights_its_records_in_the_drawing(world):
    flagged = 0
    for ref in sorted(world.cases.taxpayers):
        b = world.agent_pool.submit(A.offline, world.agent_graph, ref).result()
        if not b.get("findings"):
            continue
        flagged += 1
        refs = [r for _, _, rs in lines(b) for r in rs]
        records = world.agent_pool.submit(world.agent_graph.cards, refs).result()
        code, d = world.drawing(ref)
        assert code == 200, ref
        drawn_edges = {r for e in d["edges"] for r in e["records"]}
        for key, text, rs in lines(b):
            nodes, edges, drawn, missing = lit_for(d, rs, records)
            assert nodes, f"{ref} {key} lights nothing: {text}"
            for r in rs:
                kind = (records.get(r) or {}).get("kind")
                if kind in ("Payment", "Register row") and r in drawn_edges:
                    assert r in drawn, f"{ref} {key}: {r} is a line in the drawing but is not lit"
            # Every lit line really carries a cited record, and nothing else is lit.
            for e in d["edges"]:
                assert (e["key"] in edges) == bool(set(e["records"]) & set(rs))
    assert flagged >= 9


def test_a_line_citing_nothing_drawn_lights_nothing():
    d = {"nodes": [{"key": "firm:NV-T-001", "ref": "NV-T-001"}], "edges": []}
    assert lit_for(d, ["PAY-99999"], {}) == (set(), set(), [], ["PAY-99999"])
