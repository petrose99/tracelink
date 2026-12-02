"""docs/LIMITS.md's two worked examples: a lawful pair R3 questions, and the R4 case missed when one fact changes."""

import pathlib

from world.limits import changed_director, lawful_pair

ROOT = pathlib.Path(__file__).resolve().parent.parent


def test_lawful_pair_is_questioned_by_r3_only():
    x = lawful_pair()
    ids = [f["id"] for f in x["firms"]]
    assert [h["check"] for h in x["hits"]] == ["R3"]
    assert x["hits"][0]["members"] == ids
    assert "Northgate Metals" in x["hits"][0]["why"] and "Portside Clearing" in x["hits"][0]["why"]


def test_changed_director_hides_the_r4_case():
    y = changed_director()
    assert [f["id"] for f in y["firms"]] == ["NV-T-047", "NV-T-048"]
    assert y["director"]["label"] == "Rosa Lima"
    assert [h["check"] for h in y["before"]] == ["R4"]
    assert y["after"] == []


def test_limits_doc_matches_the_examples():
    doc = (ROOT / "docs/LIMITS.md").read_text()
    x, y = lawful_pair(), changed_director()
    assert x["hits"][0]["why"] in doc
    for f in x["firms"] + y["firms"]:
        assert f"{f['label']} ({f['id']})" in doc
    assert "A flag is a question, not a finding." in doc
    assert "docs/LIMITS.md" in (ROOT / "README.md").read_text()
