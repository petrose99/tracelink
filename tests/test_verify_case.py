"""Evidence anyone can check again (step 4zj): a sealed case file carries the officer's result, the checks' version,
the Relate version and the decisions, with a fingerprint over all of it; `python -m tracelink.verify_case` checks the
fingerprints, reruns the same nine checks on the Relate file and on the plain export, and says "same result as the
officer's" or exactly what differs. The shipped demo verifies; its deliberately altered copy does not."""

import json
import pathlib
import shutil
import sys

import relate

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from agent import propose as P  # noqa: E402
from checks import run as checks  # noqa: E402
from tracelink import casecopy as C  # noqa: E402
from tracelink import guesses as G  # noqa: E402
from tracelink import review as R  # noqa: E402
from tracelink import verify_case as V  # noqa: E402

DEMO = ROOT / "examples" / "case-file"
GOOD = DEMO / "NV-T-047" / "NV-T-047.seal.json"
BAD = DEMO / "NV-T-047-altered" / "NV-T-047.seal.json"


def test_the_shipped_case_file_gives_the_officers_result():
    r = V.verify(GOOD)
    assert r["ok"], r["problems"]
    assert r["runs"] == {"Relate file": 1, "plain export": 1}
    assert any("same result as the officer's" in x for x in r["lines"])
    seal = json.loads(GOOD.read_text())
    assert seal["result"][0]["check"] == "R4" and seal["result"][0]["members"] == ["NV-T-047", "NV-T-048"]
    assert seal["decisions"][0]["decision"] == "reject" and seal["relate"] == relate.__version__
    assert seal["checks"]["sha256"] == C.checks_sha256(checks.HERE)


def test_the_altered_copy_fails_and_says_what_differs():
    r = V.verify(BAD)
    assert not r["ok"]
    assert any(p.startswith("plain export: ") for p in r["problems"])
    assert any("in the officer's result, not found now: R4" in p for p in r["problems"])
    assert not any(p.startswith(("seal:", "Relate file:")) for p in r["problems"])   # only the export was touched
    assert "records: in the Relate file, not in the export: NV-P-047 DIRECTS NV-T-048" in r["problems"]
    assert (DEMO / "NV-T-047-altered" / "ALTERED.md").is_file()


def test_verifying_leaves_the_case_file_alone():
    before = {p.name: C.sha256(p) for p in GOOD.parent.iterdir()}
    V.verify(GOOD)
    assert {p.name: C.sha256(p) for p in GOOD.parent.iterdir()} == before


def test_an_edited_seal_or_a_wrong_given_fingerprint_is_caught(tmp_path):
    shutil.copytree(GOOD.parent, tmp_path / "c")
    seal_path = tmp_path / "c" / GOOD.name
    seal = json.loads(seal_path.read_text())
    good = seal["sealSha256"]
    assert V.verify(seal_path, expect=good)["ok"]
    r = V.verify(seal_path, expect="0" * 64)
    assert [p.split(":")[0] for p in r["problems"]] == ["fingerprint you were given"]
    seal["result"] = []                                   # "the officer found nothing"
    seal_path.write_text(json.dumps(seal))
    r = V.verify(seal_path)
    assert r["problems"][0].startswith("seal: fingerprint") and "edited after sealing" in r["problems"][0]
    assert any("found now, not in the officer's result: R4" in p for p in r["problems"])


def test_a_missing_file_is_a_difference_not_a_crash(tmp_path):
    shutil.copytree(GOOD.parent, tmp_path / "c")
    (tmp_path / "c" / "NV-T-047.rl").unlink()
    r = V.verify(tmp_path / "c" / GOOD.name)
    assert not r["ok"] and r["problems"] == ["Relate file: NV-T-047.rl is missing"]
    assert r["runs"] == {"plain export": 1}


def test_other_checks_are_not_run_as_if_they_were_the_sealed_ones(tmp_path):
    want = {"sha256": "f" * 64, "commit": None}
    folder, how = V.checks_folder(want, tmp_path)
    assert folder is None and "no git commit" in how
    folder, how = V.checks_folder(C.checks_version(), tmp_path)
    assert folder == checks.HERE
    # checks/run1 (the blind run-1 checks) have another fingerprint
    assert C.checks_sha256(checks.HERE / "run1") != C.checks_sha256(checks.HERE)


def test_find_seal_from_the_rl_the_export_or_the_folder():
    assert V.find_seal(GOOD.parent) == GOOD
    assert V.find_seal(GOOD.parent / "NV-T-047.rl") == GOOD
    assert V.find_seal(GOOD.parent / "NV-T-047.json") == GOOD


def test_a_desk_seal_carries_the_ledger_decisions_on_its_case_only(tmp_path):
    db = relate.connect(str(ROOT / "data" / "demo.rl"), read_only=True)
    hits = checks.run(db)
    try:
        desk = C.Desk(tmp_path, lambda fn: fn(db, "demo file"), hits)
        desk.open("NV-T-051")
        desk.run("NV-T-051", lambda c: P.investigate(lambda fn: fn(c), "NV-T-051", cfg=False))
        g = desk.run("NV-T-051", lambda c: G.listing(c)[0])
        ledger = R.Ledger(tmp_path / "ledger.jsonl")
        e = ledger.append(R.entry("NV-T-051", g, "reject", "no such director", R.DEFAULT_OFFICER,
                                  R.versions(db, g["refs"])))
        desk.run("NV-T-051", lambda c: R.mark(c, g["guessId"], "reject", "no such director", R.DEFAULT_OFFICER, e["at"]))
        ledger.append({**e, "case": "NV-T-061", "guessId": "G-NV-T-061-1"})       # another case's decision
        s = desk.seal("NV-T-051", ledger.entries())["seal"]
        desk.close()
    finally:
        db.close()
    assert [x["guessId"] for x in s["decisions"]] == [g["guessId"]]
    assert s["sealSha256"] == C.seal_sha256(s)
    r = V.verify(tmp_path / "NV-T-051.seal.json")
    assert r["ok"], r["problems"]
    assert any(x.startswith("matches    officer's decision ") for x in r["lines"])


def test_cli_exit_codes(capsys):
    assert V.main([str(GOOD)]) == 0
    assert "SAME RESULT AS THE OFFICER'S" in capsys.readouterr().out
    assert V.main([str(BAD)]) == 1
    assert "NOT THE OFFICER'S CASE FILE AS SEALED: 3 things differ." in capsys.readouterr().out


def test_a_damaged_seal_says_so_in_plain_words(tmp_path):
    import pytest
    bad = tmp_path / "X.seal.json"
    for text in ("{not json", json.dumps({"case": "X"})):
        bad.write_text(text)
        with pytest.raises(SystemExit, match="damaged or incomplete"):
            V.verify(bad)


def _old_compare(officer, now):
    """tracelink/verify_case.py compare before 4zt part 2c (1b4f11b), kept frozen to show Relate says the same."""
    def k(h):
        return (h["check"], tuple(h["members"]))
    a, b = {k(h): h for h in officer}, {k(h): h for h in now}
    out = []
    for x in sorted(a.keys() - b.keys()):
        out.append(f"in the officer's result, not found now: {V._name(a[x])}")
    for x in sorted(b.keys() - a.keys()):
        out.append(f"found now, not in the officer's result: {V._name(b[x])}")
    for kk in sorted(a.keys() & b.keys()):
        x, y = a[kk], b[kk]
        for f in ("value", "why"):
            if x[f] != y[f]:
                out.append(f"{V._name(x)}: {f} was {x[f]!r}, now {y[f]!r}")
        if sorted(x["refs"]) != sorted(y["refs"]):
            gone, new = sorted(set(x["refs"]) - set(y["refs"])), sorted(set(y["refs"]) - set(x["refs"]))
            out.append(f"{V._name(x)}: records cited differ" + (f"; no longer cited: {', '.join(gone)}" if gone else "")
                       + (f"; newly cited: {', '.join(new)}" if new else ""))
    return out


def test_relate_rechecks_a_sealed_result_as_the_old_compare_did():
    """checks/recheck.cypher on Relate gives the same lines as the old Python compare: on every case of the demo
    world (each case's findings against themselves, against nothing, and against another case's), and on altered
    copies (a value, a why, records cited, a firm, a check changed)."""
    import copy
    import random
    db = relate.connect(str(ROOT / "data" / "demo.rl"), read_only=True)
    try:
        hits = checks.run(db)
    finally:
        db.close()
    refs = sorted({m for h in hits for m in h["members"]})
    per = {r: C.case_hits(hits, r) for r in refs}
    pairs = [(per[r], per[r]) for r in refs] + [(per[r], []) for r in refs] + [([], per[r]) for r in refs]
    pairs += [(per[a], per[b]) for a, b in zip(refs, refs[1:])]
    rnd = random.Random(7)
    for r in refs:
        for _ in range(3):
            now = copy.deepcopy(per[r])
            for h in now:
                c = rnd.randrange(6)
                if c == 0:
                    h["value"] = h["value"] + 1
                elif c == 1:
                    h["why"] = (h.get("why") or "") + " (edited)"
                elif c == 2 and h["refs"]:
                    h["refs"] = h["refs"][1:] + ["X-NEW-1"]
                elif c == 3:
                    h["members"] = list(h["members"]) + ["NV-T-999"]
                elif c == 4:
                    h["check"] = "R0"
            pairs.append((per[r], now))
    assert any(V.compare(a, b) for a, b in pairs) and any(not V.compare(a, b) for a, b in pairs)
    for a, b in pairs:
        assert V.compare(a, b) == _old_compare(a, b)
