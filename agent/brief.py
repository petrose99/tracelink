"""The case agent: briefs an officer on one taxpayer, or answers a question, from the Relate graph only.

With LLM_API_KEY set, a language model drives the read-only graph tools (any OpenAI-compatible endpoint:
LLM_BASE_URL, LLM_MODEL). Without a key it writes the same kind of briefing offline from the nine checks.
The brief has three parts: what our records show (findings), what the firm may say (lawful explanations, labelled as
possibilities) and what to ask the firm (questions and documents for an information request). Every line in every
part cites record ids, and every id is looked up in the graph before it is shown: a line that cites no record, or any
record that is not in Relate, is dropped with the reason, not shown.

    python -m agent.brief NV-T-047
    python -m agent.brief NV-T-047 --ask "Do Elm Minerals and Zephyr Pharma pay each other?"
"""

import argparse
import json
import os
import pathlib
import sys
import time
import urllib.error
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from agent.graph import TOOLS, Graph, call  # noqa: E402
from agent.facts import FACTS, check_lines, demonstration  # noqa: E402
from checks.findings import text as cypher_text  # noqa: E402
from agent.request import parts  # noqa: E402
from agent import runtime as R  # noqa: E402
from agent import style as S  # noqa: E402

MAX_TURNS = 14
CHAT_TIMEOUT_S = 60
RUN_S = int(os.environ.get("LLM_RUN_SECONDS") or 120)  # one agent run's model calls end by then (step 4zm)
RETRY = {408, 429, 500, 502, 503, 504}     # busy or down: try the next model
GOOGLE_FALLBACK = "gemini-3.5-flash-lite"
REST_S = int(os.environ.get("LLM_REST_SECONDS") or 600)    # a model that was busy is skipped this long (step 4zm)
RESTING = {}        # model -> time.monotonic() until which runs start on the next model in the list

SYSTEM = """You are a case agent at the Norvale Revenue Office. You help a tax officer understand one taxpayer
by reading a graph of records: the company register, bank payments, customs declarations, invoices, tax
returns and the tax ledger. All data is in a Relate graph database you can only read, through the tools.

Rules:
- Use only what the tools return. Never guess a number, a name or a link.
- Start with `taxpayer` and `run_checks` for the taxpayer, then follow the connections that matter
  (`money`, `record`, or your own read-only `cypher`).
- Given a name and no id, use `find_name`: it finds the taxpayer however customs or a bank spelt it, and says
  which record ties each spelling to it. Two register entries with one name are two parties.
- In Cypher, every node's id is the `id` property, e.g. MATCH (t:Taxpayer {id: 'NV-T-012'}); `label` is its name.
- A check hit is a reason to look, not proof of wrongdoing. Say what a lawful explanation could be.
- Every finding must cite the ids of the records it rests on (payment, declaration, return, invoice,
  ledger ids, or register rows like company-register:...). Cite only ids a tool returned.
- Plain words for a busy officer. Amounts in XTS, rounded.
- Each line also lists its `facts` in structured form, so they can be checked against the records it cites:
  {"kind": "amount", "xts": 278721} (a single record's amount, or the total of the cited records),
  {"kind": "date", "date": "2025-06-10"}, {"kind": "paid", "from": "<payer id>", "to": "<payee id>"},
  {"kind": "directs" or "owns", "who": "<person or party id>", "firm": "<taxpayer id>"},
  {"kind": "count", "n": 6, "of": "payments"}. A line whose facts do not match its records is removed.

When you are done, reply with JSON only, no prose around it. Three parts, and every line cites records:
{"summary": "one or two sentences, no amounts and no record ids: who is linked to whom, by what, and that it is a question, not a finding",
 "raises_question": true or false,
 "findings": [{"text": "what our records show, in plain words", "refs": ["id", "..."], "facts": [{"kind": "..."}]}],
 "may_say": [{"text": "a lawful explanation the firm could give, and which record would bear it out", "refs": ["id"],
              "facts": []}],
 "ask": [{"question": "a question to put to the firm", "documents": ["a document to request"], "refs": ["id"],
          "facts": []}]}
`may_say` lines are possibilities, not findings. `ask` lines go into an information request to the firm, so each one
names the records it is about. `raises_question` is true only when the records leave something the firm must
explain (a link it did not declare, money that does not add up); false when every link is declared or ordinary
trade, and then `ask` may be empty. A line citing a record a tool did not return is removed before the officer sees it."""


def tool_specs():
    specs = []
    for name, (desc, args) in TOOLS.items():
        props = {k: ({"type": "object"} if k == "params" else {"type": "string"}) | {"description": v}
                 for k, v in args.items()}
        req = [k for k in args if k not in ("params",) and not (name == "run_checks")]
        specs.append({"type": "function", "function": {"name": name, "description": desc,
                      "parameters": {"type": "object", "properties": props, "required": req}}})
    return specs


def chat(messages, cfg, tools=None):
    tools = tool_specs() if tools is None else tools     # [] = a plain answer, no tools offered
    body = json.dumps({"model": cfg["model"], "messages": messages, "temperature": 0.1}
                      | ({"tools": tools} if tools else {})).encode()
    req = urllib.request.Request(cfg["base"].rstrip("/") + "/chat/completions", data=body, method="POST",
                                 headers={"Content-Type": "application/json", "Authorization": f"Bearer {cfg['key']}"})
    with urllib.request.urlopen(req, timeout=min(CHAT_TIMEOUT_S, left(cfg))) as r:
        body = json.loads(r.read())
    cfg["_usage"] = body.get("usage") or {}         # tokens, when the endpoint says (OpenAI-compatible ones do)
    return body["choices"][0]["message"]


def left(cfg):
    """Seconds this run may still wait for a model (cfg['deadline'] is set by config(); none: no limit)."""
    d = cfg.get("deadline")
    return CHAT_TIMEOUT_S if d is None else max(0.0, d - time.monotonic())


def usage(cfg):
    """What this run cost: model calls (answered and failed), tokens in and out, seconds spent waiting for models, and
    how long after the run began the first answer came. Kept in the run trace and results/ (step 4zm)."""
    log = (cfg or {}).get("log") or []
    ok = [c for c in log if c["ok"]]
    return {"calls": len(log), "answered": len(ok), "failed": len(log) - len(ok),
            "tokensIn": sum(c["in"] for c in log), "tokensOut": sum(c["out"] for c in log),
            "modelSeconds": round(sum(c["ms"] for c in log) / 1000, 1),
            "firstAnswerSeconds": round(ok[0]["at"] / 1000, 1) if ok else None,
            "models": sorted({c["model"] for c in ok})}


class ModelDown(Exception):
    """No model in the list answered."""


def busy(e):
    """A short reason when the model was busy or unreachable (worth trying the next one); None for any other error."""
    if isinstance(e, urllib.error.HTTPError):
        return f"HTTP {e.code}" if e.code in RETRY else None
    if isinstance(e, (urllib.error.URLError, TimeoutError, ConnectionError)):
        return "no answer"
    return None


def ask_model(messages, cfg, tools=None):
    """One chat turn. A busy or unreachable model hands over to the next in cfg['queue'] for the rest of the run;
    cfg['model'] always names the one that answered last, and cfg['tried'] lists the ones that did not."""
    log = cfg.setdefault("log", [])
    t_run = cfg.setdefault("t0", time.monotonic())
    while True:
        if left(cfg) < 3:
            raise ModelDown(f"no answer within the run's {RUN_S} s")
        t0 = time.monotonic()
        cfg["_usage"] = {}
        entry = {"model": cfg["model"], "ok": False, "in": 0, "out": 0}
        try:
            msg = chat(messages, cfg, tools) if tools is not None else chat(messages, cfg)
            u = cfg.get("_usage") or {}
            entry.update(ok=True, **{"in": int(u.get("prompt_tokens") or 0), "out": int(u.get("completion_tokens") or 0)})
            return msg
        except Exception as e:      # noqa: BLE001 - sorted by busy(): retry, or give up on this run
            entry["error"] = type(e).__name__
            why = busy(e)
            if why is None:
                raise
            cfg.setdefault("tried", []).append({"model": cfg["model"], "error": why})
            if cfg.get("queue"):    # the next runs start on the backup for a while, not on a model that just failed
                RESTING[cfg["model"]] = time.monotonic() + REST_S
            if not cfg.get("queue"):
                raise ModelDown(", ".join(f"{t['model']}: {t['error']}" for t in cfg["tried"])) from e
            cfg["model"] = cfg["queue"].pop(0)
        finally:
            now = time.monotonic()
            log.append({**entry, "ms": round((now - t0) * 1000), "at": round((now - t_run) * 1000)})


def load_env(path=ROOT / ".env"):
    """KEY=value lines from .env (git-ignored) fill in anything the environment does not already set."""
    if path.exists():
        for ln in path.read_text().splitlines():
            if "=" in ln and not ln.lstrip().startswith("#"):
                k, v = ln.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def config():
    load_env()
    key = os.environ.get("LLM_API_KEY")
    if not key:
        return None
    base = os.environ.get("LLM_BASE_URL", "https://api.openai.com/v1")
    model = os.environ.get("LLM_MODEL", "gpt-4o-mini")
    # Models to try, in order, when the first is busy (Gemma on Google AI Studio answers 503 at peak times).
    fb = os.environ.get("LLM_FALLBACK_MODELS")
    if fb is None:
        fb = GOOGLE_FALLBACK if "generativelanguage.googleapis.com" in base else ""
    queue = [m.strip() for m in fb.split(",") if m.strip() and m.strip() != model]
    now, skipped = time.monotonic(), []
    while queue and RESTING.get(model, 0) > now:      # busy a moment ago: start on the next one
        skipped.append({"model": model, "error": "busy on an earlier run, so not asked this time"})
        model = queue.pop(0)
    return {"key": key, "base": base, "model": model, "queue": queue, "tried": skipped,
            "t0": time.monotonic(), "deadline": time.monotonic() + RUN_S, "log": []}


def describe():
    """What the agent will run on, without calling anything: for the page to say before the officer asks."""
    from agent.ask import MENU      # agent/ask.py imports this module
    cfg = config()
    tools = [t["tool"] for t in GATHER_READS]       # Brief me's fixed reads
    questions = [w for w, *_ in MENU.values()]       # Ask's fixed questions (4zp); no model-written Cypher
    if not cfg:
        return {"live": False, "model": None, "fallbacks": [], "tools": tools, "questions": questions}
    return {"live": True, "model": cfg["model"], "fallbacks": cfg["queue"], "tools": tools, "questions": questions}


def parse_final(text):
    text = (text or "").strip()
    if text.startswith("```"):
        text = text.strip("`").split("\n", 1)[1] if "\n" in text else text
        text = text.rsplit("```", 1)[0]
    i, j = text.find("{"), text.rfind("}")
    return json.loads(text[i:j + 1])


SECTIONS = {"findings": "What our records show", "may_say": "What the firm may say", "ask": "What to ask the firm"}


def verify(g, out, allowed=None):
    """Strict, in two passes. (1) A line in any of the three parts is kept only if it cites at least one record and
    every record it cites is in the graph. (2) Its facts (the structured `facts` and every amount and date in its words)
    must match the records it cites (agent/facts.py). The rest are dropped, each with its part and the reason.
    `checked` counts the claims (lines) and facts tested; `demo` is a made-up wrong-total claim, removed by the same
    check, for "Check the brief's sources" (never part of the brief).
    `allowed` (Brief me, step 4zr): the ids this run may cite, i.e. the case's firms and what its fixed reads returned.
    A line citing any other id is refused before anything is looked up or pulled into the case copy."""
    lines = {k: [x for x in out.get(k) or [] if isinstance(x, dict)] for k in SECTIONS}
    refs = [r for k in lines for x in lines[k] for r in x.get("refs") or []]
    if allowed is not None:
        refs = [r for r in refs if str(r) in allowed]
    ok = g.exists(refs) if refs else {}
    found, dropped = [], []
    for k, xs in lines.items():
        for x in xs:
            cited = [str(r) for r in x.get("refs") or []]
            unread = [r for r in cited if allowed is not None and r not in allowed]
            bad = [r for r in cited if not ok.get(r)]
            line = {**x, "refs": cited}
            if k == "ask":
                line["documents"] = [str(d) for d in x.get("documents") or []]
            if not cited:
                dropped.append({**line, "section": k, "unknownRefs": [], "reason": "it cites no record"})
            elif unread:
                dropped.append({**line, "section": k, "unknownRefs": unread, "refused": True,
                                "reason": f"{', '.join(unread[:6])} {'was' if len(unread) == 1 else 'were'} not read "
                                          f"in this run (the agent may cite only the case's firms and the records "
                                          f"its reads returned)"})
            elif bad:
                dropped.append({**line, "section": k, "unknownRefs": bad,
                                "reason": f"{', '.join(bad[:6])} {'is' if len(bad) == 1 else 'are'} not in the store"})
            else:
                found.append((k, line))
    n_claims = len(found) + len(dropped)
    floor = g.params.get("floor")
    why, n_facts = check_lines(g, [x for _, x in found], floor)
    res = {k: [] for k in SECTIONS}
    for (k, line), w in zip(found, why):
        if w:
            dropped.append({**line, "section": k, "unknownRefs": [], "wrongFact": True, "reason": w})
        else:
            res[k].append(line)
    checked = {"claims": n_claims, "facts": n_facts, "kept": sum(len(v) for v in res.values()),
               "query": cypher_text(FACTS)}       # the amounts the records give, from Relate (4zt part 5)
    return {**out, **res, "dropped": dropped, "checked": checked,
            "demo": demonstration(g, res["findings"], floor)}


def llm_run(g, user, cfg, log=None):
    messages = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": user}]
    steps = []
    for _ in range(MAX_TURNS):
        msg = ask_model(messages, cfg)
        messages.append({k: v for k, v in msg.items() if k in ("role", "content", "tool_calls")})
        calls = msg.get("tool_calls") or []
        if not calls:
            return done(g, msg, cfg, steps)
        for c in calls:
            name = c["function"]["name"]
            args = json.loads(c["function"].get("arguments") or "{}")
            result = call(g, name, args)
            steps.append({"tool": name, "args": args})
            if log:
                log(name, args)
            messages.append({"role": "tool", "tool_call_id": c["id"], "content": json.dumps(result)[:12000]})
    messages.append({"role": "user", "content": "Stop using tools now and give the final JSON."})
    return done(g, ask_model(messages, cfg), cfg, steps)


def done(g, msg, cfg, steps):
    out = verify(g, parse_final(msg.get("content")))
    rq = out.get("raises_question")
    return {"summary": str(out.get("summary") or ""), "raisesQuestion": rq if isinstance(rq, bool) else None,
            "findings": out["findings"], "may_say": out["may_say"],
            "ask": out["ask"], "dropped": out["dropped"], "checked": out["checked"], "demo": out["demo"],
            "next_steps": [str(x) for x in out.get("next_steps") or []],
            "mode": "agent", "model": cfg["model"], "tried": cfg.get("tried", []), "steps": steps}


def label(g, nid):
    rows = g.rows("MATCH (n {id: $id}) RETURN n.label AS l", {"id": nid})
    return rows[0]["l"] if rows else None


def in_short(g, t, tin, hits):
    """The brief's first sentence: who is linked to whom, by what, and that it is a question (step 4zw). No ids, codes
    or amounts, so a newcomer reads it in ten seconds."""
    name = t["taxpayer"]["label"]
    if not hits:
        return f"No relationship check fired on {name}."
    names = {lk["other"]: lk["name"] for lk in t["links"]}
    parts, bare = [], []
    for h in hits:
        title = h["title"][:1].lower() + h["title"][1:]
        others = [names.get(m) or label(g, m) for m in h["members"] if m != tin]
        others = [o for o in others if o]
        (parts if others else bare).append((others, title))
    said = []
    for others, title in parts:
        said.append(f"{', '.join(others[:-1]) + ' and ' if len(others) > 1 else ''}{others[-1]}: {title}")
    if said:
        head = f"The records link {name} to " + "; and to ".join(said) + "."
        return head + " A question to put to the firm, not a finding."
    return f"The records raise a question about {name}: " + "; and ".join(t_ for _, t_ in bare) + "."


def offline(g, tin):
    """The briefing without a language model: the check hits and the direct connections, each with its records."""
    t = g.taxpayer(tin)
    if "error" in t:
        return {"summary": t["error"], "raisesQuestion": False, "findings": [], "may_say": [], "ask": [], "dropped": [],
                "next_steps": [],
                "checked": {"claims": 0, "facts": 0, "kept": 0}, "demo": None, "mode": "offline",
                "model": None, "tried": [], "steps": []}
    name = t["taxpayer"]["label"]
    hits = g.run_checks(tin)
    findings = [{"text": f"{h['why']}.", "refs": h["refs"], "check": h["check"], "checkName": h["title"]}
                for h in hits]
    for lk in t["links"]:
        if any(lk["other"] in h["members"] for h in hits) or lk.get("knownShared"):
            continue
        what = {"SHARES_DIRECTOR": "a director or owner", "SHARES_ADDRESS": "an address",
                "SHARES_ACCOUNT": "a bank account", "SHARES_AGENT": "a clearing agent"}[lk["link"]]
        findings.append({"text": f"Shares {what} with {lk['name']} ({lk['other']}); no check fired on it.",
                         "refs": lk["refs"] or [lk["via"]], "context": True})
    n = len(hits)
    summary = in_short(g, t, tin, hits)
    may_say, ask = parts(g, tin, hits)
    return {**verify(g, {"summary": summary, "findings": findings, "may_say": may_say, "ask": ask, "next_steps": []}),
            "raisesQuestion": n > 0, "mode": "offline", "model": None, "tried": [], "steps": []}


# ---------- Brief me as a procedure (step 4zo): agent/procedures/brief.yaml walked by agent/runtime.py ----------

DRAFT_SYSTEM = """You are a case agent at the Norvale Revenue Office. You write the case brief on one taxpayer for a tax
officer, from the facts given below ONLY. They were read from the Relate graph by fixed queries: the firm's register
entry, the relationship checks that fired on it (each with the records it rests on), the firms and people it is linked
to, its money in and out, and a card for each record. You have no tools and must not ask for more.

Rules:
- Use only these facts. Never guess a number, a name or a link. Cite only record ids that appear in the facts.
- A check hit is a reason to look, not proof of wrongdoing. Plain words for a busy officer. Amounts in XTS, rounded.
- Each line lists its `facts` in structured form, so they can be checked against the records it cites:
  {"kind": "amount", "xts": 278721} (a single record's amount, or the total of the cited records),
  {"kind": "date", "date": "2025-06-10"}, {"kind": "paid", "from": "<payer id>", "to": "<payee id>"},
  {"kind": "directs" or "owns", "who": "<person or party id>", "firm": "<taxpayer id>"},
  {"kind": "count", "n": 6, "of": "payments"}. A line whose facts do not match its records is removed.

Reply with JSON only, no prose around it. Three parts, and every line cites records:
{"summary": "one or two sentences, no amounts and no record ids: who is linked to whom, by what, and that it is a question, not a finding",
 "raises_question": true or false,
 "findings": [{"text": "what our records show, in plain words", "refs": ["id", "..."], "facts": [{"kind": "..."}]}],
 "may_say": [{"text": "a lawful explanation the firm could give, and which record would bear it out", "refs": ["id"],
              "facts": []}],
 "ask": [{"question": "a question to put to the firm", "documents": ["a document to request"], "refs": ["id"],
          "facts": []}]}
`may_say` lines are possibilities, not findings. `raises_question` is true only when the records leave something the
firm must explain; false when every link is declared or ordinary trade, and then `ask` may be empty.

""" + S.PROMPT

FIX_SYSTEM = """You are a case agent at the Norvale Revenue Office. Some lines of your case brief failed the check
against the records: each comes with the reason it failed. Rewrite each failed line so that it says only what its
records show, citing only record ids that appear in the facts, with its structured `facts` corrected. If a line cannot
be made true from these records, leave it out. Reply with JSON only:
{"lines": [{"was": <number of the failed line>, "section": "findings" | "may_say" | "ask",
            "text": "...", "question": "... (ask lines only)", "documents": ["... (ask lines only)"],
            "refs": ["id"], "facts": [{"kind": "..."}]}]}

""" + S.PROMPT

FACTS_MAX = 14000          # characters of gathered facts the model sees
GATHER_READS = [{"tool": "taxpayer"}, {"tool": "run_checks"}, {"tool": "money"}]   # what gather runs, for the page
NO_MODEL = "no language model is set up"


def gather(g, tin):
    """The case's facts by fixed read-only queries, no model: register entry, checks that fired, links, money, and a
    card per record. Returns (facts, ids read)."""
    t = g.taxpayer(tin)
    if "error" in t:
        return {"firm": {"id": tin, "error": t["error"]}}, []
    hits = g.run_checks(tin)
    money = g.money(tin)
    links = [{k: lk.get(k) for k in ("link", "other", "name", "via", "knownShared", "refs")} for lk in t["links"]]
    hit_refs = [r for h in hits for r in h["refs"]]
    other = [r for lk in t["links"] for r in lk.get("refs") or []] + [r["ref"] for r in t["roles"] if r.get("ref")] \
        + [p for m in money for p in m.get("payments") or []]
    ids = list(dict.fromkeys([*hit_refs, *other]))
    cards = g.cards(ids)
    tp = t["taxpayer"]
    facts = {"firm": {"id": tin, "name": tp.get("label"), "sector": tp.get("sector"), "status": tp.get("status"),
                      "addresses": t["addresses"], "accounts": t["accounts"], "counts": t["counts"]},
             "checks": [{k: h.get(k) for k in ("check", "title", "why", "members", "value", "refs")} for h in hits],
             "people": t["roles"], "links": links, "money": money, "records": cards}
    return facts, [i for i in ids if i in cards] + [tin]


def facts_text(facts):
    """The gathered facts as the model sees them, cut to FACTS_MAX (record cards of the checks' records first)."""
    text = json.dumps(facts, separators=(",", ":"), default=str)
    if len(text) <= FACTS_MAX:
        return text
    keep = {r for h in facts.get("checks") or [] for r in h.get("refs") or []}
    cut = {**facts, "records": {k: v for k, v in (facts.get("records") or {}).items() if k in keep}}
    return json.dumps(cut, separators=(",", ":"), default=str)[:FACTS_MAX]


def model_json(cfg, system, user):
    """One model call, no tools. Any failure (down, busy on every fallback, refused, timed out, empty, not JSON) is a
    StepFailed, so the procedure takes its way out."""
    if not cfg:
        raise R.StepFailed(NO_MODEL)
    cfg["calls"] = cfg.get("calls", 0) + 1
    try:
        msg = ask_model([{"role": "system", "content": system}, {"role": "user", "content": user}], cfg, tools=[])
    except ModelDown as e:
        raise R.StepFailed(f"no model answered: {e}") from e
    except urllib.error.HTTPError as e:
        raise R.StepFailed(f"{cfg['model']} refused the request (HTTP {e.code})") from e
    except (urllib.error.URLError, TimeoutError, ConnectionError, OSError) as e:
        raise R.StepFailed(f"{cfg['model']} did not answer in time") from e
    text = (msg or {}).get("content") or ""
    if not text.strip():
        raise R.StepFailed(f"{cfg['model']} gave an empty answer")
    try:
        out = parse_final(text)
    except (ValueError, KeyError, TypeError, AttributeError) as e:
        raise R.StepFailed(f"{cfg['model']} did not answer in the form asked") from e
    if not isinstance(out, dict):
        raise R.StepFailed(f"{cfg['model']} did not answer in the form asked")
    return out


def cited(out):
    return [str(r) for k in SECTIONS for x in out.get(k) or [] if isinstance(x, dict) for r in x.get("refs") or []]


class Reads:
    """Where Brief me reads, checks and keeps records (step 4zr; research 95 options 1-3).

    office(fn)  fn(Graph) on the office store: the Neo4j graph server when it runs, else data/demo.rl (server.py
                _read_office), so the worklist, the case copy and the agent read one source. `engine` names it.
    copy(fn)    fn(Graph) on the case's own copy (cases/<ref>.rl), or None (no copy: the check runs on the office).
    present(ids) the ids among these that are in the copy; pull(ids) copies the ones that are not into it from the
                office store, marked pulledFrom / pulledAt / pulledSha256 (tracelink/pull.py), and returns
                {"pulled": [ids], "notFound": [ids]}.
    keys        the case's firms: always citable.
    setting(key, value) keeps a value worked out on the office store in the case copy, once (Ask's peer price, 4zp):
                with value None it returns the kept one or None.
    `Reads.local(g)` is one Relate store for everything and no copy (the command line, tests, the static site)."""

    def __init__(self, office, engine, copy=None, present=None, pull=None, keys=(), setting=None):
        self.office, self.engine, self.copy, self.present, self.pull = office, engine, copy, present, pull
        self.setting = setting      # setting(key, value or None) -> the value kept in the case copy (Ask, 4zp)
        self.keys = {str(k) for k in keys}

    @classmethod
    def local(cls, g):
        return cls(lambda fn: fn(g), "Relate file")

    def check(self, fn):
        """The facts check runs where the officer's records are: the case copy if there is one."""
        return (self.copy or self.office)(fn)


def strings(x):
    """Every text value in the gathered facts: the ids a line may cite are among them."""
    if isinstance(x, str):
        yield x
    elif isinstance(x, dict):
        for k, v in x.items():
            yield str(k)
            yield from strings(v)
    elif isinstance(x, (list, tuple)):
        for v in x:
            yield from strings(v)


def handlers(g, tin, cfg, reads=None):
    """The procedure's steps for one firm. Each sees only the values the procedure file gives it."""
    rd = reads or Reads.local(g)
    allowed = set(rd.keys) | {tin}
    office_note = {"engine": rd.engine, "outside": [], "pulled": [], "notFound": []}

    def check(draft):
        """Refuse ids this run did not read; pull cited office records missing from the copy; then check."""
        refs = [r for r in cited(draft) if r in allowed]
        pulled = []
        if rd.pull and refs:
            got = rd.pull(refs)
            pulled = got["pulled"]
            office_note["pulled"] = list(dict.fromkeys([*office_note["pulled"], *pulled]))
            office_note["notFound"] = list(dict.fromkeys([*office_note["notFound"], *got.get("notFound", [])]))
        return rd.check(lambda cg: verify(cg, draft, allowed)), pulled

    def gather_step(i):
        facts, read = rd.office(lambda og: gather(og, i["firm"]))
        allowed.update(strings(facts))
        here = rd.present(read) if rd.present else None
        outside = [r for r in read if r not in here] if here is not None else []
        office_note["outside"] = outside
        n = len(facts.get("checks") or [])
        where = "" if rd.engine == "Relate file" else f" from the office store ({rd.engine})"
        return {"facts": facts, "_read": read, "_office": outside,
                "_summary": f"{len(read)} records read{where}; {n} check{'s' * (n != 1)} fired"
                            + (f"; {len(outside)} of them not in this case's copy" if outside else "")}

    def draft(i):
        out = model_json(cfg, DRAFT_SYSTEM, f"Brief me on taxpayer {i['firm']}. The facts:\n{facts_text(i['facts'])}")
        n = sum(len([x for x in out.get(k) or [] if isinstance(x, dict)]) for k in SECTIONS)
        if not n:
            raise R.StepFailed(f"{cfg['model']} wrote no lines")
        return {"draft": out, "_read": cited(out), "_summary": f"{n} line{'s' * (n != 1)} drafted"}

    def guard(i):
        v, pulled = check(i["draft"])
        failed = v["dropped"]
        if not v["findings"]:
            verdict, why = "stop", "no line of the draft held up against its records"
        else:
            verdict, why = ("fix", None) if failed else ("passed", None)
        c = v["checked"]
        return {"checked": v, "failed": failed, "verdict": verdict, "failure": why,
                "_read": [r for k in SECTIONS for x in v[k] for r in x["refs"]], "_pulled": pulled,
                "_summary": f"{c['claims']} lines checked ({c['facts']} facts); {c['kept']} kept, "
                            f"{len(failed)} failed" + pulled_words(pulled)}

    def fix(i):
        bad = [{"was": n, "section": d["section"], **{k: d[k] for k in ("text", "question", "documents", "refs",
                                                                         "facts") if k in d},
                "failed because": d["reason"]} for n, d in enumerate(i["failed"], 1)]
        out = model_json(cfg, FIX_SYSTEM, f"The facts:\n{facts_text(i['facts'])}\n\nThe failed lines:\n"
                                          f"{json.dumps(bad, default=str)}")
        lines = [x for x in out.get("lines") or [] if isinstance(x, dict) and x.get("section") in SECTIONS]
        return {"fixed": lines, "_read": [str(r) for x in lines for r in x.get("refs") or []],
                "_summary": f"{len(lines)} of {len(bad)} failed lines rewritten"}

    def reguard(i):
        lines = i["fixed"]
        v, pulled = check({k: [x for x in lines if x["section"] == k] for k in SECTIONS})
        kept = {k: v[k] for k in SECTIONS}
        n_kept = sum(len(x) for x in kept.values())
        was = {x.get("was") for k in SECTIONS for x in kept[k]}
        checked = dict(i["checked"])
        for k in SECTIONS:
            checked[k] = [*checked[k], *[{kk: vv for kk, vv in x.items() if kk not in ("was", "section")}
                                         for x in kept[k]]]
        # a failed line that its fix replaced is no longer "removed"; one the fix left out or failed again stays
        checked["dropped"] = [d for n, d in enumerate(i["failed"], 1) if n not in was] + v["dropped"]
        c = i["checked"]["checked"]
        checked["checked"] = {"claims": c["claims"] + len(lines), "facts": c["facts"] + v["checked"]["facts"],
                              "kept": c["kept"] + n_kept, "fixed": n_kept}
        passed = not v["dropped"]
        return {"checked": checked, "verdict": "passed" if passed else "failed",
                "failure": None if passed else "some lines still did not match their records after one fix",
                "_read": [r for k in SECTIONS for x in kept[k] for r in x["refs"]], "_pulled": pulled,
                "_summary": f"{len(lines)} fixed lines checked; {n_kept} kept, {len(v['dropped'])} failed again"
                            + pulled_words(pulled)}

    def deliver(i):
        out = i["checked"]
        rq = out.get("raises_question")
        b = {"summary": str(out.get("summary") or ""), "raisesQuestion": rq if isinstance(rq, bool) else None,
             "findings": out["findings"], "may_say": out["may_say"], "ask": out["ask"], "dropped": out["dropped"],
             "checked": out["checked"], "demo": out["demo"],
             "next_steps": [str(x) for x in out.get("next_steps") or []],
             "mode": "agent", "model": cfg["model"], "tried": cfg.get("tried", []), "steps": GATHER_READS}
        return {"brief": b, "_read": cited(b), "_summary": f"{out['checked']['kept']} lines to the officer"}

    def offline_step(i):
        b = rd.office(lambda og: offline(og, i["firm"]))
        why = i["failure"]
        if cfg and why and why != NO_MODEL:
            b["note"] = f"The model's brief did not hold up ({why}), so this is the brief written from the nine checks."
            b["tried"] = cfg.get("tried", [])
        return {"brief": b, "_read": cited(b),
                "_summary": "written from the checks" + (f": {why}" if why and why != NO_MODEL else "")}

    hs = {"gather": gather_step, "draft": draft, "guard": guard, "fix": fix, "reguard": reguard,
          "deliver": deliver, "offline": offline_step}
    return hs, office_note


def pulled_words(pulled):
    n = len(pulled)
    return f"; {n} cited record{'s' * (n != 1)} pulled into this case's copy from the office store" if n else ""


def walk_brief(g, tin, cfg, reads=None):
    """Brief me as the procedure: returns the brief with `run` (this run's trace) and `procedure` (its outline).
    `run.office` says which store the reads came from and which cited records were pulled into the case copy."""
    proc = R.load("brief")
    if cfg:
        cfg.setdefault("calls", 0)
    hs, office_note = handlers(g, tin, cfg, reads)
    state, run = R.walk(proc, hs, {"firm": tin, "failure": None},
                        model=lambda: cfg["model"] if cfg and cfg.get("calls") else None)
    run["modelCalls"] = cfg.get("calls", 0) if cfg else 0
    run["usage"] = usage(cfg)
    run["office"] = office_note
    return {**state["brief"], "run": run, "procedure": R.outline(proc)}


def brief(g, tin, question=None, log=None, keep=None, reads=None, names=None):
    """The briefing on one taxpayer, or the answer to the officer's question. It never raises for a model problem.

    Brief me (no question) walks the procedure agent/procedures/brief.yaml: fixed reads, one model call to draft, the
    facts check, at most one fix, and the offline brief when the model fails (step 4zo). A question ("Ask the agent")
    walks agent/procedures/ask.yaml (agent/ask.py, step 4zp): the model only picks fixed read-only questions, every
    line is checked, and what the records do not answer is said so. `keep(proc, run)` is called with either run's
    trace so the server can keep it in the case copy. `reads` (Reads, step 4zr) says where they read, check and pull
    records (default: `g` alone); `names` maps the case's firm ids to names, for Ask's suggestions."""
    cfg = config()
    if question:
        from agent.ask import ask      # agent/ask.py imports this module
        b = ask(g, tin, question, reads=reads, names=names, cfg=cfg or False)
        b["run"]["texts"] = S.texts(b)         # what it said, for the writing check in the case copy (4zs)
        if keep:
            keep(R.load("ask"), b["run"])
        return b
    b = walk_brief(g, tin, cfg, reads)
    b["run"]["texts"] = S.texts(b)
    if keep:
        keep(R.load("brief"), b["run"])
    return b


def show(b):
    print(f"[{b['mode']}{' ' + b['model'] if b.get('model') else ''}] {b['summary']}\n")
    for t in b.get("tried") or []:
        print(f"({t['model']} did not answer: {t['error']})")
    if b.get("note"):
        print(f"({b['note']})\n")
    cut = lambda refs: f"{', '.join(refs[:12])}{' …' if len(refs) > 12 else ''}"  # noqa: E731
    print(SECTIONS["findings"])
    for i, f in enumerate(b["findings"], 1):
        print(f"{i}. {f['text']}\n   records: {cut(f['refs'])}")
    if b.get("may_say"):
        print(f"\n{SECTIONS['may_say']} (possibilities, not findings)")
        for f in b["may_say"]:
            print(f"- {f['text']}\n   records: {cut(f['refs'])}")
    if b.get("ask"):
        print(f"\n{SECTIONS['ask']}")
        for i, a in enumerate(b["ask"], 1):
            print(f"{i}. {a['question']}\n   records: {cut(a['refs'])}")
            for d in a.get("documents") or []:
                print(f"   - {d}")
    c = b.get("checked")
    if c:
        print(f"\n{c['claims']} claims checked against the records ({c['facts']} facts); {c['kept']} kept.")
    for d in b.get("dropped") or []:
        print(f"\n(removed from {SECTIONS[d['section']]}: {d['reason']})")
    for s in b.get("next_steps", []):
        print(f"- next: {s}")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("tin")
    ap.add_argument("--ask", default=None)
    ap.add_argument("--store", default=str(ROOT / "data/demo.rl"))
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    g = Graph(a.store)
    b = brief(g, a.tin, a.ask, log=None if a.json else lambda n, x: print(f"  · {n} {json.dumps(x)[:100]}"))
    print(json.dumps(b, indent=1)) if a.json else show(b)


if __name__ == "__main__":
    main()
