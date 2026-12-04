"""Step 4zq: the case page's task order. The brief comes right after "Why this case" (desktop: main column; phone:
before Next step), Next step nudges to the brief until one exists, a "Brief me" brief's checked "what to ask" lines
can go into the information request (never an Ask answer), and the links table under the drawing shows the fired
checks' links first, at most 8 rows until "Show all N links"."""

import json
import pathlib
import re
import subprocess
import sys
import threading
import urllib.parse
import urllib.request

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
WEB = ROOT / "web"
sys.path.insert(0, str(ROOT))
import server  # noqa: E402

NODE = "node"
HITS = [{"claim": "Two firms share a director.", "calc": "NV-P-047 directs NV-T-047 and NV-T-048."}]
ITEMS = ["The contracts between the firms", "Bank statements"]
ASK = {"question": "Who decides prices between the two firms?", "documents": ["Board minutes"], "refs": ["REG-1", "PAY-2"]}
ASK2 = {"question": "Why do the bank accounts match?", "documents": [], "refs": ["BANK-3"]}


def run_node(payload):
    out = subprocess.run([NODE, "--experimental-strip-types", "--no-warnings", str(WEB / "scripts" / "case-order.mjs")],
                         input=json.dumps(payload), capture_output=True, text=True, timeout=60, check=True)
    return json.loads(out.stdout)


def letter(brief=None, off=()):
    got = run_node({"letters": [{"ref": "NV-T-047", "hits": HITS, "items": ITEMS, "due": "1 January 2027",
                                 "brief": brief, "off": list(off)}]})
    return got["letters"][0]


def test_letter_without_a_brief_is_the_template():
    x = letter()
    assert x["asks"] == []
    b = x["body"]
    assert b.startswith("Norvale Revenue Office\nReference: NV-T-047\n")
    assert "1. NV-P-047 directs NV-T-047 and NV-T-048." in b and "Two firms share a director." not in b
    assert "Please send us the facts and documents listed below by 1 January 2027." in b
    assert "What to send:\n- The contracts between the firms\n- Bank statements\n\nIf the firms" in b
    assert "Please also answer" not in b


def test_brief_questions_go_in_ticked_and_drop_out_unticked():
    brief = {"question": None, "ask": [ASK, ASK2]}
    b = letter(brief)["body"]
    assert "Please also answer these questions:\n1. Who decides prices between the two firms?\n   Records concerned: REG-1, PAY-2\n   - Board minutes\n2. Why do the bank accounts match?" in b
    b = letter(brief, off=[0])["body"]
    assert "Who decides prices" not in b and "REG-1" not in b
    assert "1. Why do the bank accounts match?\n   Records concerned: BANK-3" in b
    b = letter(brief, off=[0, 1])["body"]
    assert b == letter()["body"]


def test_ask_answers_and_uncited_lines_never_enter_the_letter():
    x = letter({"question": "who else does its director run?", "ask": [ASK]})
    assert x["asks"] == [] and "Who decides prices" not in x["body"]
    x = letter({"question": None, "ask": [dict(ASK, refs=[])]})
    assert x["asks"] == []


def test_links_table_puts_the_checks_links_first_then_by_type():
    rows = [
        {"key": "a", "label": "Director", "records": ["R1"]},
        {"key": "b", "label": "Paid", "records": ["P1"]},
        {"key": "c", "label": "Director", "records": ["R2"]},
        {"key": "d", "label": "Paid", "records": ["P9"]},
        {"key": "e", "label": "Address", "records": ["A1"]},
    ]
    got = run_node({"tables": [{"rows": rows, "proof": ["P9", "A1"]}, {"rows": rows, "proof": []}]})
    assert got["cap"] == 8
    assert got["tables"][0] == ["d", "e", "a", "c", "b"]
    assert got["tables"][1] == ["a", "c", "b", "d", "e"]


@pytest.fixture(scope="module")
def site(tmp_path_factory):
    srv, world = server.serve(ROOT / "data" / "demo.rl", 0, quiet=True, cases_dir=tmp_path_factory.mktemp("cases"))
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()


def get(base, path):
    with urllib.request.urlopen(base + path) as r:
        return json.loads(r.read())


def test_the_payment_circle_has_more_links_than_the_cap_and_its_proof_comes_first(site):
    key = "NV-T-055+NV-T-056+NV-T-057"
    case = get(site, f"/data/cases/{urllib.parse.quote(key)}.json")
    proof = sorted({r["rec"] for h in case["hits"] for r in h["refs"] if r.get("rec")})
    d = get(site, f"/api/case/{key.replace('+', '%2B')}/drawing")
    rows = [{"key": e["key"], "label": e["label"], "records": e["records"]} for e in d["edges"]]
    assert len(rows) > 8
    order = run_node({"tables": [{"rows": rows, "proof": proof}]})["tables"][0]
    used = [r["key"] for r in rows if set(r["records"]) & set(proof)]
    assert used and order[:len(used)] == [k for k in order if k in used]
    assert sorted(order) == sorted(r["key"] for r in rows)


def test_case_page_order_in_source():
    src = (WEB / "src" / "pages" / "CasePage.tsx").read_text()
    page = src[src.index('<div className="case-grid">'):src.index("/** A fired relationship check")]
    at = [page.index(x) for x in ("<CaseBand", 'className="case-brief"', "<BriefPanel", '<aside className="rail"',
                                  "<NextStep", 'className="stack case-main"', "<GroupDrawingPanel", "<RelationshipsPanel",
                                  "<GuessesCard", "<ExplanationsCard", "Checks that fired", "Checks with no flag", "<GraphSection")]
    assert at == sorted(at), at
    assert page.count("<BriefPanel") == 1
    css = (WEB / "src" / "styles.css").read_text()
    assert ".case-grid > .case-brief { grid-column: 1; grid-row: 2;" in css
    assert ".case-grid > .case-main { grid-column: 1; grid-row: 3; }" in css
    assert ".case-grid > .rail { grid-column: 2; grid-row: 1 / span 3; }" in css
    # The things the owner said must not change.
    assert "Read the case brief first" in src
    assert "No check or score closes a case; the officer decides." in src
    assert 'className="btn primary"' in src and "Draft information request" in src
    brief = (WEB / "src" / "pages" / "BriefPanel.tsx").read_text()
    assert "A draft · the officer decides" in brief          # 4zw (owner yes, 4 Dec): one badge for every brief
    assert not re.search(r"useEffect\(\(\) => \{[^}]*run\(\)", brief), "Brief me must not run on page load"


JUDGED = {"section": "ask", "index": 0, "rule": "judges", "title": "Judges the firm", "reason": "A check hit is a reason to look."}
HEDGE = {"section": "ask", "index": 1, "rule": "hedge", "title": "Hedges", "reason": "Say what the record shows."}


def test_a_question_that_judges_the_firm_never_enters_the_letter():
    """4zs part 3: the letter leaves the office and stays neutral. A brief question the writing check in Relate marked
    "judges" is shown but cannot go in; a question with another mark goes in, and the officer sees the mark."""
    brief = {"question": None, "ask": [dict(ASK, question="Why did the firm conceal its owner?"), ASK2],
             "trace": {"writing": {"hits": [JUDGED, HEDGE]}}}
    x = letter(brief)
    assert x["asks"] == ["Why did the firm conceal its owner?", ASK2["question"]]
    assert x["blocked"] == ["Why did the firm conceal its owner?"]
    assert "conceal" not in x["body"] and "1. Why do the bank accounts match?" in x["body"]
    x = letter(brief, off=[1])
    assert x["body"] == letter()["body"]
