"""Measure the case agent: brief the live model on the planted cases, their lawful lookalikes and a few ordinary firms,
and count what it claimed, what the checker kept and dropped, and whom it wrongly put a question to.

    python -m agent.measure                     # demo world (data/demo.rl, seed 7); needs LLM_API_KEY in .env
    python -m agent.measure --ordinary 4 --out results/agent-measure.json

One brief per firm: the first firm of each of the 9 planted cases, the first firm of each of the 9 lookalikes (the same
pattern, but declared or within lawful bounds) and a seeded draw of ordinary firms no check flags. Which firm is which
comes from rebuilding the world for the seed in memory, as the self-check does; the agent never sees it.

A firm "raises a question" when the brief says so (`raises_question`), or, if the model left that out, when its
"What to ask the firm" part is not empty. A lookalike or ordinary firm that raises a question is counted as wrongly
put to the firm. A brief that fell back to the offline briefing (every model busy) is retried within the budget, then
counted as not answered and left out of the model's counts. The key is read from .env and never printed or written.
"""

import argparse
import datetime as dt
import json
import pathlib
import random
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from agent import brief as B  # noqa: E402
from agent.facts import check_lines  # noqa: E402
from agent.graph import Graph  # noqa: E402
from tracelink.selfcheck import expected, fingerprint  # noqa: E402

GROUPS = ("case", "lookalike", "ordinary")


def pick(g, seed, n_ordinary):
    """[(tin, group, check)] for the planted cases, the lookalikes and a seeded draw of ordinary firms."""
    have = fingerprint(g.db)
    want, planted = expected(seed, have["labels"]["Taxpayer"])
    if want != have:
        raise SystemExit(f"the store is not the seed-{seed} world; pass the seed it was built with")
    firms = [(p["members"][0], "case" if p["role"] == "hit" else "lookalike", p["check"]) for p in planted]
    firms.sort(key=lambda f: (GROUPS.index(f[1]), f[2]))
    busy = {m for p in planted for m in p["members"]} | {m for h in g.hits() for m in h["members"]}
    rest = [t["id"] for t in g.taxpayers() if t["id"] not in busy]
    firms += [(t, "ordinary", None) for t in sorted(random.Random(seed).sample(rest, min(n_ordinary, len(rest))))]
    return firms


def raises(b):
    rq = b.get("raisesQuestion")
    return rq if isinstance(rq, bool) else bool(b.get("ask"))


def drop_kind(d):
    if d.get("wrongFact"):
        return "wrongFact"
    return "unknownRecord" if d.get("unknownRefs") else "noRecord"


def one(g, tin, budget, wait_s):
    """One live brief; a fallback to offline (every model busy) is retried while the shared budget lasts."""
    tries = 0
    while True:
        t0 = time.perf_counter()
        b = B.brief(g, tin)
        secs = round(time.perf_counter() - t0, 1)
        tries += 1
        if b["mode"] == "agent" or budget["left"] <= 0:
            return b, secs, tries
        budget["left"] -= 1
        time.sleep(wait_s)


def row(tin, group, check, b, secs, tries):
    r = {"tin": tin, "group": group, "check": check, "answered": b["mode"] == "agent", "tries": tries, "seconds": secs}
    if not r["answered"]:
        return {**r, "note": b.get("note", "")[:200]}
    drops = [drop_kind(d) for d in b["dropped"]]
    return {**r, "model": b["model"], "notAnswering": [t["model"] for t in b.get("tried") or []],
            "toolCalls": len(b["steps"]), "claims": b["checked"]["claims"], "facts": b["checked"]["facts"],
            "kept": b["checked"]["kept"], "dropped": {k: drops.count(k) for k in ("unknownRecord", "noRecord",
                                                                                   "wrongFact")},
            "droppedReasons": [d["reason"] for d in b["dropped"]],
            "droppedLines": [{**{k: d.get(k) for k in ("section", "text", "question", "refs", "facts", "reason")
                                 if d.get(k) is not None}, "kind": drop_kind(d)} for d in b["dropped"]],
            "raisesQuestion": raises(b), "saidSo": isinstance(b.get("raisesQuestion"), bool),
            "summaryText": b["summary"],
            "keptLines": [{"section": k, "text": x.get("text") or x.get("question"), "refs": x["refs"],
                           "facts": x.get("facts") or []}
                          for k in ("findings", "may_say", "ask") for x in b[k]],
            "findings": len(b["findings"]), "asks": len(b["ask"])}


def rescore(res, g):
    """Run today's fact check again over a stored run's lines, without the model: lines kept stay candidates, and lines
    removed for a wrong fact are checked again (a record that does not exist stays removed). The model's own
    `raises_question` is not changed. Used when the checker is fixed after a run."""
    floor = g.params.get("floor")
    for r in res["firms"]:
        if not r["answered"]:
            continue
        old = r["droppedLines"]
        fixed = [d for d in old if line_kind(d) != "wrongFact"]
        lines = r["keptLines"] + [d for d in old if line_kind(d) == "wrongFact"]
        why, n_facts = check_lines(g, lines, floor)
        r["keptLines"] = [x for x, w in zip(lines, why) if not w]
        r["droppedLines"] = fixed + [{**x, "reason": w, "kind": "wrongFact"} for x, w in zip(lines, why) if w]
        r["droppedReasons"] = [d["reason"] for d in r["droppedLines"]]
        kinds = [line_kind(d) for d in r["droppedLines"]]
        r["dropped"] = {k: kinds.count(k) for k in ("unknownRecord", "noRecord", "wrongFact")}
        r["kept"] = len(r["keptLines"])
        r["findings"] = sum(x["section"] == "findings" for x in r["keptLines"])
        r["asks"] = sum(x["section"] == "ask" for x in r["keptLines"])
    res["summary"] = summarise(res["firms"])
    res["rescored"] = dt.date.today().isoformat()
    return res


def line_kind(d):
    """A stored removed line's kind (older files carry only the reason)."""
    if d.get("kind"):
        return d["kind"]
    if d["reason"] == "it cites no record":
        return "noRecord"
    return "unknownRecord" if d["reason"].endswith("not in the store") else "wrongFact"


def summarise(rows):
    ans = [r for r in rows if r["answered"]]
    tot = lambda k: sum(r[k] for r in ans)  # noqa: E731
    s = {"firms": len(rows), "answered": len(ans), "notAnswered": len(rows) - len(ans),
         "claims": tot("claims"), "kept": tot("kept"),
         "dropped": {k: sum(r["dropped"][k] for r in ans) for k in ("unknownRecord", "noRecord", "wrongFact")},
         "models": sorted({r["model"] for r in ans}),
         "modelAnswered": {m: sum(r["model"] == m for r in ans) for m in sorted({r["model"] for r in ans})}}
    for grp in GROUPS:
        a = [r for r in ans if r["group"] == grp]
        s[grp] = {"firms": sum(r["group"] == grp for r in rows), "answered": len(a),
                  "raisedQuestion": sum(r["raisesQuestion"] for r in a)}
    s["casesQuestioned"] = s["case"]["raisedQuestion"]
    s["wronglyQuestioned"] = s["lookalike"]["raisedQuestion"] + s["ordinary"]["raisedQuestion"]
    return s


def measure(store, seed=7, n_ordinary=4, retries=10, wait_s=20, pause_s=3, log=print):
    cfg = B.config()
    if not cfg:
        raise SystemExit("no LLM_API_KEY: the measure needs the live model (see README)")
    g = Graph(store)
    firms = pick(g, seed, n_ordinary)
    budget = {"left": retries}
    rows = []
    for i, (tin, group, check) in enumerate(firms, 1):
        if i > 1:
            time.sleep(pause_s)          # stay under the free tier's requests-per-minute
        b, secs, tries = one(g, tin, budget, wait_s)
        r = row(tin, group, check, b, secs, tries)
        rows.append(r)
        if r["answered"]:
            log(f"{i:2}/{len(firms)} {tin} {group:9} {check or '':3} {r['model']}: {r['claims']} claims, {r['kept']} kept, "
                f"dropped {sum(r['dropped'].values())}, question {'yes' if r['raisesQuestion'] else 'no'} ({secs} s)")
        else:
            log(f"{i:2}/{len(firms)} {tin} {group:9} not answered")
    return {"date": dt.date.today().isoformat(), "store": pathlib.Path(store).name, "seed": seed,
            "configured": {"model": cfg["model"], "fallbacks": cfg["queue"]}, "endpoint": host(cfg["base"]),
            "retryBudget": retries, "summary": summarise(rows), "firms": rows}


def host(base):
    """The endpoint's host only (no path, no key)."""
    return base.split("//", 1)[-1].split("/", 1)[0]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--store", default=str(ROOT / "data/demo.rl"))
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--ordinary", type=int, default=4)
    ap.add_argument("--retries", type=int, default=10, help="offline fallbacks retried, in all")
    ap.add_argument("--out", default=str(ROOT / "results/agent-measure.json"))
    ap.add_argument("--rescore", metavar="FILE", help="no model: check a stored run's lines again with today's checker")
    a = ap.parse_args(argv)
    if a.rescore:
        res = rescore(json.loads(pathlib.Path(a.rescore).read_text()), Graph(a.store))
    else:
        res = measure(a.store, a.seed, a.ordinary, a.retries)
    pathlib.Path(a.out).write_text(json.dumps(res, indent=1) + "\n")
    s = res["summary"]
    print(f"\n{s['answered']}/{s['firms']} briefs answered by {', '.join(s['models']) or 'no model'}: "
          f"{s['claims']} claims, {s['kept']} kept, dropped {s['dropped']}; planted cases questioned "
          f"{s['casesQuestioned']}/{s['case']['answered']}, lookalikes or ordinary firms wrongly questioned "
          f"{s['wronglyQuestioned']}/{s['lookalike']['answered'] + s['ordinary']['answered']} → {a.out}")


if __name__ == "__main__":
    main()
