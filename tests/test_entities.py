"""Step 4zu part 2: the entity layer in data/demo.rl, and rebuilding the demo world without Splink.

Every register entry (person, taxpayer, party abroad, and an account abroad known only by a written name) has
exactly one (:Entity) over it; entries the matches join at or above the cutoff share one. Records are never
merged or changed. The counts against our own plants are a self-test, not evidence."""

import json
import pathlib
import sys

import pytest
import relate

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from world import generate as G  # noqa: E402
from world import linkage as L  # noqa: E402


@pytest.fixture(scope="module")
def db():
    d = relate.connect(str(ROOT / "data" / "demo.rl"), read_only=True)
    yield d
    d.close()


def q(db, cy, p=None):
    return [dict(r) for r in db.execute(cy, p or {})]


def test_every_register_entry_has_exactly_one_entity(db):
    for label in ("Person", "Taxpayer", "ForeignParty"):
        bad = q(db, f"MATCH (x:{label}) OPTIONAL MATCH (e:Entity)-[:RESOLVES]->(x) WITH x, count(e) AS n "
                    "WHERE n <> 1 RETURN x.id AS id, n")
        assert bad == [], label
    run = q(db, "MATCH (l:LinkageRun) RETURN l.entities AS n, l.entitiesOfMany AS many, "
                "l.personRecords + l.taxpayerRecords + l.abroadRecords AS records")[0]
    assert q(db, "MATCH (e:Entity) RETURN count(e) AS n")[0]["n"] == run["n"]
    assert q(db, "MATCH (:Entity)-[r:RESOLVES]->() RETURN count(r) AS n")[0]["n"] == run["records"]


def test_entities_follow_the_matches_above_the_cutoff(db):
    many = q(db, "MATCH (e:Entity) WHERE e.size > 1 MATCH (e)-[r:RESOLVES]->(x) "
                 "RETURN e.id AS e, collect(x.id) AS ids, min(r.weight) AS w")
    cutoff = q(db, "MATCH (l:LinkageRun) RETURN l.cutoff AS c")[0]["c"]
    for m in many:
        assert m["e"] == "ENT-" + min(m["ids"]) and m["w"] >= cutoff
        assert q(db, "MATCH (e:Entity {id: $e}), (p {id: $p}) RETURN e.label = p.label AS same",
                 {"e": m["e"], "p": min(m["ids"])})[0]["same"]
        a, b = sorted(m["ids"])[:2]
        assert q(db, "MATCH (a {id: $a})-[s:MAY_BE_SAME]-(b {id: $b}) WHERE s.aboveCutoff RETURN count(s) AS n",
                 {"a": a, "b": b})[0]["n"] >= 1
    # Self-test, not evidence: the four people the register stage entered twice, and nothing else.
    planted = json.loads((ROOT / "data" / "planted.json").read_text())["linkage"]
    twice = sorted(sorted(x["ids"]) for x in planted if x["kind"] == "same_person")
    assert sorted(sorted(m["ids"]) for m in many) == twice and len(twice) == 4
    alone = q(db, "MATCH (e:Entity)-[r:RESOLVES]->() WHERE e.size = 1 AND r.weight IS NOT NULL RETURN count(r) AS n")
    assert alone[0]["n"] == 0


def test_records_are_not_changed_by_the_layer(db):
    w = G.build(7, registers=True)
    assert q(db, "MATCH (t:Taxpayer) RETURN count(t) AS n")[0]["n"] == len(w.nodes["Taxpayer"]) == 75
    assert q(db, "MATCH (p:Person) RETURN count(p) AS n")[0]["n"] == len(w.nodes["Person"])
    meta = q(db, "MATCH (g:GraphMeta) RETURN g.firms AS firms, g.registers AS reg, g.seed AS seed")[0]
    assert meta == {"firms": 68, "reg": True, "seed": 7}


def test_entities_union_chains_and_singletons():
    entries = [{"kind": "Person", "label": "Person", "id": i, "written": i.lower()} for i in ("P3", "P1", "P2", "P4")]
    pairs = [{"a": "P1", "b": "P2", "weight": 5.0}, {"a": "P2", "b": "P3", "weight": 6.0},
             {"a": "P3", "b": "P4", "weight": 1.0}]
    ents = L.entities(entries, pairs, 4.25)
    assert [(e["id"], e["size"]) for e in ents] == [("ENT-P1", 3), ("ENT-P4", 1)]
    assert {x["id"]: x["weight"] for x in ents[0]["records"]} == {"P1": 5.0, "P2": 6.0, "P3": 6.0}
    assert ents[1]["records"][0]["weight"] is None and ents[0]["written"] == "p1"


def test_demo_world_rebuilds_without_splink(monkeypatch):
    """The office loader rebuilds the demo from data/linkage.json when Splink is not installed."""
    monkeypatch.setitem(sys.modules, "splink", None)        # import splink -> ImportError
    w = G.build(7, registers=True, linkage=True)
    stored = json.loads(L.STORED.read_text())
    assert w.matches["pairs"] == stored["pairs"] and w.matches["entities"] == stored["entities"]
    with pytest.raises(RuntimeError, match="needs Splink"):
        G.build(11, registers=True, linkage=True)
