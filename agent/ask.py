"""Ask the agent, narrow and safe (step 4zp; research 94 and 95).

The officer types a question in their own words. The model never writes a query: it picks from MENU, a short list of
fixed, read-only, parameterised questions, and fills in their ids. Code checks each pick and runs it with a row cap
(agent/graph.py). The model then words an answer from what the questions returned, and the guard checks every line and
the summary against the records they cite (agent/brief.py verify, agent/facts.py). When no fixed question fits, or
no line holds up, the answer says the records do not answer the question and what is missing. Never a guess.

An Ask answer is an AI draft: a lead to check, not a finding. It never goes into the information request.
The procedure is agent/procedures/ask.yaml; every run is kept in the case copy like Brief me's (agent/trace.py).

    python -m agent.ask NV-T-047 "How much did Elm Minerals and Zephyr Pharma pay each other?"
"""

import argparse
import datetime as dt
import json
import re
import sys

from agent import runtime as R
from agent import style as S
from agent.brief import (SECTIONS, Reads, ROOT, cited, config, model_json, pulled_words, strings, usage,  # noqa: F401
                         verify)

LABEL = "AI draft: a lead to check, not a finding"
NOT_ANSWERED = "The records Tracelink holds do not answer this"
MAX_CALLS = 3
VERDICT = re.compile(r"\b(evad(?:e|es|ed|ing)|evasion|fraud\w*|conceal(?:s|ed|ing|ment)?|hid|illegal\w*|guilty)\b",
                     re.I)
ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9:_.\-]{0,79}$")
HS = re.compile(r"^\d{4}\.\d{2}$")

# name: (plain words for the officer, what the model reads, its arguments, which of them must be the case's firms,
#        where it runs)
MENU = {
    "payments_between": ("Payments between two parties", "Bank payments between the accounts of two parties, both ways, "
                         "with totals.", {"a": "a case firm's id", "b": "the other party's id"}, ["a"], "case"),
    "common_people": ("People on the register of both firms", "People the company register lists as directing or owning "
                      "both firms, and register entries one slip of the pen apart (may be one person, never merged).",
                      {"a": "a case firm's id", "b": "the other firm's id"}, ["a"], "case"),
    "declarations_from": ("Customs entries from one supplier", "Customs declarations a firm imported, from one supplier "
                          "(id or name) or from all.", {"tin": "a case firm's id",
                                                        "supplier": "supplier id or name, or empty for all"},
                          ["tin"], "case"),
    "same_place": ("Who shares the firm's address or bank account", "Other parties at the firm's registered address or "
                   "holding its bank accounts, with the register rows.", {"tin": "a case firm's id"}, ["tin"], "case"),
    "near_names": ("Register names one slip of the pen away", "Across the whole register: people with this name and "
                   "entries one letter away (dropped, doubled or swapped), with the firms each directs or owns. "
                   "Candidates only.", {"name": "a person's name or id"}, [], "office"),
    "peer_price": ("Price compared with other importers", "Across the whole office: the median declared unit value of "
                   "goods with this HS code over every importer, and the firm's own. Refused under 5 importers.",
                   {"hs": "HS code like 6204.62", "tin": "a case firm's id, or empty"}, ["tin"], "office"),
    "path_between": ("Shortest chain of records between two parties", "Across the whole office: one shortest chain of "
                     "source records joining two parties, at most 6 links.",
                     {"a": "a case firm's id", "b": "the other party's id"}, ["a"], "office"),
}

PICK_SYSTEM = """You help a tax officer at the Norvale Revenue Office. The officer asked a question about one case.
You cannot read records or write queries. You can only pick, from the menu below, the fixed questions whose answers
would answer the officer, and fill in their arguments. Use only ids from the case's firms or from the question itself.

Menu (name: what it returns; arguments):
{menu}

Reply with JSON only:
{{"calls": [{{"tool": "<menu name>", "args": {{"<argument>": "<value>"}}}}]}}  with one to three calls,
or, when no fixed question on the menu would answer it (for example it asks about a loan, a contract, intent, or
anything before the records begin):
{{"calls": [], "missing": "which records would answer it, e.g. the loan contract between the two firms"}}"""

ANSWER_SYSTEM = """You help a tax officer at the Norvale Revenue Office. Fixed read-only questions were run on the
office's records; their results are below. Answer the officer's question from those results only.

Rules:
- Use only what the results show. Never guess a number, a name, a date or a link.
- Every line cites the ids of the records it rests on (payment, declaration, register row like company-register:...,
  person or firm ids), and only ids that appear in the results.
- Each line lists its facts so they can be checked: {"kind": "amount", "xts": 278721} (one record's amount or the total
  of the cited records), {"kind": "date", "date": "2025-06-10"}, {"kind": "paid", "from": "<payer id>", "to":
  "<payee id>"}, {"kind": "directs" or "owns", "who": "<person id>", "firm": "<firm id>"},
  {"kind": "count", "n": 6, "of": "payments"}. No other kinds.
- A peer price: the line stating the median cites the result's id (setting:peer-price:...); a firm's own value per unit
  cites that firm's declarations.
- Say what the records show, not what anyone intended. Do not judge: never write fraud, evasion, evaded, concealed,
  hid, illegal or guilty. It is a lead for the officer to check.
- Name each party by its name with its id in brackets, e.g. Elm Minerals (NV-T-047). Amounts in XTS, rounded.
  Plain words, short lines.
- If the results do not answer the question, write no lines and say what is missing.

Reply with JSON only:
{"summary": {"text": "one sentence", "refs": ["id"], "facts": []},
 "lines": [{"text": "what the records show", "refs": ["id"], "facts": [{"kind": "..."}]}],
 "missing": "what the records do not show that the question needs, or empty"}

""" + S.PROMPT


def menu_text():
    return "\n".join(f"- {n}: {d} Arguments: {json.dumps(a)}" for n, (_w, d, a, _k, _o) in MENU.items())


def tool_words(call):
    """A fixed question in plain words, with its arguments: for the page and the trace."""
    w = MENU[call["tool"]][0]
    args = ", ".join(str(v) for v in call.get("args", {}).values() if v)
    return f"{w} ({args})" if args else w


def check_call(c, keys):
    """None if the pick is a known fixed question with well-formed arguments anchored on the case's firms, else why not."""
    if not isinstance(c, dict) or c.get("tool") not in MENU:
        return f"{c.get('tool') if isinstance(c, dict) else c!r} is not on the menu"
    _w, _d, spec, anchored, _o = MENU[c["tool"]]
    args = c.get("args") if isinstance(c.get("args"), dict) else {}
    extra = [k for k in args if k not in spec]
    if extra:
        return f"{c['tool']} takes no {', '.join(extra)}"
    for k in spec:
        v = args.get(k)
        v = "" if v is None else str(v).strip()
        optional = k in ("supplier",) or (c["tool"] == "peer_price" and k == "tin")
        if not v and not optional:
            return f"{c['tool']} needs {k}"
        if not v:
            continue
        if k == "hs" and not HS.match(v):
            return f"{v!r} is not an HS code"
        if k == "name" or k == "supplier":
            if len(v) > 80 or not v.isprintable():
                return f"{k} is too long"
        elif k != "hs" and not ID.match(v):
            return f"{v!r} is not an id"
        if k in anchored and v not in keys:
            return f"{v} is not one of this case's firms"
    return None


def run_call(g, c):
    a = {k: str(v).strip() for k, v in (c.get("args") or {}).items() if v is not None}
    fn = getattr(g, c["tool"])
    if c["tool"] == "declarations_from":
        return fn(a["tin"], a.get("supplier", ""))
    if c["tool"] == "peer_price":
        return fn(a["hs"], a.get("tin", ""))
    if c["tool"] in ("same_place",):
        return fn(a["tin"])
    if c["tool"] == "near_names":
        return fn(a["name"])
    return fn(a["a"], a["b"])


def empty(res):
    """True when a fixed question found nothing to show."""
    if res.get("refused") or res.get("found") is False:
        return True
    for k in ("payments", "both", "declarations", "shared", "people", "nodes"):
        if k in res:
            return not res[k] and not res.get("oneSlipApart")
    return False


NAMED = re.compile(r"((?:[A-Z][\w&'.-]*\s+){1,6})\(([A-Za-z0-9][A-Za-z0-9:_.\-]{2,79})\)")


def wrong_names(g, lines):
    """Every "Name (id)" in a line's words must name the party the register gives that id: the words before the
    bracket end with its name, or are the end of it. Returns a reason per line (None when the names hold)."""
    ids = list(dict.fromkeys(m.group(2) for x in lines for m in NAMED.finditer(str(x.get("text") or ""))))
    label = {r["id"]: r["label"] for r in g.rows("UNWIND $ids AS i MATCH (n {id: i}) WHERE n.label IS NOT NULL "
                                                 "RETURN n.id AS id, n.label AS label", {"ids": ids})} if ids else {}
    out = []
    for x in lines:
        why = None
        for m in NAMED.finditer(str(x.get("text") or "")):
            said, nid = " ".join(m.group(1).split()), m.group(2)
            name = label.get(nid)
            a, b = said.lower(), name.lower()
            if name and not (a.endswith(b) or b.endswith(a) or b.startswith(a + " ")):
                why = f"calls {nid} \"{said}\"; the records name it {name}"
                break
        out.append(why)
    return out


def owner(name):
    return f"{name}'" if name.endswith("s") else f"{name}'s"


def suggest(firm, keys, names):
    """The nearest fixed questions for this case, in plain words, for a question the records do not answer."""
    other = next((k for k in sorted(keys) if k != firm), None)
    out = [f"Payments between {names.get(firm, firm)} and {names.get(other, other)}" if other else None,
           f"People on the register of both {names.get(firm, firm)} and {names.get(other, other)}" if other else None,
           f"Who shares {owner(names.get(firm) or firm)} address or bank account",
           f"Customs entries {names.get(firm, firm)} declared"]
    return [x for x in out if x][:3]


def handlers(g, tin, cfg, reads=None, names=None):
    """The ask procedure's steps for one case. `reads` as for Brief me (agent/brief.py Reads)."""
    rd = reads or Reads.local(g)
    keys = set(rd.keys) | {tin}
    allowed = set(keys)
    office_note = {"engine": rd.engine, "outside": [], "pulled": [], "notFound": []}
    names = names or {}

    def pick(i):
        case = i["case"]
        user = (f"The case's firms: {json.dumps(case)}\nThe officer asks: {i['question']}")
        out = model_json(cfg, PICK_SYSTEM.format(menu=menu_text()), user)
        calls = [c for c in out.get("calls") or [] if isinstance(c, dict)][:MAX_CALLS]
        missing = str(out.get("missing") or "")
        if not calls:
            return {"calls": [], "picked": "none", "missing": missing,
                    "failure": "no fixed question on the menu fits this question",
                    "_summary": "no fixed question fits" + (f"; missing: {missing}" if missing else "")}
        return {"calls": calls, "picked": "tools", "missing": missing, "failure": None,
                "_summary": f"{len(calls)} fixed question{'s' * (len(calls) != 1)} picked: "
                            + "; ".join(c.get("tool", "?") for c in calls)}

    def read(i):
        results, ran = [], []
        for c in i["calls"]:
            why = check_call(c, keys)
            if why:
                results.append({"tool": c.get("tool"), "args": c.get("args"), "refused": True, "why": why})
                continue
            where = MENU[c["tool"]][4]
            if c["tool"] == "peer_price" and rd.setting:
                res = peer_price_setting(rd, c)
            else:
                res = rd.office(lambda og: run_call(og, c))
            results.append({"tool": c["tool"], "args": c["args"], "where": where, "said": tool_words(c), **res})
            ran.append(c)
        cands = [s for r in results if not r.get("refused") or r.get("importers") for s in strings(r)
                 if ID.match(s) and len(s) > 3]
        found = rd.office(lambda og: og.exists(cands)) if cands else {}
        ids = [s for s, ok in found.items() if ok]
        allowed.update(ids)
        allowed.update(r["id"] for r in results if str(r.get("id") or "").startswith("setting:peer-price:"))
        here = rd.present(ids) if rd.present and ids else None
        outside = [r for r in ids if r not in here] if here is not None else []
        office_note["outside"] = list(dict.fromkeys([*office_note["outside"], *outside]))
        useful = [r for r in results if not r.get("refused") and not empty(r)]
        refused = [r for r in results if r.get("refused") and not r.get("importers")]
        bits = [f"{len(ran)} ran", f"{len(ids)} records returned"]
        if refused:
            bits.append(f"{len(refused)} refused ({'; '.join(r['why'] for r in refused)})")
        if not useful:
            why = ("every pick was refused: " + "; ".join(r["why"] for r in results if r.get("why"))
                   if not ran else "the fixed questions found nothing on this")
            return {"results": results, "readable": "none", "failure": why, "_read": ids, "_office": outside,
                    "_summary": ", ".join(bits) + "; nothing to answer from"}
        return {"results": results, "readable": "yes", "failure": None, "_read": ids, "_office": outside,
                "_summary": ", ".join(bits)}

    def answer(i):
        txt = json.dumps(i["results"], separators=(",", ":"), default=str)[:14000]
        out = model_json(cfg, ANSWER_SYSTEM, f"The officer asks: {i['question']}\n\nThe results:\n{txt}")
        n = len([x for x in out.get("lines") or [] if isinstance(x, dict)])
        return {"draft": out, "_read": [str(r) for x in out.get("lines") or [] if isinstance(x, dict)
                                        for r in x.get("refs") or []],
                "_summary": f"{n} line{'s' * (n != 1)} written"}

    def guard(i):
        d = i["draft"]
        lines = [dict(x) for x in d.get("lines") or [] if isinstance(x, dict)]
        s = d.get("summary")
        if isinstance(s, str):        # a summary must cite its records like any line, or it is not shown
            s = {"text": s, "refs": [], "facts": []}
        if isinstance(s, dict) and s.get("text"):
            lines.append({**s, "isSummary": True})
        judged = []
        for x in lines:
            m = VERDICT.search(str(x.get("text") or ""))
            if m:
                judged.append({**x, "refs": [str(r) for r in x.get("refs") or []], "section": "findings",
                               "unknownRefs": [], "verdictWord": True,
                               "reason": f"it says \"{m.group(0)}\": the records show what happened, and only the "
                                         f"officer can judge it"})
        lines = [x for x in lines if not VERDICT.search(str(x.get("text") or ""))]
        refs = [str(r) for x in lines for r in x.get("refs") or [] if str(r) in allowed]
        pulled = []
        refs = [r for r in refs if not r.startswith("setting:")]      # a kept setting is in the copy already
        if rd.pull and refs:
            got = rd.pull(refs)
            pulled = got["pulled"]
            office_note["pulled"] = list(dict.fromkeys([*office_note["pulled"], *pulled]))
            office_note["notFound"] = list(dict.fromkeys([*office_note["notFound"], *got.get("notFound", [])]))
        names_ok = rd.office(lambda og: wrong_names(og, lines))      # a party called by a name that is not its own
        judged += [{**x, "refs": [str(r) for r in x.get("refs") or []], "section": "findings", "unknownRefs": [],
                    "wrongFact": True, "reason": why} for x, why in zip(lines, names_ok) if why]
        lines = [x for x, why in zip(lines, names_ok) if not why]
        v = rd.check(lambda cg: verify(cg, {"findings": lines}, allowed))
        kept = v["findings"]
        summary = next((x for x in kept if x.get("isSummary")), None)
        kept = [{k: x[k] for k in x if k != "isSummary"} for x in kept if not x.get("isSummary")]
        dropped = [{**x, "section": "findings"} for x in [*judged, *v["dropped"]]]
        checked = {"summary": summary["text"] if summary else "", "summaryRefs": summary["refs"] if summary else [],
                   "findings": kept, "dropped": dropped,
                   "checked": {**v["checked"], "claims": v["checked"]["claims"] + len(judged),
                               "kept": len(kept) + (1 if summary else 0)}}
        missing = str(d.get("missing") or "")
        if not kept:
            why = ("no line held up against its records" if dropped else
                   "the answer had no line the records bear out")
            return {"checked": checked, "verdict": "none", "failure": why, "missing": missing,
                    "_read": [], "_pulled": pulled,
                    "_summary": f"{checked['checked']['claims']} lines checked; none kept" + pulled_words(pulled)}
        return {"checked": checked, "verdict": "answered", "failure": None, "missing": missing,
                "_read": [r for x in kept for r in x["refs"]] + checked["summaryRefs"], "_pulled": pulled,
                "_summary": f"{checked['checked']['claims']} lines checked ({checked['checked']['facts']} facts); "
                            f"{len(kept)} kept, {len(dropped)} removed" + pulled_words(pulled)}

    def base(i):
        c = i.get("checked") or {}
        return {"question": i["question"], "summary": c.get("summary", ""), "findings": c.get("findings", []),
                "may_say": [], "ask": [], "dropped": c.get("dropped", []),
                "checked": c.get("checked") or {"claims": 0, "facts": 0, "kept": 0}, "demo": None, "next_steps": [],
                "mode": "agent" if cfg else "offline", "model": cfg["model"] if cfg and cfg.get("calls") else None,
                "tried": (cfg or {}).get("tried", []), "raisesQuestion": None,
                "steps": [{"tool": c["tool"], "args": c.get("args") or {}, "said": tool_words(c)}
                          for c in i.get("calls") or [] if isinstance(c, dict) and c.get("tool") in MENU],
                "label": LABEL, "answeredAt": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                "missing": i.get("missing") or ""}

    def deliver(i):
        b = {**base(i), "answered": True}
        return {"answer": b, "_read": [r for x in b["findings"] for r in x["refs"]],
                "_summary": f"{len(b['findings'])} lines to the officer, labelled as an AI draft"}

    def not_answered(i):
        why = i.get("failure") or "no fixed question fits"
        says = NOT_ANSWERED
        if why == "no language model is set up":
            says = "Questions need a language model, and none is set up here"
            why = "Brief me works without one; run python server.py with a model key to ask (see the README)"
        b = {**base(i), "answered": False, "findings": [], "summary": "",
             "notAnswered": {"says": says, "why": why, "missing": i.get("missing") or "",
                             "suggest": suggest(tin, keys, names)}}
        return {"answer": b, "_summary": f"not answered: {why}"}

    hs = {"pick": pick, "read": read, "answer": answer, "guard": guard, "deliver": deliver,
          "not_answered": not_answered}
    return hs, office_note


def peer_price_setting(rd, c):
    """A peer price is worked out once on the office store and kept in the case copy as a setting (like the checks'
    window and floor); a later ask reads the kept one, never recomputing it on the copy."""
    hs, tin = str(c["args"]["hs"]).strip(), str(c["args"].get("tin") or "").strip()
    kept = rd.setting(f"peer-price:{hs}", None)
    if kept is None:
        res = rd.office(lambda og: og.peer_price(hs))
        kept = rd.setting(f"peer-price:{hs}", {k: res[k] for k in ("hs", "importers", "refused", "median", "why")
                                                if k in res})
        kept = kept or res
    out = {k: kept[k] for k in ("hs", "importers", "refused", "median", "why") if kept.get(k) is not None}
    out["refused"] = bool(kept.get("refused"))
    out["keptInCaseCopy"] = True
    if not out["refused"]:
        out["id"] = f"setting:peer-price:{hs}"      # a line stating the median cites this
    if tin and not out["refused"]:
        out["firm"] = rd.office(lambda og: og.peer_price(hs, tin)).get("firm")
    return out


def ask(g, tin, question, reads=None, names=None, cfg=None):
    """Walk agent/procedures/ask.yaml for one question on one case. Returns the answer with `run` and `procedure`."""
    proc = R.load("ask")
    cfg = config() if cfg is None else cfg or None
    if cfg:
        cfg.setdefault("calls", 0)
    rd = reads or Reads.local(g)
    keys = sorted(set(rd.keys) | {tin})
    names = names or {}
    case = [{"id": k, "name": names.get(k)} for k in keys]
    hs, office_note = handlers(g, tin, cfg, rd, names)
    init = {"firm": tin, "question": question, "case": case, "failure": None, "missing": "", "checked": None,
            "calls": []}
    state, run = R.walk(proc, hs, init, model=lambda: cfg["model"] if cfg and cfg.get("calls") else None)
    run["modelCalls"] = cfg.get("calls", 0) if cfg else 0
    run["usage"] = usage(cfg)
    run["office"] = office_note
    run["question"] = question      # the officer's words; no prompt, model text or key is kept
    run["dropped"] = [f"{d.get('text') or ''} | removed: {d['reason']}" for d in state["answer"].get("dropped") or []]
    return {**state["answer"], "run": run, "procedure": R.outline(proc)}


def main(argv=None):
    from agent.graph import Graph
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("tin")
    ap.add_argument("question")
    ap.add_argument("--store", default=str(ROOT / "data/demo.rl"))
    a = ap.parse_args(argv)
    print(json.dumps(ask(Graph(a.store), a.tin, a.question), indent=1, default=str))


if __name__ == "__main__":
    sys.exit(main())
