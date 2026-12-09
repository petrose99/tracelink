"""world/sweep.py (the seed sweep), the Kaggle packer, and the committed results/sweep.json docs/SELF-TEST.md reports."""

import base64
import io
import json
import pathlib
import tarfile

import pytest

from world import kaggle_sweep
from world.sweep import parse_seeds, sweep

ROOT = pathlib.Path(__file__).resolve().parent.parent


def test_parse_seeds():
    assert parse_seeds("1-3") == [1, 2, 3]
    assert parse_seeds("7,11,3-4,7") == [3, 4, 7, 11]
    with pytest.raises(ValueError):
        parse_seeds(" , ")


def test_small_sweep_catches_all_and_nothing_else():
    res = sweep([5, 9], 120, say=lambda *_: None)
    s = res["summary"]
    assert res["schema"] == "tracelink.sweep/2" and s["worlds"] == 2 and s["firmsScanned"] == 240
    assert s["caught"] == s["planted"] == 18
    assert s["lookalikesFlagged"] == 0 and s["otherFlags"] == 0 and s["worldsAllCaughtNothingElse"] == 2
    assert [r["seed"] for r in res["rows"]] == [5, 9]
    assert all("background" not in r for r in res["rows"])
    assert "members" not in json.dumps(res)  # counts only, never which firms were planted
    u = s["usualPick"]
    assert list(u) == ["turnover", "claims", "sector", "random"]
    assert all(v["picked"] == s["firmsFlagged"] for v in u.values())
    assert all(0 <= v["allFirms"] <= v["reached"] <= s["planted"] for v in u.values())


def test_usual_pick_is_repeatable_and_its_own_draw():
    from world.generate import build
    from world.usualpick import picks
    w = build(5, 120)
    a, fa = picks(w, 16, 5)
    b, fb = picks(w, 16, 5)
    assert a == b and fa == fb
    assert all(len(v) == 16 for v in a.values())
    assert build(5, 120).nodes == w.nodes  # picking draws nothing from the world's own stream


def test_kaggle_bundle_holds_only_code():
    src = kaggle_sweep.kernel_source("1-2", 100, 1)
    code = src.split('CODE = "', 1)[1].split('"', 1)[0]
    names = tarfile.open(fileobj=io.BytesIO(base64.b64decode(code)), mode="r:gz").getnames()
    assert sorted(names) == sorted(kaggle_sweep.FILES)
    assert not any(x.startswith("data/") or ".env" in x or "planted" in x for x in names)
    env = (ROOT / ".env").read_text() if (ROOT / ".env").exists() else ""
    for line in env.splitlines():
        if "=" in line and len(line.split("=", 1)[1].strip()) > 8:
            assert line.split("=", 1)[1].strip() not in src


def test_committed_sweep_result():
    res = json.loads((ROOT / "results/sweep.json").read_text())
    s = res["summary"]
    assert res["schema"] == "tracelink.sweep/2" and res["env"]["host"] == "kaggle"
    assert res["config"]["firms"] == 2000 and s["worlds"] == len(res["rows"]) >= 30
    assert s["caught"] == s["planted"] and s["lookalikesFlagged"] == 0 and s["otherFlags"] == 0
    assert s["firmsScanned"] == sum(r["firms"] for r in res["rows"])
    assert set(s["usualPick"]) == {"turnover", "claims", "sector", "random"}
    assert all(v["reached"] < s["caught"] for v in s["usualPick"].values())
    assert "members" not in json.dumps(res)


def test_committed_sweep_after_fixes_the_readme_reports():
    res = json.loads((ROOT / "results/sweep-after-fixes.json").read_text())
    s = res["summary"]
    assert res["config"]["firms"] == 2000 and s["worlds"] == len(res["rows"]) == 40
    assert s["caught"] == s["planted"] == 360 and s["lookalikesFlagged"] == 0 and s["otherFlags"] == 2
    doc = (ROOT / "docs/SELF-TEST.md").read_text()      # step 5: the detail moved out of the README
    assert "sweep-after-fixes.json" in doc and "ordinary firms flagged | 2 " in doc
    assert "docs/SELF-TEST.md" in (ROOT / "README.md").read_text()
