"""The blind test's grading rule (docs/BLIND-TEST.md) and the committed result."""

import json
import pathlib

from world.blind.grade import caught_by, grade_world, summarise

ROOT = pathlib.Path(__file__).resolve().parents[1]


def hit(check, *members):
    return {"check": check, "members": sorted(members), "refs": []}


def test_one_firm_plant_caught_by_any_result_flagging_it():
    assert caught_by(["A"], [hit("R7", "A")]) == (True, False, ["R7"])
    assert caught_by(["A"], [hit("R4", "A", "Z")]) == (True, False, ["R4"])


def test_multi_firm_plant_needs_two_of_its_firms_in_one_result():
    hits = [hit("R4", "A", "Z"), hit("R5", "B", "Y")]
    assert caught_by(["A", "B"], hits) == (False, True, [])           # each firm flagged, never together: touched
    assert caught_by(["A", "B", "C"], [hit("R6", "A", "C", "Q")]) == (True, False, ["R6"])
    assert caught_by(["A", "B"], [hit("R1", "X", "Y")]) == (False, False, [])


def test_grade_world_counts_ordinary_flags_and_demo_cases():
    world = {"seed": 1,
             "plants": [{"id": "F2-scheme-1", "family": "F2", "role": "scheme", "members": ["A", "B"]},
                        {"id": "F2-lookalike-1", "family": "F2", "role": "lookalike", "members": ["C", "D"]}],
             "demo": [{"check": "R9", "members": ["N"], "role": "hit"},
                      {"check": "R9", "members": ["M"], "role": "lookalike"}]}
    hits = [hit("R4", "A", "B"), hit("R9", "N"), hit("R3", "O", "P"), hit("R5", "C", "Q")]
    g = grade_world(hits, world)
    out = {p["id"]: p["outcome"] for p in g["plants"]}
    assert out == {"F2-scheme-1": "caught", "F2-lookalike-1": "touched"}
    assert g["demo"] == {"caught": 1, "of": 1, "lookalikesFlagged": 0, "lookalikes": 1}
    assert g["ordinary"] == [{"seed": 1, "check": "R3", "members": ["O", "P"]}]
    s = summarise([g])
    assert (s["caught"], s["schemes"], s["lookalikesFlagged"], s["lookalikesTouched"], s["ordinaryFlags"]) == (1, 1, 0, 1, 1)
    assert s["families"]["F2"]["checksCatching"] == ["R4"]


def test_committed_result_matches_the_preregistered_design():
    res = json.loads((ROOT / "results" / "blind.json").read_text())
    sealed = (ROOT / "results" / "blind-key.sha256").read_text().split()[0]
    assert res["keySha256"] == sealed
    assert res["seeds"] == [201, 202, 203, 204, 205] and res["firms"] == 2000
    s = res["summary"]
    assert s["schemes"] == 100 and s["lookalikes"] == 100
    assert s["caught"] + s["touched"] + s["missed"] == 100
    for f in s["families"].values():
        assert f["schemes"] == 10 and f["lookalikes"] == 10


def test_run1_checks_kept_and_loadable():
    """checks/run1 holds the nine checks as they were for blind run 1, so run 2's plants can be graded by both."""
    from checks.run import IDS, load
    for iid in IDS:
        title, _, q = load(iid, ROOT / "checks" / "run1")
        assert title and "RETURN" in q
    assert "ships goods in" in load("R2", ROOT / "checks" / "run1")[0]
    assert load("R2")[0] != load("R2", ROOT / "checks" / "run1")[0]


def test_grade_flags_parse_seeds_and_planter():
    from world.blind.grade import parse_seeds, planter_of
    assert parse_seeds("301-305") == [301, 302, 303, 304, 305]
    assert callable(planter_of("world.blind.plants_a"))


def test_blind_run_2_result_matches_its_sealed_key_and_both_check_sets():
    """Run 2 (seeds 301-305, plants_b): graded by the checks in use and by the run-1 checks, same sealed key."""
    now = json.loads((ROOT / "results" / "blind-2.json").read_text())
    old = json.loads((ROOT / "results" / "blind-2-run1-checks.json").read_text())
    sha = (ROOT / "results" / "blind2-key.sha256").read_text().split()[0]
    assert now["keySha256"] == old["keySha256"] == sha
    assert now["seeds"] == [301, 302, 303, 304, 305] and now["planter"] == "world/blind/plants_b.py"
    assert now["checks"] == "checks" and old["checks"] == "checks/run1"
    assert now["summary"]["schemes"] == old["summary"]["schemes"] == 100
    assert (now["summary"]["caught"], old["summary"]["caught"]) == (58, 41)


def test_blind_run_2_every_miss_explained_and_predictions_from_the_preregistration():
    res = json.loads((ROOT / "results/blind-2.json").read_text())
    fams = res["summary"]["families"]
    ex, pred = res["explained"], res["predicted"]
    # one plain explanation per family, plus the lookalikes, the demo miss and the ordinary flag
    assert set(fams) | {"lookalikes", "demo", "ordinary"} == set(ex)
    assert all(ex[k].strip() for k in ex)
    for f, x in fams.items():
        if x["missed"] or x["touched"]:
            assert str(x["caught"]) in ex[f] or "ten" in ex[f]
        assert len(pred[f]) == 4 and pred[f][0] <= pred[f][1] and pred[f][2] <= pred[f][3]
    # the ranges are the ones committed in docs/BLIND-TEST.md before the plants existed
    doc = (ROOT / "docs/BLIND-TEST.md").read_text()
    assert "**55–85 of 100**" in doc and pred["all"] == [55, 85, 5, 35] and pred["run1Checks"] == [35, 70, 5, 40]
    assert "0–3 over the five worlds" in doc and pred["ordinary"] == [0, 3]


def test_readme_shows_both_runs_and_the_footer_reads_run_2():
    readme = (ROOT / "README.md").read_text()
    doc = (ROOT / "docs/BLIND-RESULTS.md").read_text()   # step 5: the README keeps the headline, the doc the detail
    b1 = json.loads((ROOT / "results/blind.json").read_text())["summary"]
    b2 = json.loads((ROOT / "results/blind-2.json").read_text())["summary"]
    assert "Blind run 1 (before fixes)" in doc and "Blind run 2 (fresh plants, after fixes)" in doc
    assert f"**{b2['caught']} of 100**" in doc and f"{b1['caught']} of 100 (predicted" in doc
    assert f"**{b2['caught']} of 100**" in readme and f"{b1['caught']} of 100" in readme
    assert "docs/BLIND-RESULTS.md" in readme
    footer = (ROOT / "web/src/footer.tsx").read_text()   # sh1: the About page went; the footer reads run 2, never typed
    assert "results/blind-2.json" in footer and f"{b2['caught']} of" not in footer
