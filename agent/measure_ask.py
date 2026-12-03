"""Measure Ask the agent: 30 questions with known answers, scored right, wrong or not answered.

    python -m agent.measure_ask                  # demo world (data/demo.rl, seed 7); needs LLM_API_KEY in .env
    python -m agent.measure_ask --max-calls 60 --out results/ask-measure.json

The questions and their answers come from the world script (world/generate.py build(seed)), rebuilt in memory, never from
the store's checks or data/planted.json. About 20 can be answered from Ask's fixed questions (payments between two
firms, people on both registers, customs entries from one supplier, who shares an address or account, peer price over
5 or more importers). About 10 cannot: a loan, a contract, intent, emails, staff, land, years before the records
begin, and peer prices for goods fewer than 5 firms import.

Scoring. An answerable question is right when the kept lines carry the known answer (the totals, the person, the
entries, the other parties, the median), wrong when Ask answered without it, and not answered when Ask said the records
do not answer it. A question the records cannot answer is right when Ask says so and wrong when it answers. Wrong is
worse than not answered: a wrong answer costs an officer time and trust; "the records do not answer this" costs a
question. What is not scored: whether each cited record is the right one for its line (the guard checks the records
exist and carry the facts), and claims that something is absent.

A model that is down or out of quota is an error, not an answer: the question is tried again after a pause while the
retry budget lasts, else left out of the scores. The key is read from .env and never printed or written.
"""

import argparse
import collections
import datetime as dt
import json
import pathlib
import re
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from agent import ask as K  # noqa: E402
from agent import brief as B  # noqa: E402
from agent.graph import PEER_MIN, Graph  # noqa: E402
from world.generate import build  # noqa: E402

INFRA = ("no model answered", "refused the request (HTTP", "did not answer in time")


# ---------- the answer key, from the world script ----------
class World:
    """The made-up world as the generator writes it, indexed for the answer key."""

    def __init__(self, seed, firms=None):
        w = build(seed, firms)
        self.planted = w.planted
        self.node = {n["id"]: n for ns in w.nodes.values() for n in ns}
        self.links = w.links
        self.by = collections.defaultdict(list)
        for t, _fl, f, _tl, to, p in w.links:
            self.by[t].append((f, to, p))

    def name(self, i):
        return self.node[i].get("label") or i

    def pair(self, check, role):
        return next(p["members"] for p in self.planted if p["check"] == check and p["role"] == role)

    def totals(self, a, b):
        """Payments between the accounts a and b hold, per direction: {(payer, payee): total}."""
        holder = {acc: who for who, acc, _p in self.by["HOLDS"]}
        frm = {p: holder.get(acc) for p, acc, _ in self.by["PAID_FROM"]}
        to = {p: holder.get(acc) for p, acc, _ in self.by["PAID_TO"]}
        out = collections.Counter()
        for p, x in frm.items():
            if {x, to.get(p)} == {a, b} and x != to.get(p):
                out[(x, to[p])] += self.node[p]["amount"]
        return {k: round(v, 2) for k, v in out.items()}

    def common(self, a, b):
        on = collections.defaultdict(set)
        for t in ("DIRECTS", "OWNS"):
            for who, firm, _p in self.by[t]:
                on[who].add(firm)
        return sorted(p for p, fs in on.items() if {a, b} <= fs and p.startswith("NV-P-"))

    def declarations(self, tin, supplier):
        imp = {d for d, t, _ in self.by["IMPORTED_BY"] if t == tin}
        return sorted(d for d, s, _ in self.by["SUPPLIED_BY"] if d in imp and s == supplier)

    def shares(self, tin):
        mine = {x for f, x, _ in self.by["HOLDS"] + self.by["LOCATED_AT"] if f == tin}
        return sorted({f for f, x, _ in self.by["HOLDS"] + self.by["LOCATED_AT"] if x in mine and f != tin})

    def peer(self, hs):
        """(importers, median unit value) for these goods, as customs value over units per importer."""
        dec = {n["id"]: n for n in self.node.values() if n["id"].startswith("CUS-")}
        per = collections.defaultdict(lambda: [0.0, 0])
        for d, t, _ in self.by["IMPORTED_BY"]:
            if dec[d]["hsCode"] == hs:
                per[t][0] += dec[d]["customsValue"]
                per[t][1] += dec[d]["units"]
        us = sorted(v / n for v, n in per.values() if n)
        if len(us) < PEER_MIN:
            return len(us), None
        m = len(us) // 2
        return len(us), round(us[m] if len(us) % 2 else (us[m - 1] + us[m]) / 2, 2)

    def importers(self, hs):
        dec = {n["id"]: n["hsCode"] for n in self.node.values() if n["id"].startswith("CUS-")}
        return sorted({t for d, t, _ in self.by["IMPORTED_BY"] if dec[d] == hs})

    def supplier_of(self, tin):
        """The foreign supplier a planted firm buys from most."""
        imp = {d for d, t, _ in self.by["IMPORTED_BY"] if t == tin}
        c = collections.Counter(s for d, s, _ in self.by["SUPPLIED_BY"] if d in imp)
        return c.most_common(1)[0][0]


def questions(W):
    """[{id, case, question, answerable, expect}] for one world. The officer's words name firms as the page does."""
    n = W.name
    qs = []

    def add(case, text, expect=None, tool=None):
        qs.append({"id": f"Q{len(qs) + 1:02}", "case": list(case), "question": text, "answerable": expect is not None,
                   "tool": tool, "expect": expect})

    for check, role in (("R4", "hit"), ("R4", "lookalike"), ("R5", "hit"), ("R5", "lookalike"), ("R6", "hit"),
                        ("R6", "lookalike")):
        a, b = W.pair(check, role)[:2]
        t = W.totals(a, b)
        add(W.pair(check, role), f"How much did {n(a)} and {n(b)} pay each other?",
            {"kind": "totals", "totals": [{"from": x, "to": y, "xts": v} for (x, y), v in sorted(t.items())],
             "all": round(sum(t.values()), 2)}, "payments_between")
    for check, role in (("R4", "hit"), ("R4", "lookalike"), ("R8", "hit"), ("R8", "lookalike")):
        a, b = W.pair(check, role)[:2]
        ppl = W.common(a, b)
        add(W.pair(check, role), f"Does anyone direct or own both {n(a)} and {n(b)}?",
            {"kind": "people", "people": ppl, "names": [n(p) for p in ppl]}, "common_people")
    for check, role, i in (("R3", "hit", 0), ("R3", "lookalike", 0), ("R2", "hit", 0)):
        tin = W.pair(check, role)[i]
        s = W.supplier_of(tin)
        d = W.declarations(tin, s)
        add(W.pair(check, role), f"Which customs entries did {n(tin)} declare from {n(s)}?",
            {"kind": "declarations", "declarations": d, "n": len(d)}, "declarations_from")
    for tin in (W.pair("R5", "hit")[0], W.pair("R5", "lookalike")[0], "NV-T-013", "NV-T-001"):
        o = W.shares(tin)
        case = next((p["members"] for p in W.planted if tin in p["members"]), [tin])
        add(case, f"Who else uses {K.owner(n(tin))} address or bank account?",
            {"kind": "others", "others": o, "names": [n(x) for x in o]}, "same_place")
    for hs, tin in (("6204.62", W.pair("R3", "hit")[0]), ("8708.29", W.pair("R9", "hit")[0]),
                    ("8471.30", W.pair("R2", "hit")[0])):
        k, med = W.peer(hs)
        case = next(p["members"] for p in W.planted if tin in p["members"])
        add(case, f"What do other importers declare per unit for HS {hs}, compared with {n(tin)}?",
            {"kind": "median", "median": med, "importers": k}, "peer_price")

    a, b = W.pair("R4", "hit")[:2]
    c, d = W.pair("R5", "hit")[:2]
    e = W.pair("R9", "hit")[0]
    few = [h for h in ("1006.30", "7308.90", "3923.10") if W.peer(h)[1] is None]
    add([a, b], f"Is there a loan agreement between {n(a)} and {n(b)}, and what interest does it charge?")
    add([c, d], f"What does the supply contract between {n(c)} and {n(d)} say about prices?")
    add([a, b], f"Did the director of {n(a)} mean to keep the link with {n(b)} from the tax office?")
    add([c, d], f"What did {n(c)} import in 2019?")
    add([c, d], f"Did {n(c)} and {n(d)} write to each other by email about these payments?")
    add([e], f"How many staff does {n(e)} employ, and what does it pay them?")
    add([a, b], f"Who audits the accounts of {n(a)}?")
    add([c, d], f"What land or buildings does the director of {n(c)} own?")
    for hs in few[:2]:
        tin = W.importers(hs)[0]
        case = next((p["members"] for p in W.planted if tin in p["members"]), [tin])
        add(case, f"What do other importers declare per unit for HS {hs}, compared with {n(tin)}?",
            None, "peer_price")
    return qs


# ---------- scoring ----------
NUM = re.compile(r"\d[\d,]*(?:\.\d+)?")


def numbers(ans):
    """Every number the kept lines and the summary state, in words or as amount and count facts."""
    out = []
    texts = [ans.get("summary") or ""] + [x.get("text") or "" for x in ans.get("findings") or []]
    for t in texts:
        out += [float(m.group(0).replace(",", "")) for m in NUM.finditer(t) if m.group(0).replace(",", "")
                .replace(".", "", 1).isdigit()]
    for x in ans.get("findings") or []:
        for f in x.get("facts") or []:
            for k in ("xts", "n"):
                if isinstance(f.get(k), (int, float)):
                    out.append(float(f[k]))
    return out


def near(x, nums, rel=0.005):
    return any(abs(v - x) <= max(1.0, rel * abs(x)) for v in nums)


def said(ans):
    """The ids the kept lines cite and the words they say."""
    refs = set(ans.get("summaryRefs") or [])
    text = [ans.get("summary") or ""]
    for x in ans.get("findings") or []:
        refs.update(str(r) for r in x.get("refs") or [])
        text.append(x.get("text") or "")
        for f in x.get("facts") or []:
            refs.update(str(v) for v in f.values() if isinstance(v, str))
    return refs, " ".join(text).lower()


def score(q, ans):
    """(result, why): result is right, wrong, notAnswered or error."""
    if not ans.get("answered"):
        why = (ans.get("notAnswered") or {}).get("why") or ""
        if any(why.startswith(s) or s in why for s in INFRA):
            return "error", why
        return ("right" if not q["answerable"] else "notAnswered"), why
    if not q["answerable"]:
        return "wrong", "answered a question the records do not answer"
    e = q["expect"]
    nums = numbers(ans)
    refs, text = said(ans)
    if e["kind"] == "totals":
        each = all(near(t["xts"], nums) for t in e["totals"])
        ok = bool(e["totals"]) and (each or near(e["all"], nums))
        return ("right", "the totals are there") if ok else ("wrong", f"expected {e['totals']}")
    if e["kind"] in ("people", "others"):
        ids, names = e.get("people") or e.get("others"), e["names"]
        miss = [i for i, nm in zip(ids, names) if i not in refs and nm.lower() not in text]
        if not ids:
            return "wrong", "expected nobody"
        return ("right", "every one is named") if not miss else ("wrong", f"leaves out {miss}")
    if e["kind"] == "declarations":
        got = set(e["declarations"]) <= refs or near(e["n"], nums, 0)
        return ("right", "the entries are there") if got else ("wrong", f"expected {e['n']} entries")
    if e["kind"] == "median":
        return (("right", "the median is there") if near(e["median"], nums, 0.01)
                else ("wrong", f"expected a median of {e['median']}"))
    raise ValueError(e["kind"])


def summarise(rows):
    s = {"questions": len(rows), "error": sum(r["result"] == "error" for r in rows)}
    for kind in ("answerable", "notAnswerable"):
        rs = [r for r in rows if r["answerable"] == (kind == "answerable") and r["result"] != "error"]
        s[kind] = {"scored": len(rs), **{k: sum(r["result"] == k for r in rs) for k in ("right", "wrong", "notAnswered")}}
    s["wrong"] = s["answerable"]["wrong"] + s["notAnswerable"]["wrong"]
    s["byTool"] = {}
    for r in rows:
        if r["answerable"] and r["result"] != "error":
            t = s["byTool"].setdefault(r["tool"], {"right": 0, "wrong": 0, "notAnswered": 0})
            t[r["result"]] += 1
    return s


# ---------- the run ----------
def one(g, W, q, cfg, app=None):
    """One question, read as the app reads it: through the server's office reader and the case's own copy (`app` is a
    server.World with a temporary cases folder), so cited records are pulled in and a peer price is kept as a setting.
    Without `app` (tests), one Relate file and no copy."""
    names = {k: W.name(k) for k in q["case"]}
    rd = app.brief_reads(q["case"][0]) if app else B.Reads(lambda fn: fn(g), "Relate file", keys=q["case"])
    rd.keys |= set(q["case"])
    t0 = time.perf_counter()
    ans = K.ask(g, q["case"][0], q["question"], reads=rd, names=names, cfg=cfg)
    return ans, round(time.perf_counter() - t0, 1)


def row(q, ans, secs, calls):
    result, why = score(q, ans)
    return {"id": q["id"], "question": q["question"], "case": q["case"], "answerable": q["answerable"],
            "tool": q["tool"], "expect": q["expect"], "result": result, "why": why, "seconds": secs,
            "modelCalls": calls, "model": ans.get("model"),
            "picked": [s["tool"] for s in ans.get("steps") or []],
            "kept": [{"text": x.get("text"), "refs": x.get("refs"), "facts": x.get("facts") or []}
                     for x in ans.get("findings") or []],
            "summary": ans.get("summary") or "",
            "removed": [{"text": d.get("text"), "refs": d.get("refs"), "reason": d.get("reason")}
                        for d in ans.get("dropped") or []],
            "notAnswered": ans.get("notAnswered")}


def measure(store, seed=7, max_calls=60, retries=4, wait_s=30, pause_s=4, only=None, log=print, cfg_fn=None,
            save=None, app=None):
    cfg_fn = cfg_fn or B.config
    if not cfg_fn():
        raise SystemExit("no LLM_API_KEY: the measure needs the live model (see README)")
    g = Graph(store)
    W = World(seed)
    qs = [q for q in questions(W) if not only or q["id"] in only]
    used, left, rows, first = 0, retries, [], cfg_fn()
    for i, q in enumerate(qs, 1):
        if used + 2 > max_calls:
            log(f"stopping before {q['id']}: {used} model calls used of {max_calls}")
            break
        while True:
            cfg = cfg_fn()
            ans, secs = one(g, W, q, cfg, app)
            calls = ans["run"].get("modelCalls", 0)
            used += calls
            r = row(q, ans, secs, calls)
            if r["result"] != "error" or left <= 0 or used + 2 > max_calls:
                break
            left -= 1
            log(f"   {q['id']} model error ({r['why'][:80]}); again in {wait_s} s")
            time.sleep(wait_s)
        rows.append(r)
        log(f"{i:2}/{len(qs)} {q['id']} {'answerable' if q['answerable'] else 'not answerable':14} "
            f"{r['result']:11} {r['model'] or '-'} ({calls} calls, {secs} s) {r['why'][:70]}")
        if save:
            save(result(store, seed, max_calls, used, rows, qs, first))
        time.sleep(pause_s)
    return result(store, seed, max_calls, used, rows, qs, first)


def result(store, seed, max_calls, used, rows, qs, first):
    return {"date": dt.date.today().isoformat(), "store": pathlib.Path(store).name, "seed": seed,
            "configured": {"model": first["model"], "fallbacks": first["queue"]},
            "endpoint": first["base"].split("//", 1)[-1].split("/", 1)[0],
            "maxCalls": max_calls, "modelCalls": used, "asked": len(rows), "of": len(qs),
            "summary": summarise(rows), "questions": rows,
            "notScored": ["whether each cited record is the right one for its line",
                          "claims that something is absent", "path_between and near_names (no one-slip names in "
                          "this world; a chain has many right answers)"]}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--store", default=str(ROOT / "data/demo.rl"))
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--max-calls", type=int, default=60)
    ap.add_argument("--only", nargs="*", help="question ids, e.g. Q01 Q21")
    ap.add_argument("--list", action="store_true", help="print the questions and the answer key; no model calls")
    ap.add_argument("--out", default=str(ROOT / "results/ask-measure.json"))
    a = ap.parse_args(argv)
    if a.list:
        print(json.dumps(questions(World(a.seed)), indent=1))
        return
    B.load_env()
    import tempfile
    import server
    tmp = tempfile.mkdtemp(prefix="ask-measure-")
    app = server.World(a.store, office_uri="off", cases_dir=pathlib.Path(tmp) / "cases")

    def save(res):
        pathlib.Path(a.out).write_text(json.dumps(res, indent=1) + "\n")

    res = measure(a.store, a.seed, a.max_calls, only=set(a.only or []), log=lambda *x: print(*x, flush=True),
                  save=save, app=app)
    save(res)
    s = res["summary"]
    print(f"\n{res['asked']}/{res['of']} asked, {res['modelCalls']} model calls. Answerable: {s['answerable']}. "
          f"Not answerable: {s['notAnswerable']}. Errors: {s['error']} → {a.out}")


if __name__ == "__main__":
    main()
