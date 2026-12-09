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
FIRM = "NV-T-047"
PAY = {"kind": "Payment", "values": {"amount": 55071.36, "currency": "XTS", "valueDate": "2025-02-01"},
       "link": {"type": "PAID", "from": FIRM, "fromName": "Elm Minerals", "to": "NV-T-048", "toName": "Zephyr Pharma"}}
REG = {"kind": "Register row", "values": {"validFrom": "2012-02-17"},
       "link": {"type": "DIRECTS", "from": "NV-P-047", "fromName": "Rosa Lima", "to": FIRM, "toName": "Elm Minerals"}}
OTHER = {"kind": "Return", "values": {"filedAt": "2026-01-15", "period": 202512, "tax": "WHT"}}
RECORDS = {"PAY-2": PAY, "REG-1": REG, "RET-9": OTHER}
HITS = [{"id": "R4", "refs": [{"f": "w", "s": "Withholding tax return", "r": None, "p": "2025-12",
                               "c": [["party", None, "NV-T-048"]], "rec": "RET-9"}]}]
ASK = {"question": "Who decides prices between you and Zephyr Pharma (NV-T-048)?", "documents": ["Board minutes"],
       "refs": ["REG-1", "PAY-2"]}
ASK2 = {"question": "Why do the bank accounts match?", "documents": [], "refs": ["RET-9"]}
MAY = [{"text": "The payments were for ordinary goods at market prices. If so, invoices would match the payments.",
        "refs": ["PAY-2"]}]


def run_node(payload):
    out = subprocess.run([NODE, "--experimental-strip-types", "--no-warnings", str(WEB / "scripts" / "case-order.mjs")],
                         input=json.dumps(payload), capture_output=True, text=True, timeout=60, check=True)
    return json.loads(out.stdout)


def brief(ask, **kw):
    return {"question": None, "name": "Elm Minerals", "ask": ask, "may_say": MAY, "records": RECORDS, **kw}


def letter(b=None, off=(), guesses=(), edit=None):
    got = run_node({"letters": [{"ref": FIRM, "firm": FIRM, "hits": HITS, "brief": b, "off": list(off),
                                 "guesses": list(guesses), "edit": edit}]})
    return got["letters"][0]


def test_no_brief_no_letter():
    x = letter()
    assert x["text"] is None and x["asks"] == []
    first = x["checks"][0]
    assert first["ok"] is False and "Brief me" in first["fails"][0]


def test_the_letter_has_six_headed_parts_and_names_records_in_the_firms_terms():
    t = letter(brief([ASK]))["text"]
    heads = ["Why we are writing", "What we would like to know", "What to send", "If there is a lawful reason",
             "Please answer by", "What happens next"]
    at = [t.split("\n").index(h) for h in heads]
    assert at == sorted(at)
    assert t.startswith("Norvale Revenue Office\nReference: NV-T-047\n") and "Dear Elm Minerals," in t
    assert "1. Who decides prices between you and Zephyr Pharma?\n" in t           # no office ids in the letter
    assert "   1 February 2025, to Zephyr Pharma, 55,071.36 XTS" in t
    assert "   Company register: Rosa Lima, director of Elm Minerals, since 17 February 2012" in t
    assert "PAY-2" not in t and "REG-1" not in t and "NV-T-048" not in t
    assert "Your bank account shows one payment between Elm Minerals and Zephyr Pharma in 2025, 55,071.36 XTS in all." in t
    assert "A director in common can make two firms related parties." in t
    assert "- If the payments were for ordinary goods at market prices, invoices would match the payments." in t
    assert "Please answer by\n{28 days after it is sent}\n" in t
    assert "we will decide on the records we already hold" in t


def test_brief_questions_go_in_ticked_and_drop_out_unticked():
    b = brief([ASK, dict(ASK2, refs=["PAY-2"])])
    t = letter(b)["text"]
    assert "1. Who decides prices" in t and "2. Why do the bank accounts match?" in t
    t = letter(b, off=[0])["text"]
    assert "Who decides prices" not in t and "1. Why do the bank accounts match?" in t
    x = letter(b, off=[0, 1])
    assert "What we would like to know\n\n" in x["text"]
    assert [c["ok"] for c in x["checks"]] == [True, False, True, False]


def test_ask_answers_and_uncited_lines_never_enter_the_letter():
    x = letter({**brief([ASK]), "question": "who else does its director run?"})
    assert x["asks"] == [] and "Who decides prices" not in x["text"]
    x = letter(brief([dict(ASK, refs=[])]))
    assert x["asks"] == []


def test_the_four_checks_pass_on_a_clean_letter():
    x = letter(brief([ASK]))
    assert [c["key"] for c in x["checks"]] == ["brief", "records", "guesses", "parts"]
    assert all(c["ok"] for c in x["checks"]), x["checks"]


def test_a_question_citing_another_firms_return_fails_check_two():
    x = letter(brief([ASK2]))
    c = x["checks"][1]
    assert c["ok"] is False and c["fails"] == [
        "Question 1 cites a record that belongs to Zephyr Pharma: WHT return for December 2025, filed 15 January 2026. "
        "Cite this firm's own record or the company register."]
    assert "RET-9" not in x["text"]


def test_another_firms_record_is_named_by_the_briefs_own_words():
    b = {**brief([dict(ASK2, question="Do you share an owner with Kite Motors (NV-T-048)?")]),
         "records": {"REG-1": REG, "RET-9": OTHER}}         # no record carries NV-T-048's name
    c = letter(b)["checks"][1]
    assert c["fails"][0].startswith("Question 1 cites a record that belongs to Kite Motors: ")


def test_a_line_on_an_unjudged_or_ruled_out_suggestion_fails_check_three():
    g = {"guessId": "G-1", "status": "proposed", "says": "Elm Minerals and Zephyr Pharma may be one business"}
    b = brief([dict(ASK, refs=["REG-1", "G-1"])])
    c = letter(b, guesses=[g])["checks"][2]
    assert c["ok"] is False and "rests on a possible link nobody has judged" in c["fails"][0]
    c = letter(b, guesses=[dict(g, status="rejected", decidedAt="2026-12-04T10:00:00Z")])["checks"][2]
    assert c["ok"] is False and "ruled out on 4 December 2026" in c["fails"][0]
    assert letter(b, guesses=[dict(g, status="accepted")])["checks"][2]["ok"] is True


def test_an_emptied_part_fails_check_four_and_a_changed_office_fails_check_one():
    x = letter(brief([ASK]), edit={"lawful": "  "})
    assert x["checks"][3]["fails"] == ['The letter has no "If there is a lawful reason" part, or it is empty. '
                                       'Put the heading back with its text.']
    x = letter(brief([ASK], officeChanges={"count": 2, "sealed": False}))
    assert x["checks"][0]["ok"] is False and x["checks"][0]["fails"][0].startswith("2 records changed in the office")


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
    slots = src[src.index("const brief = ("):src.index('<div className="case-grid">')]
    at = [slots.index(x) for x in ('className="case-brief"', "<BriefPanel", '<aside className="rail"', "<ClosedLine",
                                   "<HandOver", "<FirstLook", "<NextStep", "<BriefMap", "<CaseCopyCard")]
    assert at == sorted(at), at
    page = src[src.index('<div className="case-grid">'):src.index("/** A fired relationship check")]
    at = [page.index(x) for x in ("<CaseBand", "{prep ?", 'className="stack case-main"', "<GroupDrawingPanel", "<RelationshipsPanel",
                                  "{!prep && !inPart(\"decide\") && <GuessesCard", "<ExplanationsCard", "Checks that fired", "Checks with no flag", "<GraphSection")]
    assert at == sorted(at), at
    # Without parts (and on a sealed case) the brief comes before the rail, as 4zq set; pd1 §7: in Decide the rail
    # (the first question, Next step) comes first on phones, and Prepare puts the suggestions in the brief's place.
    assert "{prep ? <div className=\"case-brief case-sugg\">" in page and ": dec ? rail : brief}" in page
    assert "{prep || dec ? (dec ? brief : rail) : rail}" in page
    assert src.count("<BriefPanel") == 1
    css = (WEB / "src" / "styles.css").read_text()
    assert ".case-grid > .case-brief { grid-column: 1; grid-row: 2;" in css
    assert ".case-grid > .case-main { grid-column: 1; grid-row: 3; }" in css
    assert ".case-grid > .rail { grid-column: 2; grid-row: 1 / span 3; }" in css
    # The things the owner said must not change.
    assert "Read the case brief first" in src
    assert "No check or score closes a case; the officer decides." in src
    letter = (WEB / "src" / "pages" / "LetterStage.tsx").read_text()
    assert 'className="btn primary"' in letter and "Draft information request" in letter
    brief = (WEB / "src" / "pages" / "BriefPanel.tsx").read_text()
    assert "A draft · the officer decides" in brief          # 4zw (owner yes, 4 Dec): one badge for every brief
    assert not re.search(r"useEffect\(\(\) => \{[^}]*run\(\)", brief), "Brief me must not run on page load"


JUDGED = {"section": "ask", "index": 0, "rule": "judges", "title": "Judges the firm", "reason": "A check hit is a reason to look."}
HEDGE = {"section": "ask", "index": 1, "rule": "hedge", "title": "Hedges", "reason": "Say what the record shows."}


def test_a_question_that_judges_the_firm_never_enters_the_letter():
    """4zs part 3: the letter leaves the office and stays neutral. A brief question the writing check in Relate marked
    "judges" is shown but cannot go in; a question with another mark goes in, and the officer sees the mark."""
    b = {**brief([dict(ASK, question="Why did the firm conceal its owner?"), dict(ASK2, refs=["PAY-2"])]),
         "trace": {"writing": {"hits": [JUDGED, HEDGE]}}}
    x = letter(b)
    assert x["asks"] == ["Why did the firm conceal its owner?", ASK2["question"]]
    assert x["blocked"] == ["Why did the firm conceal its owner?"]
    assert "conceal" not in x["text"] and "1. Why do the bank accounts match?" in x["text"]
    x = letter(b, off=[1])
    assert "What we would like to know\n\n" in x["text"]          # nothing ticked that may go in
