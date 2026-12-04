"""Step 4zr: Brief me reads the office store through the office reader, refuses ids its reads never returned, and
pulls every cited record missing from the case copy into it (pulledFrom, pulledAt, pulledSha256) before the facts
check, so the check, the sealed case file and a reviewer see the same records. Model mocked."""

import json
import pathlib
import sys
import threading
import urllib.request

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import server  # noqa: E402
from agent import brief as B  # noqa: E402
from agent import graph as AG  # noqa: E402
from agent.graph import Graph  # noqa: E402
from tracelink import pull as P  # noqa: E402
from world.generate import build, write  # noqa: E402

TIN = "NV-T-047"


@pytest.fixture(autouse=True)
def no_key(monkeypatch):
    monkeypatch.setattr(B, "load_env", lambda *a, **k: None)
    for k in ("LLM_API_KEY", "LLM_BASE_URL", "LLM_MODEL", "LLM_FALLBACK_MODELS"):
        monkeypatch.delenv(k, raising=False)


def model(monkeypatch, *answers):
    calls = []
    monkeypatch.setattr(B, "config", lambda: {"key": "k", "base": "b", "model": "m", "queue": [], "tried": []})
    it = iter(answers)

    def chat(messages, cfg, tools=None):
        calls.append(messages)
        return {"role": "assistant", "content": next(it)}
    monkeypatch.setattr(B, "chat", chat)
    return calls


@pytest.fixture(scope="module")
def site(tmp_path_factory):
    d = tmp_path_factory.mktemp("office")
    write(build(7), d / "w.rl").close()
    srv, world = server.serve(d / "w.rl", 0, quiet=True, office_uri="off", cases_dir=d / "cases")
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}", world, d
    srv.shutdown()


def post(base, path, body=None):
    req = urllib.request.Request(base + path, data=json.dumps(body or {}).encode(), method="POST",
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req) as r:
        return json.loads(r.read())


def office_payment(world):
    """A payment of the case firm, as the office store holds it."""
    return world.pool.submit(lambda: list(world.db.execute(
        "MATCH (:Taxpayer {id: $t})-[:HOLDS]->(:BankAccount)<-[:PAID_FROM|PAID_TO]-(p:Payment) "
        "RETURN p.id AS id ORDER BY id LIMIT 1", {"t": TIN}))[0]["id"]).result()


def fresh(world):
    """Start each test from a fresh copy and no kept brief."""
    world.forget_briefs()
    world.copies.open(TIN)
    world.copies.refresh(TIN)


def drop_from_copy(world, rid):
    def go(db):
        db.execute("MATCH (n {id: $i}) DETACH DELETE n", {"i": rid})
        db.flush()
    world.copies.run(TIN, go)


def in_copy(world, rid):
    return world.copies.run(TIN, lambda db: [dict(r) for r in db.execute(
        "MATCH (n {id: $i}) RETURN n.pulledFrom AS src, n.pulledAt AS at, n.pulledSha256 AS sha, properties(n) AS p",
        {"i": rid})])


def test_brief_reads_the_office_store_not_the_agents_own_file(site, monkeypatch):
    base, world, _ = site
    fresh(world)
    keep, world.agent_graph = world.agent_graph, None      # Brief me must not need the --store connection
    try:
        b = post(base, f"/api/case/{TIN}/brief")
    finally:
        world.agent_graph = keep
    assert b["run"]["office"]["engine"] == world.office["engine"] == "demo file"
    assert "from the office store (demo file)" in b["run"]["steps"][0]["summary"]
    assert world.copies.run(TIN, lambda db: list(db.execute("MATCH (r:AgentRun) RETURN r.office AS o"))[-1]["o"]) \
        == "demo file"


def test_an_office_read_outside_the_copy_appears_in_the_trace(site, monkeypatch):
    base, world, _ = site
    fresh(world)
    pid = office_payment(world)
    drop_from_copy(world, pid)
    b = post(base, f"/api/case/{TIN}/brief")
    gather = b["run"]["steps"][0]
    assert pid in gather["read"] and gather["office"] == [pid] and "1 of them not in this case's copy" in gather["summary"]
    kept = world.copies.run(TIN, lambda db: [dict(r) for r in db.execute(
        "MATCH (x:StepRun {step: 'gather'}) RETURN x.readOffice AS o ORDER BY x.id DESC LIMIT 1")])
    assert kept[0]["o"] == [pid]


def test_an_id_the_run_never_read_is_refused_not_pulled(site, monkeypatch):
    base, world, _ = site
    world.forget_briefs()
    if world.copies.status(TIN)["state"] == "sealed":
        pytest.skip("copy sealed by the test before")
    # a real payment of a firm with no tie to the case: in the office store, never read by this run
    other = world.pool.submit(lambda: list(world.db.execute(
        "MATCH (p:Payment) WHERE NOT EXISTS { MATCH (p)-[:PAID_FROM|PAID_TO]->(:BankAccount)<-[:HOLDS]-(:Taxpayer {id: $t}) } "
        "RETURN p.id AS id ORDER BY id LIMIT 1", {"t": TIN}))[0]["id"]).result()
    pid = office_payment(world)
    model(monkeypatch, json.dumps({"summary": "s", "raises_question": True,
                                   "findings": [{"text": "A payment.", "refs": [pid]},
                                                {"text": "Another firm's payment.", "refs": [other]}],
                                   "may_say": [], "ask": []}),
          json.dumps({"lines": []}))
    present_before = in_copy(world, other)
    b = post(base, f"/api/case/{TIN}/brief")
    refused = [x for x in b["dropped"] if x.get("refused")]
    assert [x["refs"] for x in refused] == [[other]] and "not read in this run" in refused[0]["reason"]
    assert in_copy(world, other) == present_before            # nothing pulled for it
    assert other not in b["run"]["office"]["pulled"]


def test_a_cited_record_not_in_the_copy_is_pulled_in_and_sealed(site, monkeypatch):
    base, world, d = site
    fresh(world)
    pid = office_payment(world)
    drop_from_copy(world, pid)
    assert in_copy(world, pid) == []
    model(monkeypatch, json.dumps({"summary": "s", "raises_question": True,
                                   "findings": [{"text": "The firm's bank shows this payment.", "refs": [pid]}],
                                   "may_say": [], "ask": []}))
    b = post(base, f"/api/case/{TIN}/brief")
    assert b["mode"] == "agent" and [f["refs"] for f in b["findings"]] == [[pid]]
    guard = next(s for s in b["run"]["steps"] if s["step"] == "guard")
    assert guard["pulled"] == [pid] and "1 cited record pulled into this case's copy" in guard["summary"]
    assert b["run"]["office"]["pulled"] == [pid]
    got = in_copy(world, pid)
    assert len(got) == 1 and got[0]["src"] == "demo file" and got[0]["at"]
    office = world.pool.submit(lambda: dict(list(world.db.execute(
        "MATCH (n {id: $i}) RETURN properties(n) AS p", {"i": pid}))[0])["p"]).result()
    assert got[0]["sha"] == P.fingerprint(office)
    # who paid whom came too: the payment's card in the copy names both holders, so the facts check can use it
    card = world.copies.run(TIN, lambda db: Graph.on(db).cards([pid]))[pid]
    assert card["link"]["from"] and card["link"]["to"]
    links = world.copies.run(TIN, lambda db: [dict(r) for r in db.execute(
        "MATCH (x:StepRun {run: $run})-[r:READ]->(n {id: $i}) RETURN x.step AS s, r.from AS f",
        {"i": pid, "run": b["run"]["id"]})])
    by = {x["s"]: x["f"] for x in links}
    assert by["gather"] == by["guard"] == "office" and by["deliver"] == "copy"   # after the pull it is in the copy
    # the office store itself is never written
    assert world.pool.submit(lambda: list(world.db.execute(
        "MATCH (n) WHERE n.pulledFrom IS NOT NULL RETURN count(n) AS n"))[0]["n"]).result() == 0
    # "Get changes" makes the copy again, and a record pulled in that the copy does not hold is pulled in again
    far = world.pool.submit(lambda: list(world.db.execute(
        "MATCH (p:Payment) WHERE NOT EXISTS { MATCH (p)-[:PAID_FROM|PAID_TO]->(:BankAccount)<-[:HOLDS]-(:Taxpayer {id: $t}) } "
        "RETURN p.id AS id ORDER BY id DESC LIMIT 1", {"t": TIN}))[0]["id"]).result()
    assert not in_copy(world, far)
    assert world.copies.pull(TIN, [far])["pulled"] == [far]
    world.copies.refresh(TIN)
    assert in_copy(world, far)[0]["src"] == "demo file"
    world.copies.refresh(TIN)
    assert in_copy(world, pid)                                     # the copy holds it again (made from the office)
    # sealed: the case file's export carries the pulled record with its marks
    post(base, f"/api/case/{TIN}/seal")
    text = (d / "cases" / f"{TIN}.json").read_text()
    assert pid in text and "pulledSha256" in text


def test_bolt_nodes_read_like_relate_nodes():
    """The office reader may hand the agent's tools a Neo4j connection: its nodes become the same small dicts."""
    class Node:
        labels = frozenset({"Payment"})

        def __init__(self, **kw):
            self.kw = kw

        def items(self):
            return self.kw.items()

    class Rel(Node):
        type = "PAID_TO"
        start_node = None
        labels = None

    assert AG.plain(Node(id="PAY-1", amount=5)) == {"labels": ["Payment"], "id": "PAY-1", "amount": 5}
    assert AG.plain(Rel(sourcePk="x")) == {"type": "PAID_TO", "sourcePk": "x"}


def test_local_reads_change_nothing_for_the_command_line(monkeypatch):
    """Without a server (CLI, static site, tests): one store, no copy, nothing pulled."""
    g = Graph(ROOT / "data" / "demo.rl")
    b = B.brief(g, TIN)
    assert b["mode"] == "offline" and b["run"]["office"] == {"engine": "Relate file", "outside": [], "pulled": [],
                                                              "notFound": []}
    assert "from the office store" not in b["run"]["steps"][0]["summary"]
