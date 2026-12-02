"""The finish pass (step 4p): nothing on screen is switched off, and each flagged case opens with why its firms are linked.

The browser side (no disabled control on any page, no failed request, the starter run on #/graph) is checked by
web/scripts/axe-shots.mjs; here are the parts that run without a browser.
"""

import json
import pathlib
import re
import shutil
import subprocess
import sys

import pytest
import relate

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from checks import run as checks  # noqa: E402
from tracelink.cases import Cases  # noqa: E402

WEB = ROOT / "web"
SRC = WEB / "src"
NODE = shutil.which("node")


def src_text():
    return "\n".join(p.read_text() for p in SRC.rglob("*.ts*"))


def test_no_off_controls_left_in_the_front_end():
    s = src_text()
    for phrase in ("off in the demo", "Decisions are not recorded", "analyst workspace", "Export CSV"):
        assert phrase not in s, phrase
    # The pages no longer ask for what this app does not serve (saved views, outcomes, export): no 503 in the console.
    pages = "\n".join(p.read_text() for p in (SRC / "pages").glob("*.tsx"))
    for call in ("listViews(", "loadOutcomes(", "recordOutcome(", "createView(", "ExportPanel"):
        assert call not in pages, call
    assert not (SRC / "pages" / "Outcomes.tsx").exists()


def test_glossary_defines_without_repeating_the_term():
    s = (SRC / "checks.ts").read_text()
    m = re.search(r'INFO_REQUEST = "([^"]+)"', s)
    assert m and not m.group(1).lower().startswith("information request")
    assert '"Outcome"' not in s and '"Random draw"' not in s


@pytest.mark.skipif(not NODE, reason="needs node")
def test_every_flagged_case_says_why_its_firms_are_linked():
    db = relate.connect(str(ROOT / "data" / "demo.rl"), read_only=True)
    try:
        cs = Cases(db, checks.run(db), {i: checks.load(i)[0] for i in checks.IDS})
        files = {ref: c["hits"] for ref, c in cs.cases.items() if c.get("hits")}
    finally:
        db.close()
    assert len(files) >= 9
    out = subprocess.run([NODE, "--experimental-strip-types", "--no-warnings", str(WEB / "scripts" / "link-lines.mjs")],
                         input=json.dumps(files), capture_output=True, text=True, timeout=60, check=True)
    got = json.loads(out.stdout)
    for ref, hits in files.items():
        for h, g in zip(hits, got[ref]):
            lines = g["lines"]
            assert lines, (ref, h["id"])
            # One line per link, fewer lines than records when payments or declarations repeat; every record is named once.
            assert len(lines) <= len(h["refs"])
            assert sum(len(x["recs"]) for x in lines) <= len(h["refs"])
            for x in lines:
                assert x["text"] and x["recs"], (ref, x)
                assert "undefined" not in x["text"] and "null" not in x["text"] and "NaN" not in x["text"], x["text"]
    # The two-firm example: Rosa Lima's two register rows and the payments both ways.
    t = [x["text"] for x in got["NV-T-047"][0]["lines"]]
    assert "Rosa Lima (NV-P-047) is director of NV-T-047" in t
    recs = [r for x in got["NV-T-047"][0]["lines"] for r in x["recs"]]
    assert "company register row NV-T-047/NV-P-047, 2012-02-17" in recs
    assert any(x.startswith("NV-T-047 paid NV-T-048 ") and "bank payments" in x for x in t)
