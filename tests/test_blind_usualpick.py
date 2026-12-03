"""The usual audit pick on the blind worlds (world/blind/usualpick.py) and its committed result."""

import json
import pathlib

from world.blind.usualpick import checks_reach, combine, tally

ROOT = pathlib.Path(__file__).resolve().parents[1]
PLANTS = [{"family": "F5", "role": "scheme", "members": ["A", "B", "C"]},
          {"family": "F5", "role": "lookalike", "members": ["D", "E"]},
          {"family": "F9", "role": "scheme", "members": ["G"]}]


def test_a_pick_reaches_a_plant_when_it_holds_any_one_of_its_firms():
    t = tally(PLANTS, {"turnover": {"B", "Z"}, "random": {"D", "G"}, "sector": set(), "claims": {"Q"}})
    assert (t["turnover"]["schemes"], t["turnover"]["lookalikes"]) == (1, 0)
    assert (t["random"]["schemes"], t["random"]["lookalikes"]) == (1, 1)
    assert t["random"]["families"]["F9"] == {"schemes": 1, "lookalikes": 0}
    assert t["sector"]["schemes"] == 0 and t["claims"]["schemes"] == 0


def test_combine_adds_worlds_and_keeps_the_checks_strict_count_beside_the_loose_one():
    world = {"n": 3, "plantFirms": 6, "allFirms": 100, "medianMoneyIn": {"plantFirms": 300, "otherFirms": 100},
             "plantFirmsPicked": {"turnover": 2, "claims": 0, "sector": 0, "random": 1},
             "checks": checks_reach(PLANTS, {"A"}),
             "methods": tally(PLANTS, {"turnover": {"A", "D"}, "claims": set(), "sector": set(), "random": {"G"}})}
    blind = {"summary": {"caught": 0, "lookalikesFlagged": 0,
                         "families": {"F5": {"caught": 0, "lookalikesFlagged": 0}}}}
    s = combine([world, world], blind)
    assert s["picked"] == 6 and s["plantFirms"] == 12 and s["medianMoneyInRatio"] == 3.0
    assert s["checksAnyFirm"]["schemes"] == 2 and s["checksCaught"]["schemes"] == 0
    assert (s["methods"]["turnover"]["schemes"], s["methods"]["turnover"]["lookalikes"]) == (2, 2)
    assert s["methods"]["random"]["families"]["F9"]["schemes"] == 2


import pytest


@pytest.mark.parametrize("pick,graded,key", [("blind-usualpick.json", "blind.json", "blind-key.sha256"),
                                             ("blind-2-usualpick.json", "blind-2.json", "blind2-key.sha256")])
def test_committed_result_is_on_the_sealed_blind_plants(pick, graded, key):
    res = json.loads((ROOT / "results" / pick).read_text())
    blind = json.loads((ROOT / "results" / graded).read_text())
    sealed = (ROOT / "results" / key).read_text().split()[0]
    assert res["keySha256"] == sealed == blind["keySha256"] and res["keyChecked"]
    assert res["seeds"] == blind["seeds"]
    s = res["summary"]
    assert s["checksCaught"]["schemes"] == blind["summary"]["caught"]
    assert s["checksCaught"]["lookalikes"] == blind["summary"]["lookalikesFlagged"]
    # the loose count for the checks is caught + touched: any firm of the scheme questioned
    assert s["checksAnyFirm"]["schemes"] == blind["summary"]["caught"] + blind["summary"]["touched"]
    assert s["picked"] == sum(w["n"] for w in res["worlds"])
    for m in ("turnover", "claims", "sector", "random"):
        x = s["methods"][m]
        assert x["schemes"] == sum(f["schemes"] for f in x["families"].values()) <= 100
        assert x["lookalikes"] <= 100
