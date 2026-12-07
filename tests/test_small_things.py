"""fx1, the small things left by the finish pass: firm names in the case file and parties by name on the case page.
The case file names its firm and every party its records name, from the store's own labels; "Why these firms are
linked" reads a party outside the register by that name (the drawing's), never by its id. The checks' output is
untouched: R6's "->" is only shown differently, so the check text still carries it."""
import json
import pathlib
import shutil
import subprocess

import pytest
import relate

from checks import run as checks
from tracelink.cases import Cases

ROOT = pathlib.Path(__file__).resolve().parents[1]
WEB = ROOT / "web"
NODE = shutil.which("node")


@pytest.fixture(scope="module")
def cases():
    db = relate.connect(str(ROOT / "data" / "demo.rl"), read_only=True)
    try:
        cs = Cases(db, checks.run(db), {i: checks.load(i)[0] for i in checks.IDS})
        labels = {r["id"]: r["name"] for r in (dict(x) for x in db.execute(
            "MATCH (n) WHERE n:Taxpayer OR n:ForeignParty RETURN n.id AS id, n.label AS name"))}
        yield cs.cases, labels
    finally:
        db.close()


def test_a_firm_case_names_its_firm(cases):
    cs, labels = cases
    firms = [c for c in cs.values() if c["kind"] == "firm"]
    assert firms
    for c in firms:
        assert c["name"] == labels[c["ref"]], c["ref"]
    assert cs["NV-T-047"]["name"] == "Elm Minerals"
    assert "name" not in cs["NV-T-043+NV-T-044"]


def test_the_case_file_names_every_party_its_records_name(cases):
    cs, labels = cases
    n = cs["NV-T-061"]["names"]
    # The slug on the payment and the drawing's dot are one party: the store's label for that id.
    assert n["FP-corvidindustrial"] == labels["FP-corvidindustrial"] == "Corvid Industrial"
    assert n["FP-fairhaventextiles"] == "Fairhaven Textiles"
    for c in cs.values():
        for h in c["hits"]:
            for r in h["refs"]:
                for k, _, v in r["c"]:
                    if k in ("party", "paid to") and isinstance(v, str) and v in labels:
                        assert c["names"][v] == labels[v], (c["ref"], v)


@pytest.mark.skipif(not NODE, reason="needs node")
def test_why_linked_reads_a_foreign_party_by_its_name(cases):
    cs, _ = cases
    c = cs["NV-T-061"]
    out = subprocess.run([NODE, "--experimental-strip-types", "--no-warnings", str(WEB / "scripts" / "link-lines.mjs")],
                         input=json.dumps({"NV-T-061": {"hits": c["hits"], "names": c["names"]}}),
                         capture_output=True, text=True, timeout=60, check=True)
    text = [x["text"] for h in json.loads(out.stdout)["NV-T-061"] for x in h["lines"]]
    assert any(t.startswith("Corvid Industrial paid NV-T-061 ") for t in text), text
    assert any(t.startswith("NV-T-061 paid Fairhaven Textiles ") for t in text), text
    assert not any("FP-" in t for t in text), text


def test_r6_text_keeps_its_arrow_in_the_check_output(cases):
    cs, _ = cases
    r6 = [h for c in cs.values() for h in c["hits"] if h["id"] == "R6"]
    assert r6 and all(" -> " in h["detail"] for h in r6)
    src = (WEB / "src" / "components.tsx").read_text()
    assert 'split(" -> ")' in src and '<span className="sr-only"> to </span>' in src
