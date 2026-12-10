"""Step 4zx: the case copy made by Relate's own `relate pull`. Our code chooses the records; Relate copies them out of the
office graph server. For every firm on the worklist and a firm with no finding, the pulled file holds the same records
and links (same values, same types) as the copy our Bolt code makes, and the nine checks give the same rows on it as on
that copy and on data/demo.rl. Needs Neo4j with the demo world and the relate CLI; skips with the reason otherwise.
The tests at the end run without either: the CLI's env file is private, a failed pull falls back to the Bolt copy."""

import json
import os
import pathlib
import stat
import sys

import pytest
import relate

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from checks import run as checks  # noqa: E402
from tracelink import casecopy as C  # noqa: E402
from tracelink import office as O  # noqa: E402


@pytest.fixture(scope="module")
def office():
    cli = C.relate_cli()
    if cli is None:
        pytest.skip("no relate CLI on PATH (or TRACELINK_RELATE_PULL=off)")
    demo = relate.connect(str(ROOT / "data" / "demo.rl"), read_only=True)
    neo = O.connect()
    if neo is None or not O.has_world(neo) or O.totals(neo) != O.totals(demo):
        demo.close()
        if neo is not None:
            neo.close()
        pytest.skip("no office store with the demo world (docker compose up -d office && python -m tracelink.load_office)")
    if neo.engine != "Neo4j":
        pytest.skip(f"relate pull reads Neo4j's Query API; the office store is {neo.engine}")
    yield cli, neo, checks.run(neo), demo, checks.run(demo)
    neo.close()
    demo.close()


def content(db):
    """Every node (but the CaseCopy note, whose copiedAt differs) and every link, with each value's type."""
    def typed(p):
        return {k: [type(v).__name__, str(v)] for k, v in dict(p).items() if k != "pulledAt"}
    nodes = sorted(json.dumps({"l": sorted(r["l"]), "p": typed(r["p"])}, sort_keys=True) for r in db.execute(
        "MATCH (n) WHERE NOT n:CaseCopy RETURN labels(n) AS l, properties(n) AS p"))
    links = sorted(json.dumps({"s": r["s"], "t": r["t"], "e": r["e"], "p": typed(r["p"])}, sort_keys=True)
                   for r in db.execute("MATCH (a)-[r]->(b) RETURN a.id AS s, type(r) AS t, b.id AS e, "
                                       "properties(r) AS p"))
    return nodes, links


def worklist(hits):
    return sorted({m for h in hits for m in h["members"]})


def pulled(cli, neo, hits, ref, folder):
    cc = C.CaseCopy(ref, folder)
    info = cc.write_pulled(C.plan(neo, ref, hits, neo.engine), cli)
    return cc, info


def test_pulled_copy_equals_the_bolt_copy_for_every_case(office, tmp_path):
    cli, neo, nh, demo, dh = office
    refs = worklist(nh)
    assert "NV-T-047" in refs and len(refs) >= 10
    for ref in refs + ["NV-T-003"]:
        a, info = pulled(cli, neo, nh, ref, tmp_path / "pull")
        b = C.CaseCopy(ref, tmp_path / "bolt")
        b.make(neo, neo.engine, nh)
        assert info["copiedWith"] == "relate pull" and info["records"] > 0, ref
        assert a.counts() == b.counts(), ref
        assert content(a.open()) == content(b.open()), ref
        mine = C.case_hits(checks.run(a.open()), ref)
        assert O.same_hits(mine, C.case_hits(checks.run(b.open()), ref)), ref
        assert O.same_hits(mine, C.case_hits(dh, ref)), ref          # and as data/demo.rl gives for the case
        assert a.check(nh)["same"], ref
        a.close()
        b.close()


def test_pulled_copy_has_the_names_index_and_the_note(office, tmp_path):
    cli, neo, nh, *_ = office
    cc, info = pulled(cli, neo, nh, "NV-T-047", tmp_path)
    db = cc.open()
    assert any(r["type"] == "FULLTEXT" and r["name"] == "names" for r in db.execute("SHOW INDEXES"))
    note = [dict(r) for r in db.execute("MATCH (c:CaseCopy) RETURN c.case AS case, c.source AS source")]
    assert note == [{"case": "NV-T-047", "source": "Neo4j"}]
    assert info["records"] == len(C.select(neo, "NV-T-047", nh)[0])
    cc.close()


def test_far_entries_are_stamped_as_pulled(office, tmp_path):
    cli, neo, nh, *_ = office
    ref = next((r for r in worklist(nh) if C.select(neo, r, nh, far=True)[3]), None)
    if ref is None:
        pytest.skip("no case on the worklist reaches an entry by record linkage")
    cc, info = pulled(cli, neo, nh, ref, tmp_path)
    got = {r["id"]: r for r in cc.open().execute(
        "MATCH (n) WHERE n.pulledFrom IS NOT NULL RETURN n.id AS id, n.pulledFrom AS f, n.pulledSha256 AS h")}
    assert set(got) == set(info["matchedIn"]) and all(r["f"] == "Neo4j" and len(r["h"]) == 64 for r in got.values())
    cc.close()


def test_desk_uses_the_pull_and_says_so(office, tmp_path):
    cli, neo, nh, *_ = office
    desk = C.Desk(tmp_path, lambda fn: fn(neo, neo.engine), nh, cli=lambda: cli)
    try:
        st = desk.open("NV-T-047")
        assert st["copiedWith"] == "relate pull" and st["source"] == "Neo4j" and st["check"]["same"]
        st = desk.refresh("NV-T-047")
        assert st["copiedWith"] == "relate pull" and st["check"]["same"]
    finally:
        desk.close()


# Without Neo4j or the CLI.

def fake_cli(tmp_path, body):
    p = tmp_path / "relate"
    p.write_text("#!/bin/sh\n" + body)
    p.chmod(0o755)
    return str(p)


@pytest.mark.skipif(os.name == "nt", reason="the fake relate CLI is a POSIX shell script")
def test_env_file_is_private_and_removed(tmp_path):
    seen = tmp_path / "seen"
    cli = fake_cli(tmp_path, f'{{ stat -c %a "$3" 2>/dev/null || stat -f %Lp "$3"; }} > {seen}; cat "$3" >> {seen}; echo "$7" >> {seen}; '
                             'echo "pulled 1 new / 0 reused nodes"\n')
    out = C.relate_pull(cli, ["B", "A"], tmp_path / "x.rl")
    mode, *lines = seen.read_text().splitlines()
    assert mode == "600" and "pulled 1 new" in out
    assert any(ln.startswith("NEO4J_URI=http") for ln in lines) and any(ln.startswith("NEO4J_DATABASE=") for ln in lines)
    assert lines[-1] == 'ids=["A", "B"]'
    assert not list(pathlib.Path("/tmp").glob("tracelink-pull-*/office.env"))


@pytest.mark.skipif(os.name == "nt", reason="the fake relate CLI is a POSIX shell script")
def test_failed_pull_falls_back_to_the_bolt_copy(tmp_path):
    cli = fake_cli(tmp_path, 'echo "error: connection refused" >&2; exit 3\n')
    demo = relate.connect(str(ROOT / "data" / "demo.rl"), read_only=True)
    try:
        hits = checks.run(demo)
        # The demo file stands in for an office graph server here, so the pull is tried (and fails).
        desk = C.Desk(tmp_path / "cases", lambda fn: fn(demo, "Neo4j"), hits, cli=lambda: cli)
        st = desk.open("NV-T-047")
        assert st.get("copiedWith") is None and "connection refused" in st["pullFailed"] and st["check"]["same"]
        desk.close()
    finally:
        demo.close()


def test_no_pull_on_the_demo_file_or_when_turned_off(tmp_path, monkeypatch):
    monkeypatch.setenv("TRACELINK_RELATE_PULL", "off")
    assert C.relate_cli() is None
    cli = fake_cli(tmp_path, "exit 9\n")
    demo = relate.connect(str(ROOT / "data" / "demo.rl"), read_only=True)
    try:
        desk = C.Desk(tmp_path / "cases", lambda fn: fn(demo, "demo file"), checks.run(demo), cli=lambda: cli)
        st = desk.open("NV-T-047")
        assert st["source"] == "demo file" and st.get("copiedWith") is None and st.get("pullFailed") is None
        desk.close()
    finally:
        demo.close()
