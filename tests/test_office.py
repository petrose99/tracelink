"""The office store: the nine checks give the same findings on the graph server as on data/demo.rl, and without a
graph server the demo file plays the office store.

The parity test needs the office store running with the demo world loaded (seed 7, 68 firms):
    docker compose up -d office && python -m tracelink.load_office
and is skipped otherwise.
"""

import datetime as dt
import pathlib

import pytest
import relate

from checks import run as checks
from tracelink import office

ROOT = pathlib.Path(__file__).resolve().parents[1]
DEMO = ROOT / "data" / "demo.rl"


@pytest.fixture(scope="module")
def demo():
    return relate.connect(str(DEMO), read_only=True)


@pytest.fixture(scope="module")
def neo(demo):
    db = office.connect()
    if db is None or not office.has_world(db) or office.totals(db) != office.totals(demo):
        pytest.skip("no office store with the demo world: docker compose up -d office && python -m tracelink.load_office")
    yield db
    db.close()


def test_off_means_the_demo_file_plays_the_office_store(monkeypatch):
    monkeypatch.setenv("TRACELINK_OFFICE", "off")
    assert office.connect() is None
    hits = [{"check": "R1"}]
    src = office.worklist_source("demo.rl", {"nodes": 1, "relationships": 0}, hits)
    assert src["engine"] == "demo file" and src["hits"] is hits and src["note"] == "office store turned off"


def test_nothing_listening_falls_back_quickly():
    src = office.worklist_source("demo.rl", {"nodes": 1, "relationships": 0}, [], uri="bolt://127.0.0.1:9")
    assert src["engine"] == "demo file" and src["note"] == "no office store running"


def test_bolt_values_become_relate_values():
    class D:
        def to_native(self):
            return dt.date(2025, 3, 1)
    assert office.native({"a": [D(), 2]}) == {"a": [dt.date(2025, 3, 1), 2]}


def test_same_hits_ignores_the_order_of_cited_records():
    a = [{"check": "R1", "members": ["x"], "value": 1.0, "why": "w", "refs": ["p", "q"]}]
    b = [{**a[0], "refs": ["q", "p"]}]
    assert office.same_hits(a, b)
    assert not office.same_hits(a, [{**a[0], "refs": ["p"]}])


def test_the_office_store_is_read_only_from_the_app(neo):
    with pytest.raises(Exception):
        neo.execute("CREATE (:Probe)")
    assert neo.execute("MATCH (n:Probe) RETURN count(n) AS n")[0]["n"] == 0


def test_same_world_in_both(demo, neo):
    assert office.totals(neo) == office.totals(demo)
    assert checks.params(neo) == checks.params(demo)


@pytest.mark.parametrize("iid", checks.IDS)
def test_each_check_gives_the_same_rows_on_both_engines(demo, neo, iid):
    """Same file, no changes for either engine: plain Cypher both accept (no procedures)."""
    assert office.same_hits(checks.run(neo, [iid]), checks.run(demo, [iid]))
    assert checks.run(neo, [iid]), f"{iid} finds nothing on the office store"


def test_worklist_source_uses_the_office_store(demo, neo):
    file_hits = checks.run(demo)
    src = office.worklist_source("demo.rl", office.totals(demo), file_hits)
    assert src["engine"] == "Neo4j" and src["same"] is True and src["note"] is None
    assert src["version"].startswith("Neo4j/") and src["checksMs"] >= 0
    assert len(src["hits"]) == len(file_hits)
