"""How the agent writes (step 4zs): one rule block for every prompt, and the same rules as data in Relate.

PROMPT is the short writing block that Brief me, Ask, the explanations and the proposals all add to their prompts.
The rules in agent/writing_rules.json are checked after a run, in Relate, not in Python: each rule is a
(:WritingRule {id, key, version, title, pattern, reason}) node in the case copy, each text the run delivered is an
(:AgentText {id, run, section, index, body, rulesVersion}) node that its deliver step WROTE, and one Cypher query
(agent/procedures/writing-check.cypher) links a text to every rule it breaks with (:AgentText)-[:BREAKS]->(:WritingRule).
The hits are marked for the officer; they never block or rewrite a line. Cypher sees surface wording only: whether a
line is specific and cites the right records stays with this prompt and the facts check (agent/facts.py).
"""

import json
import pathlib

HERE = pathlib.Path(__file__).resolve().parent
RULES_FILE = HERE / "writing_rules.json"
SECTIONS = ("summary", "findings", "may_say", "ask")

PROMPT = """Writing:
- Say what the records show and cite them: amounts in XTS, dates, record ids. Specific over general.
- No claims that something is important, striking or a concern: give the record that shows it.
- No hedging and no unnamed sources ("it appears", "reports suggest"). If a record does not show it, leave it out.
- Plain verbs: is, has, paid, declared. Short lines.
- No closing summary that repeats the lines above.
- A check hit is a reason to look, not proof. Never call the firm's conduct fraud, evasion or a scheme."""


def rules():
    """{version, rules: [{key, title, pattern, reason}]} from agent/writing_rules.json."""
    d = json.loads(RULES_FILE.read_text())
    return {"version": d["version"], "rules": d["rules"]}


def query(name):
    text = (HERE / "procedures" / f"{name}.cypher").read_text()
    return "\n".join(ln for ln in text.splitlines() if not ln.lstrip().startswith("//")).strip()


def texts(out):
    """The texts a run delivered to the officer, in a fixed order: [{section, index, body}]. An ask line's question
    and documents are one text."""
    got = []
    s = str((out or {}).get("summary") or "").strip()
    if s:
        got.append({"section": "summary", "index": 0, "body": s})
    for sec in SECTIONS[1:]:
        for i, x in enumerate((out or {}).get(sec) or []):
            if not isinstance(x, dict):
                continue
            body = str(x.get("question") or x.get("text") or "")
            docs = [str(d) for d in x.get("documents") or []]
            body = "\n".join([body, *docs]).strip()
            if body:
                got.append({"section": sec, "index": i, "body": body})
    return got


# The two writes, shared with the browser (checks.json `writing`, web/src/relate/writing.ts)
WRITE_RULES = ("UNWIND $rules AS r MERGE (w:WritingRule {id: 'writing-rule:' + r.key + '@' + toString($v)}) "
               "SET w.key = r.key, w.version = $v, w.title = r.title, w.pattern = r.pattern, w.reason = r.reason")
WRITE_TEXTS = ("MATCH (x:StepRun {id: $step}) UNWIND $rows AS t "
               "CREATE (x)-[:WROTE]->(:AgentText {id: t.id, run: $run, section: t.section, index: t.index, "
               "body: t.body, rulesVersion: $v})")


def write_rules(db, rs=None):
    """The rules as nodes (MERGE on id: writing them again changes nothing)."""
    rs = rs or rules()
    db.execute(WRITE_RULES, {"rules": rs["rules"], "v": rs["version"]})
    return rs["version"]


def write_texts(db, run_id, step_id, items, version):
    """Each delivered text as an (:AgentText) node that the run's deliver step WROTE."""
    if not items:
        return
    rows = [{**t, "id": f"{run_id}/text/{t['section']}/{t['index']}"} for t in items]
    db.execute(WRITE_TEXTS, {"step": step_id, "rows": rows, "run": run_id, "v": version})


def check(db, run_id, version):
    """Run the writing check on one run's texts in Relate: makes the BREAKS links, returns the hits."""
    return [dict(r) for r in db.execute(query("writing-check"), {"run": run_id, "version": version})]


def hits(db, run_id):
    """The BREAKS links one run's texts already have (read only)."""
    return [dict(r) for r in db.execute(
        "MATCH (t:AgentText {run: $run})-[:BREAKS]->(r:WritingRule) "
        "RETURN t.id AS text, t.section AS section, t.index AS index, r.key AS rule, r.title AS title, "
        "r.reason AS reason ORDER BY section, index, rule", {"run": run_id})]


def summary(found, version, n_texts):
    """What the page shows: {version, rules, texts, hits, query}."""
    return {"version": version, "rules": len(rules()["rules"]), "texts": n_texts, "hits": found,
            "query": (HERE / "procedures" / "writing-check.cypher").read_text().strip(),
            "most": (HERE / "procedures" / "writing-most.cypher").read_text().strip()}


def most(db):
    return [dict(r) for r in db.execute(query("writing-most"))]


def check_alone(items):
    """The same check on a throwaway in-memory Relate graph, for a run that could not be kept (a sealed copy)."""
    import relate
    db = relate.connect(":memory:")
    try:
        db.execute("CREATE (:StepRun {id: 'alone/0', step: 'deliver'})")
        v = write_rules(db)
        write_texts(db, "alone", "alone/0", items, v)
        return v, check(db, "alone", v)
    finally:
        db.close()


def conf():
    """What the static site's worker needs to run the same check in the browser's Relate (checks.json `writing`)."""
    rs = rules()
    return {**rs, "writeRules": WRITE_RULES, "writeTexts": WRITE_TEXTS, "check": query("writing-check"),
            "shown": summary([], rs["version"], 0)}
