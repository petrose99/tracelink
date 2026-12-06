"""Step 4zs: the writing rules are data in Relate, not Python. Each rule is a (:WritingRule) node in the case copy,
each text a run delivered is an (:AgentText) its deliver step WROTE, and one Cypher query links a text to every rule
it breaks with BREAKS. Hits are marked, never blocking or rewriting; the office store is never written. Model mocked."""

import json
import re
import pathlib
import sys
import threading
import urllib.request

import pytest
import relate

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import server  # noqa: E402
from agent import ask as K  # noqa: E402
from agent import brief as B  # noqa: E402
from agent import explain as EX  # noqa: E402
from agent import propose as PR  # noqa: E402
from agent import style as S  # noqa: E402
from agent import trace as T  # noqa: E402
from world.generate import build, write  # noqa: E402

TIN = "NV-T-047"

# one line that breaks each rule, and one plain line that breaks none
BAD = {
    "judges": "The records point to a VAT scheme between the two firms.",
    "importance": "This payment is crucial to the case.",
    "hedge": "It appears the firm paid its director's company.",
    "vague-amount": "The firm paid substantial sums abroad.",
    "certainty": "The firm clearly underdeclared its imports.",
    "plain-verbs": "The account serves as a channel for payments.",
    "closing-summary": "Overall, the firm paid 120,000 XTS to Rosa Lima.",
}
PLAIN = "Elm Minerals (NV-T-047) paid 120,000 XTS to Rosa Lima (NV-P-003) on 2025-06-10 (PAY-0042)."


@pytest.fixture(autouse=True)
def no_key(monkeypatch):
    monkeypatch.setattr(B, "load_env", lambda *a, **k: None)
    for k in ("LLM_API_KEY", "LLM_BASE_URL", "LLM_MODEL", "LLM_FALLBACK_MODELS"):
        monkeypatch.delenv(k, raising=False)


def model(monkeypatch, *answers):
    monkeypatch.setattr(B, "config", lambda: {"key": "k", "base": "b", "model": "m", "queue": [], "tried": []})
    it = iter(answers)
    monkeypatch.setattr(B, "chat", lambda messages, cfg, tools=None: {"role": "assistant", "content": next(it)})


def checked(lines):
    _v, hits = S.check_alone([{"section": "findings", "index": i, "body": t} for i, t in enumerate(lines)])
    return hits


def test_the_rules_file_is_our_own_short_list():
    rs = S.rules()
    assert rs["version"] == 1 and len(rs["rules"]) == len(BAD)
    for r in rs["rules"]:
        assert set(r) == {"key", "title", "pattern", "reason"} and r["pattern"].startswith("(?is)")


def test_each_rule_catches_its_line_and_a_plain_line_breaks_none():
    hits = checked([*BAD.values(), PLAIN])
    by = {}
    for h in hits:
        by.setdefault(h["index"], set()).add(h["rule"])
    for i, key in enumerate(BAD):
        assert key in by.get(i, set()), (key, by.get(i))
    assert len(BAD) not in by                      # the plain line
    # a rule word inside a longer word is not a hit
    assert checked(["Paid on 2025-06-10 to Overallton Farms; the payment is recorded.",
                    "Overall turnover fell 12% from 2024 to 2025 while imports rose 40%.",
                    "The critical date is 30 June 2025, when the second payment was made."]) == []


def test_the_prompts_share_one_writing_block():
    for prompt in (B.DRAFT_SYSTEM, B.FIX_SYSTEM, K.ANSWER_SYSTEM, EX.SYSTEM, PR.SYSTEM):
        assert S.PROMPT in prompt


def test_texts_are_what_the_officer_sees_in_order():
    out = {"summary": "S.", "findings": [{"text": "F0", "refs": []}, {"text": "F1", "refs": []}],
           "may_say": [{"text": "M0", "refs": []}], "ask": [{"question": "Q0?", "documents": ["D"], "refs": []}]}
    assert S.texts(out) == [{"section": "summary", "index": 0, "body": "S."},
                            {"section": "findings", "index": 0, "body": "F0"},
                            {"section": "findings", "index": 1, "body": "F1"},
                            {"section": "may_say", "index": 0, "body": "M0"},
                            {"section": "ask", "index": 0, "body": "Q0?\nD"}]


def run_with(texts, rid="run-x"):
    return {"id": rid, "started": "2026-12-03T10:00:00Z", "model": "m", "outcome": "passed", "ms": 5,
            "steps": [{"step": "gather", "ms": 1, "inputKeys": [], "summary": "g", "read": []},
                      {"step": "deliver", "ms": 1, "inputKeys": [], "summary": "d", "read": []}],
            "texts": texts}


def test_a_kept_run_links_its_texts_to_the_rules_and_a_rewrite_gives_the_same_hits(tmp_path):
    db = relate.connect(str(tmp_path / "c.rl"))
    proc = T.R.load("brief")
    texts = [{"section": "summary", "index": 0, "body": BAD["certainty"]},
             {"section": "findings", "index": 0, "body": PLAIN},
             {"section": "findings", "index": 1, "body": BAD["hedge"]}]
    T.write_run(db, proc, run_with(texts), case=TIN)
    first = S.hits(db, "run-x")
    assert {(h["section"], h["index"], h["rule"]) for h in first} == {("summary", 0, "certainty"),
                                                                      ("findings", 1, "hedge")}
    # the texts hang off the deliver step, and the rules are in the copy
    got = list(db.execute("MATCH (x:StepRun)-[:WROTE]->(t:AgentText) RETURN DISTINCT x.step AS s, count(t) AS n"))
    assert [(g["s"], g["n"]) for g in got] == [("deliver", 3)]
    assert list(db.execute("MATCH (w:WritingRule) RETURN count(w) AS n"))[0]["n"] == len(BAD)
    # "Get changes" reads the runs back and writes them into a new copy: the same hits come back
    runs = T.read_runs(db)
    assert sorted(runs[0]["texts"], key=lambda t: (t["section"], t["index"])) == \
        sorted(texts, key=lambda t: (t["section"], t["index"]))
    db.close()
    db2 = relate.connect(str(tmp_path / "d.rl"))
    for r in runs:
        T.write_run(db2, T.R.load(r["procedure"]), r, case=TIN)
    assert S.hits(db2, "run-x") == first
    # writing the run's rules again adds no second rule node
    S.write_rules(db2)
    assert list(db2.execute("MATCH (w:WritingRule) RETURN count(w) AS n"))[0]["n"] == len(BAD)
    # the judge's query: which rules the agent breaks most, in which procedure and step
    most = S.most(db2)
    assert {(m["rule"], m["procedure"], m["step"], m["section"], m["texts"]) for m in most} == \
        {("certainty", "brief", "deliver", "summary", 1), ("hedge", "brief", "deliver", "findings", 1)}
    db2.close()


@pytest.fixture(scope="module")
def site(tmp_path_factory):
    d = tmp_path_factory.mktemp("writing")
    write(build(7), d / "w.rl").close()
    srv, world = server.serve(d / "w.rl", 0, quiet=True, office_uri="off", cases_dir=d / "cases")
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}", world, d
    srv.shutdown()


def post(base, path, body=None):
    req = urllib.request.Request(base + path, data=json.dumps(body or {}).encode(), method="POST",
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req) as r:
        return json.loads(r.read())


def a_payment(world):
    return world.pool.submit(lambda: list(world.db.execute(
        "MATCH (:Taxpayer {id: $t})-[:HOLDS]->(:BankAccount)<-[:PAID_FROM|PAID_TO]-(p:Payment) "
        "RETURN p.id AS id ORDER BY id LIMIT 1", {"t": TIN}))[0]["id"]).result()


def test_brief_me_marks_the_lines_that_break_a_rule_and_keeps_them(site, monkeypatch):
    base, world, _ = site
    world.forget_briefs()
    pid = a_payment(world)
    model(monkeypatch, json.dumps({
        "summary": "The firm's bank shows a payment.", "raises_question": True,
        "findings": [{"text": "It appears this payment is crucial.", "refs": [pid]},
                     {"text": "The firm's bank shows this payment.", "refs": [pid]}],
        "may_say": [], "ask": []}))
    b = post(base, f"/api/case/{TIN}/brief")
    assert b["mode"] == "agent" and len(b["findings"]) == 2          # marked, not removed or rewritten
    assert b["findings"][0]["text"] == "It appears this payment is crucial."
    w = b["trace"]["writing"]
    assert w["version"] == 1 and w["rules"] == len(BAD) and w["texts"] == 3 and "=~" in w["query"]
    assert {(h["section"], h["index"], h["rule"]) for h in w["hits"]} == {("findings", 0, "hedge"),
                                                                          ("findings", 0, "importance")}
    assert all(h["reason"] for h in w["hits"])
    # in the case copy, linked to this run's deliver step; never in the office store
    n = world.copies.run(TIN, lambda db: list(db.execute(
        "MATCH (x:StepRun {step: 'deliver', run: $r})-[:WROTE]->(t:AgentText)-[:BREAKS]->(w:WritingRule) "
        "RETURN count(*) AS n", {"r": b["run"]["id"]}))[0]["n"])
    assert n == 2
    assert world.pool.submit(lambda: list(world.db.execute(
        "MATCH (n) WHERE n:AgentText OR n:WritingRule RETURN count(n) AS n"))[0]["n"]).result() == 0
    # Get changes makes the copy again: the runs, texts and the same hits come back
    world.copies.refresh(TIN)
    again = world.copies.run(TIN, lambda db: S.hits(db, b["run"]["id"]))
    assert {(h["index"], h["rule"]) for h in again} == {(0, "hedge"), (0, "importance")}


def test_ask_answers_are_checked_too(site, monkeypatch):
    base, world, _ = site
    pid = a_payment(world)
    model(monkeypatch,
          json.dumps({"calls": [{"tool": "payments_between", "args": {"a": TIN, "b": "NV-T-001"}}]}),
          json.dumps({"summary": {"text": "Overall, nothing.", "refs": [], "facts": []}, "lines": [], "missing": ""}))
    b = post(base, f"/api/case/{TIN}/brief", {"question": "do these firms pay each other?"})
    assert b["trace"]["kept"] and "writing" in b["trace"]
    assert pid  # the case has payments; the answer may or may not keep lines, the check still ran
    assert b["trace"]["writing"]["texts"] == len(S.texts(b))


def test_the_letter_breaks_no_writing_rule_and_accuses_no_one(site, monkeypatch):
    """4zs part 3, 4zv letter stage: the information request as built from each flagged demo firm's offline brief (its
    own sentences, the brief's questions and lawful reasons), checked by the same Cypher query in Relate: no rule
    broken, no "suspected"."""
    import subprocess
    import urllib.request
    from agent import brief as B
    monkeypatch.setattr(B, "config", lambda: None)          # offline: no model calls
    base, world, _d = site
    firms = sorted({m for h in world.cases.hits for m in h["members"] if m.startswith("NV-T-")})[:12]
    assert firms
    letters = []
    for f in firms:
        case = json.loads(urllib.request.urlopen(f"{base}/data/cases/{f}.json").read())
        if not case["hits"]:
            continue
        letters.append({"ref": f, "firm": f, "hits": case["hits"], "brief": post(base, f"/api/case/{f}/brief", {})})
    out = subprocess.run(["node", "--experimental-strip-types", "--no-warnings", str(ROOT / "web" / "scripts" / "case-order.mjs")],
                         input=json.dumps({"letters": letters}), capture_output=True, text=True, timeout=60, check=True)
    texts = [x["text"] for x in json.loads(out.stdout)["letters"]]
    assert len(texts) >= 5 and all(texts)
    lines = sorted({x for t in texts for x in t.split("\n") if x.strip()})
    assert checked(lines) == []
    assert all("suspect" not in t.lower() for t in texts)
    ids = [m.group(0) for t in texts for m in re.finditer(r".{0,40}(?:NV-[A-Z]-\d|PAY-\d|CUS-\d|RET-\d).{0,20}", t.split("\n", 2)[2])]
    assert ids == []                                                                    # no office ids


def test_the_request_text_leaves_out_a_question_that_judges_the_firm():
    from agent import request as Q
    b = {"ask": [{"question": "Why did you evade tax?", "documents": [], "refs": ["PAY-1"]},
                 {"question": "What did the payments buy?", "documents": ["the invoices"], "refs": ["PAY-2"]}]}
    hits = checked([a["question"] for a in b["ask"]])
    b["trace"] = {"writing": {"hits": [dict(h, section="ask") for h in hits]}}
    t = Q.request_text(b, "Elm Minerals", "NV-T-047")
    assert "evade" not in t and "1. What did the payments buy?" in t
    assert checked(t.split("\n")) == []
