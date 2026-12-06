"""The blind record-linkage grader (world/blind/linkage_grade.py): what counts as joined, partly joined, wrongly
joined and an ordinary wrong pair. Synthetic results; no Splink, no blind world."""

from world.blind.linkage_grade import grade_world, summarise
from world.homes import add_homes


def result(entities, pairs=()):
    return {"entities": [{"id": "ENT-" + ids[0], "size": len(ids), "records": [{"id": i} for i in ids]}
                         for ids in entities],
            "pairs": [{"a": a, "b": b, "weight": w} for a, b, w in pairs]}


def test_same_groups_joined_partly_and_not():
    res = result([["P1", "P2"], ["P3", "P4"], ["P5"], ["P6"], ["P7"]], [("P1", "P2", 6.0)])
    keys = [{"group": "a", "kind": "same", "entity": "Person", "ids": ["P1", "P2"], "mess": "initial"},
            {"group": "b", "kind": "same", "entity": "Person", "ids": ["P3", "P4", "P5"], "mess": "typo"},
            {"group": "c", "kind": "same", "entity": "Person", "ids": ["P6", "P7"], "mess": "typo"}]
    g = grade_world(res, keys)
    assert [x["outcome"] for x in g["groups"]] == ["joined", "partly joined", "not joined"]
    assert g["groups"][0]["weights"] == [6.0]
    assert g["wrongPairs"] == []
    s = summarise([g])
    assert (s["same"], s["joined"], s["partlyJoined"], s["notJoined"]) == (3, 1, 1, 1)
    assert s["byMess"]["typo"]["notJoined"] == 1


def test_different_groups_and_ordinary_wrong_pairs():
    res = result([["P1", "P2"], ["P3"], ["P4"], ["P8", "P9"]])
    keys = [{"group": "x", "kind": "different", "entity": "Person", "ids": ["P1", "P2"], "mess": "namesake"},
            {"group": "y", "kind": "different", "entity": "Person", "ids": ["P3", "P4"], "mess": "namesake"}]
    g = grade_world(res, keys)
    assert [x["outcome"] for x in g["groups"]] == ["wrongly joined", "kept apart"]
    assert {(tuple(p["pair"]), p["ordinary"]) for p in g["wrongPairs"]} == {(("P1", "P2"), False), (("P8", "P9"), True)}
    s = summarise([g])
    assert (s["wronglyJoined"], s["wrongPairs"], s["wrongPairsOrdinary"]) == (1, 2, 1)


def test_entry_missing_from_the_records_is_reported():
    g = grade_world(result([["P1"]]), [{"group": "z", "kind": "same", "entity": "Person", "ids": ["P1", "PX"]}])
    assert g["groups"][0]["outcome"] == "not joined" and g["groups"][0]["missingEntries"] == ["PX"]


def test_add_homes_gives_every_person_one_home_and_is_seeded():
    from world.generate import build
    a, b = build(11), build(11)
    ha, hb = add_homes(a, 11), add_homes(b, 11)
    assert ha == hb and set(ha) == {p["id"] for p in a.nodes["Person"]}
    assert sum(l[0] == "LIVES_AT" for l in a.links) == len(a.nodes["Person"])


def test_published_blind_result_matches_the_sealed_key_and_the_docs():
    import json
    import pathlib
    root = pathlib.Path(__file__).resolve().parents[1]
    r = json.loads((root / "results/blind-linkage.json").read_text())
    sha = (root / "results/blind-linkage-key.sha256").read_text().split()[0]
    assert r["keySha256"] == sha and r["settings"] == "linkage-1" and r["cutoff"] == 4.25
    assert r["seeds"] == [401, 402, 403, 404, 405] and (root / r["planter"]).exists()
    s = r["summary"]
    assert (s["joined"], s["same"], s["wronglyJoined"], s["different"]) == (44, 124, 6, 65)
    assert s["byEntity"]["ForeignParty"]["joined"] == 0
    doc = (root / "docs/LINKAGE.md").read_text()
    assert "44 of 124" in doc and "6 of 65" in doc and "0 of 35" in doc
