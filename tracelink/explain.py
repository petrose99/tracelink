"""Several explanations of a case, each tested on a throwaway copy of the case copy (step 4zi).

What the records show between a case firm and the other party on its case (the other firm on a finding, the party
abroad it pays or is owned by) can have lawful and unlawful explanations: "one owner behind both firms, not
declared", "a loan and its repayment", "ordinary purchases at the supplier's price". The agent names a few
(agent/explain.py; scripted when there is no model key). For each, the server makes ONE throwaway in-memory Relate
copy of the case copy, adds that explanation's guess to it when it has one (the same `guesses.apply` the agent's
guesses use: an undeclared director or owner made real, or two entries merged), runs the nine checks on it, reads
the records that bear on the explanation (plain read queries in tracelink/explanations.json) and runs the facts
checker (agent/facts.py) on every line it would show. The copies are closed and gone afterwards.

The result per explanation: the records that support it, the records that contradict it, what is missing, and what
the nine checks find on its copy against the case copy as it is. No score, no ranking, no winner: research 93 (a
50-analyst trial) found that tools naming a winner do not improve judgement. The officer weighs it; accepting or
rejecting a guess goes through the case page's review (tracelink/review.py) as usual.

The copies run in parallel, one connection per worker thread (Relate: one connection per thread).

    python -m tracelink.explain data/demo.rl NV-T-047        # make the case copy in memory, test the explanations
"""

import argparse
import json
import pathlib
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import relate

from agent import facts as F
from agent.graph import Graph
from checks import run as checks
from tracelink import guesses as G

HERE = pathlib.Path(__file__).resolve().parent
CAT = json.loads((HERE / "explanations.json").read_text())
WORKERS = 4
RATIO = 1.2         # paid more than 1.2 x the customs value counts as overpaid (the R9 line)

_live = 0
_live_lock = threading.Lock()


def live():
    """How many throwaway copies are open right now (0 when none is: tests check they are all gone)."""
    return _live


def _rows(db, q, p=None):
    return [{k: (float(v) if hasattr(v, "is_integer") and not isinstance(v, bool) else v) for k, v in dict(r).items()}
            for r in db.execute(q, p or {})]


class _Copy:
    """One throwaway in-memory copy of the case copy, made from its load script and closed on exit."""

    def __init__(self, script):
        self.script = script

    def __enter__(self):
        global _live
        self.db = relate.connect(":memory:")
        with _live_lock:
            _live += 1
        try:
            for b in self.script["batches"]:
                self.db.execute(b["cypher"], {"rows": b["rows"]} if b["rows"] is not None else None)
            self.db.execute("MATCH (x:Guess) DETACH DELETE x")
        except Exception:
            self.__exit__(None, None, None)
            raise
        return self.db

    def __exit__(self, *exc):
        global _live
        self.db.close()
        with _live_lock:
            _live -= 1


class _Records(Graph):
    """agent/graph.py's record cards over a throwaway copy, for the facts checker."""

    def __init__(self, db):     # noqa: super().__init__ opens a file
        self.store = "throwaway copy"
        self.db = db
        self.params = checks.params(db)
        self._hits = None


# ---------- who the case is about ----------

def _name(db, i):
    r = _rows(db, "MATCH (n {id: $i}) RETURN n.label AS name, labels(n) AS labels", {"i": i})
    return (r[0]["name"] or i, r[0]["labels"]) if r else (i, [])


def _foreign_in(db, refs):
    """The party abroad a finding's records name: itself, or the holder of an account its payments use."""
    ids = list(refs) + [r.rsplit(":", 1)[1] for r in refs if ":" in r]
    got = _rows(db, "UNWIND $ids AS i MATCH (f:ForeignParty {id: i}) RETURN DISTINCT f.id AS id", {"ids": ids})
    if not got:
        got = _rows(db, "UNWIND $ids AS i MATCH (:Payment {id: i})-[:PAID_FROM|PAID_TO]->(:BankAccount)"
                        "<-[:HOLDS]-(f:ForeignParty) RETURN f.id AS id, count(*) AS n ORDER BY n DESC, id",
                    {"ids": ids})
    return got[0]["id"] if got else None


def subject(db, x, hits=None):
    """The other party the explanations are about: {o, kind ('firm'|'foreign'), why}; None when there is none.

    From the case's first finding (the other firm on it, else the party abroad its records name); with no finding,
    a firm it shares a director, address or account with, then an owner, then whoever it moved the most money with."""
    for h in hits or []:
        if x not in h["members"]:
            continue
        others = [m for m in h["members"] if m != x]
        f = _foreign_in(db, h["refs"]) if h["check"] in CAT["foreignFirst"] or not others else None
        if f:
            return {"o": f, "kind": "foreign", "why": f"named by finding {h['check']}"}
        if others:
            return {"o": others[0], "kind": "firm", "why": f"on finding {h['check']} with it"}
    r = _rows(db, "MATCH (x:Taxpayer {id: $x})-[s:SHARES_DIRECTOR|SHARES_ADDRESS|SHARES_ACCOUNT]-(o:Taxpayer) "
                  "WHERE s.knownShared IS NULL OR s.knownShared = false RETURN DISTINCT o.id AS id ORDER BY id",
              {"x": x})
    if r:
        return {"o": r[0]["id"], "kind": "firm", "why": "shares a director, address or account with it"}
    r = _rows(db, "MATCH (o)-[:OWNS]->(x:Taxpayer {id: $x}) RETURN o.id AS id, labels(o) AS l ORDER BY id", {"x": x})
    if r:
        return {"o": r[0]["id"], "kind": "firm" if "Taxpayer" in r[0]["l"] else "foreign", "why": "owns part of it"}
    r = _rows(db, "MATCH (x:Taxpayer {id: $x})-[:HOLDS]->(:BankAccount)<-[:PAID_FROM|PAID_TO]-(p:Payment)"
                  "-[:PAID_FROM|PAID_TO]->(:BankAccount)<-[:HOLDS]-(o) WHERE o.id <> $x "
                  "AND (o:Taxpayer OR o:ForeignParty) WITH o, sum(p.amount) AS m "
                  "RETURN o.id AS id, labels(o) AS l, m ORDER BY m DESC, id LIMIT 1", {"x": x})
    if r:
        return {"o": r[0]["id"], "kind": "firm" if "Taxpayer" in r[0]["l"] else "foreign",
                "why": "moved the most money with it"}
    r = _rows(db, "MATCH (d:Declaration)-[:IMPORTED_BY]->(:Taxpayer {id: $x}), (d)-[:SUPPLIED_BY]->(f) "
                  "RETURN f.id AS id, sum(d.customsValue) AS v ORDER BY v DESC, id LIMIT 1", {"x": x})
    if r:
        return {"o": r[0]["id"], "kind": "foreign", "why": "its largest supplier abroad"}
    return None


# ---------- the records that bear on an explanation ----------

def evidence(db, x, o):
    """Every evidence item (tracelink/explanations.json) for the pair: key -> {ids, amount, rows}."""
    ev = {}
    for key, spec in CAT["evidence"].items():
        rows, seen = [], set()
        for q in spec["q"]:
            for r in _rows(db, q, {"x": x, "o": o}):
                if r.get("id") and r["id"] not in seen:
                    seen.add(r["id"])
                    rows.append(r)
        ev[key] = _item(rows)
    pay = ev["pay_xo"]["rows"] + ev["pay_ox"]["rows"]
    ev["cit_silent"] = ev["cit_returns"] if not ev["disclosed"]["ids"] else _item([])
    ev["loan_note"] = _item([r for r in pay if any(w in str(r.get("note") or "").lower() for w in ("loan", "finance"))])
    both = ev["pay_xo"]["ids"] and ev["pay_ox"]["ids"]
    ev["two_way"] = _item(pay if both else [])
    ev["one_way"] = _item(pay if pay and not both else [])
    paid, goods = ev["pay_xo"], ev["goods_ox"]
    if paid["ids"] and goods["ids"]:
        over = paid["amount"] > RATIO * goods["amount"]
        near = (not over) and paid["amount"] >= goods["amount"] / RATIO
        both_rows = paid["rows"] + goods["rows"]
        ev["overpaid"] = {**_item(both_rows if over else []), "pay": paid["amount"], "goods": goods["amount"]}
        ev["paid_matches"] = {**_item(both_rows if near else []), "pay": paid["amount"], "goods": goods["amount"]}
    else:
        ev["overpaid"] = ev["paid_matches"] = _item([])
    ev["paid_no_goods"] = _item(paid["rows"] if paid["ids"] and not goods["ids"] and not ev["invoices_ox"]["ids"]
                                else [])
    ev["wht_silent"] = _item(paid["rows"] if paid["ids"] and not ev["wht"]["ids"] else [])
    return ev


def _item(rows):
    amounts = [r["amount"] for r in rows if isinstance(r.get("amount"), (int, float))]
    return {"ids": [r["id"] for r in rows], "rows": rows, "amount": sum(amounts) if amounts else None}


PLURAL = {"payments": ("payment", "payments"), "returns": ("return", "returns"), "entries": ("entry", "entries"),
          "invoices": ("invoice", "invoices"), "lines": ("line", "lines"), "do": ("does", "do"), "name": ("names", "name")}


def words(template, item, names):
    n = len(item["ids"])
    v = {k: (one if n == 1 else many) for k, (one, many) in PLURAL.items()}
    v.update(n=n, x=names["x"], o=names["o"], amount=F.xts(item["amount"]) if item.get("amount") is not None else "")
    if "pay" in item:
        v.update(pay=F.xts(item["pay"]), goods=F.xts(item["goods"]), gap=F.xts(item["pay"] - item["goods"]))
    return template.format(**v)


def say_of(key):
    return CAT["say"].get(key) or CAT["evidence"][key]["say"]


def options(kind, ev):
    """The explanations that apply to this pair, in the catalogue's order, at most CAT['most']."""
    out = []
    for key in CAT["order"][kind]:
        e = CAT["explanations"][key]
        if e["for"] not in (kind, "any"):
            continue
        if e.get("when") and not any(ev[w]["ids"] for w in e["when"]):
            continue
        out.append(key)
    return out[:CAT["most"]]


def assess(key, ev, names):
    """Supports / contradicts / missing for one explanation, each line with the record ids it cites."""
    e = CAT["explanations"][key]

    def lines(keys):
        return [{"text": words(say_of(k), ev[k], names), "refs": list(ev[k]["ids"]), "evidence": k}
                for k in keys if ev[k]["ids"]]
    missing = [m["text"].format(x=names["x"], o=names["o"]) for m in e.get("missing", [])
               if not any(ev[u]["ids"] for u in m.get("unless", []))]
    return {"supports": lines(e["supports"]), "contradicts": lines(e["contradicts"]), "missing": missing}


def guess_of(key, db, x, o, ev):
    """The guess an explanation adds to its copy (in guesses.apply's form), or None."""
    spec = CAT["explanations"][key].get("guess")
    if not spec or (spec.get("unless") and ev[spec["unless"]]["ids"]):
        return None
    ends = {"x": x, "o": o}
    if "xPerson" in (spec["a"], spec["b"]):
        r = _rows(db, "MATCH (p:Person)-[:DIRECTS]->(:Taxpayer {id: $x}) RETURN p.id AS id ORDER BY id LIMIT 1",
                  {"x": x})
        if not r:
            return None
        ends["xPerson"] = r[0]["id"]
    return {"guessId": f"E-{key}", "kind": spec["kind"], "type": spec.get("type"), "a": ends[spec["a"]],
            "b": ends[spec["b"]]}


def _hit_key(h):
    return h["check"], tuple(sorted(h["members"]))


def _one(script, x, o, kind, key, base, names):
    """One explanation on its own throwaway copy: the records, the facts check, the guess, the nine checks."""
    t0 = time.perf_counter()
    with _Copy(script) as db:
        ev = evidence(db, x, o)
        out = {"key": key, "title": CAT["explanations"][key]["title"].format(x=names["x"], o=names["o"]),
               "lawful": CAT["explanations"][key]["lawful"], **assess(key, ev, names)}
        shown = out["supports"] + out["contradicts"]
        res, n_facts = F.check_lines(_Records(db), shown, checks.params(db)["floor"]) if shown else ([], 0)
        out["dropped"] = [{"text": ln["text"], "why": why} for ln, why in zip(shown, res) if why]
        ns = len(out["supports"])
        out["supports"] = [ln for ln, why in zip(out["supports"], res[:ns]) if not why]
        out["contradicts"] = [ln for ln, why in zip(out["contradicts"], res[ns:]) if not why]
        out["facts"] = n_facts
        g = guess_of(key, db, x, o, ev)
        out["guess"] = g
        if g:
            G.apply(db, g)
        out["inCopy"] = sorted(r["k"] for r in _rows(db, "MATCH ()-[r]->() WHERE r.sourcePk STARTS WITH 'guess:' "
                                                         "RETURN r.sourcePk AS k"))
        after = checks.run(db)
    kb, ka = {_hit_key(h): h for h in base}, {_hit_key(h): h for h in after}
    show = lambda h: {"check": h["check"], "title": h["title"], "members": h["members"], "why": h["why"]}  # noqa: E731
    out["checks"] = {"added": [show(ka[k]) for k in ka if k not in kb], "gone": [show(kb[k]) for k in kb if k not in ka],
                     "found": len(after)}
    out["ms"] = round((time.perf_counter() - t0) * 1000)
    return out


def explain(script, x, hits=None, picks=None, workers=WORKERS):
    """Test the explanations of case firm `x` on throwaway copies of the case copy (its load script).

    `hits`: the nine checks' findings on the case copy (worked out on a throwaway copy when not given). `picks`: the
    explanations the agent named ([{key, why?}]); the applicable ones from the catalogue when None. Returns
    {subject, explanations: [...], copies, ms, parallel}; nothing is ranked or scored."""
    t0 = time.perf_counter()
    with _Copy(script) as db:
        base = checks.run(db) if hits is None else hits
        sub = subject(db, x, base)
        if sub is None:
            return {"subject": None, "explanations": [], "copies": 0, "ms": 0, "parallel": 0,
                    "note": "Nobody on the records stands out to explain this firm's dealings with."}
        names = {"x": _name(db, x)[0], "o": _name(db, sub["o"])[0]}
        ev = evidence(db, x, sub["o"])
        allowed = options(sub["kind"], ev)
    keys, why = allowed, {}
    if picks:
        chosen = [p for p in picks if p.get("key") in allowed]
        if chosen:
            named = {p["key"] for p in chosen}
            keys = [k for k in allowed if k in named]      # the catalogue's order: never the model's order
            why = {p["key"]: p.get("why") for p in chosen if p.get("why")}
    n = max(1, min(workers, len(keys)))
    t1 = time.perf_counter()
    with ThreadPoolExecutor(max_workers=n, thread_name_prefix="explain") as pool:
        outs = list(pool.map(lambda k: _one(script, x, sub["o"], sub["kind"], k, base, names), keys))
    for o in outs:
        if why.get(o["key"]):
            o["why"] = why[o["key"]]
    return {"subject": {**sub, "x": x, "xName": names["x"], "oName": names["o"]}, "explanations": outs,
            "copies": len(outs), "ms": round((time.perf_counter() - t1) * 1000),
            "totalMs": round((time.perf_counter() - t0) * 1000), "parallel": n, "options": allowed}


def stands(e):
    """For the measure only (never shown on a page): an explanation with records for it and none against it."""
    return bool(e["supports"]) and not e["contradicts"]


def main(argv=None):
    from tracelink import casecopy as C
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("store")
    ap.add_argument("ref")
    a = ap.parse_args(argv)
    db = relate.connect(a.store, read_only=True)
    try:
        hits = checks.run(db)
        script, _ = C.extract(db, a.ref, hits, a.store)
    finally:
        db.close()
    out = explain(script, a.ref)
    s = out["subject"]
    print(f"{a.ref}: about {s['oName']} ({s['o']}, {s['why']}); {out['copies']} copies in {out['ms']} ms")
    for e in out["explanations"]:
        print(f"\n  {e['title']} ({'lawful' if e['lawful'] else 'unlawful'})")
        for part in ("supports", "contradicts"):
            for ln in e[part]:
                print(f"    {part[:4]}: {ln['text']}  [{', '.join(ln['refs'][:5])}{' …' if len(ln['refs']) > 5 else ''}]")
        for m in e["missing"]:
            print(f"    miss: {m}")
        for d in e["dropped"]:
            print(f"    DROPPED: {d['text']} ({d['why']})")
        c = e["checks"]
        print(f"    checks on its copy: +{len(c['added'])} -{len(c['gone'])}" + (f" guess {e['guess']['kind']} "
              f"{e['guess']['a']}->{e['guess']['b']}" if e["guess"] else ""))


if __name__ == "__main__":
    main()
