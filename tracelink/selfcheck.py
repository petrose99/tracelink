"""Self-check: open the store read-only, run the nine checks on Relate, confirm each planted case is caught and
nothing else fires, print the timings and 'ready'.

    python -m tracelink.selfcheck                      # data/demo.rl, seed 7
    python -m tracelink.selfcheck /tmp/big.rl --seed 11
    python -m tracelink.selfcheck --json               # the result as JSON

The answer key does not come from a file. The store holds no hint of what was planted, so the self-check rebuilds
the world for the seed in memory (world/generate.py, a tenth of a second) and takes the expected cases from it. It
first compares the store's record counts with that rebuilt world, so a store from another seed or size is reported
as such, not as missed cases. Exit code 0 means ready, 1 means not.
"""

import argparse
import json
import pathlib
import sys
import time

import relate

ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from checks.run import IDS, load, params, run  # noqa: E402
from world.generate import BASE_FIRMS, DERIVE, build  # noqa: E402


def _one(db, q, p=None):
    return list(db.execute(q, p or {}))[0]


def fingerprint(db):
    """Record counts per label and the count of recorded (not derived) links, as the store holds them."""
    labels = {}
    for lab in ("Taxpayer", "Person", "ForeignParty", "ClearingAgent", "Address", "BankAccount", "Declaration",
                "Invoice", "Payment", "Return", "LedgerEntry"):
        labels[lab] = _one(db, f"MATCH (n:{lab}) RETURN count(n) AS n")["n"]
    recorded = _one(db, f"MATCH ()-[r]->() WHERE NOT type(r) IN {list(DERIVE) + list(LINKAGE)!r} RETURN count(r) AS n")["n"]
    return {"labels": labels, "links": recorded}


# The linkage stage's links (world/linkage.py): scored by Splink at build time, not records, and not rebuilt here.
LINKAGE = ("MAY_BE_SAME", "RESOLVES")


def expected(seed, firms, registers=False):
    """(fingerprint of the world the generator makes for this seed and size, its planted cases). With `registers`
    the world also has the register mess (world/registers.py); the matches over it are not rebuilt (no Splink at
    run time), only the records are compared."""
    w = build(seed, None if firms == BASE_FIRMS else firms, registers=registers)
    return {"labels": {k: len(v) for k, v in w.nodes.items()}, "links": len(w.links)}, w.planted


def expected_for(db, seed, have=None):
    """expected() for the world in `db`: the generator stamps on GraphMeta the size it was asked for and whether the
    register stage ran; older stores without the stamp are sized by their firm count."""
    have = have or fingerprint(db)
    meta = _one(db, "MATCH (g:GraphMeta) RETURN g.firms AS firms, g.registers AS registers")
    if meta["firms"] is not None:
        return expected(seed, meta["firms"], registers=bool(meta["registers"]))
    return expected(seed, have["labels"]["Taxpayer"])


def selfcheck(store, seed=7):
    """Run every step; returns a dict with each step's result and `ready`."""
    out = {"store": str(store), "seed": seed, "steps": [], "problems": []}
    step = out["steps"].append
    t_all = time.perf_counter()

    t0 = time.perf_counter()
    db = relate.connect(str(store), read_only=True)
    nodes = _one(db, "MATCH (n) RETURN count(n) AS n")["n"]
    links = _one(db, "MATCH ()-[r]->() RETURN count(r) AS n")["n"]
    step({"step": "open", "ms": _ms(t0), "nodes": nodes, "links": links})

    t0 = time.perf_counter()
    try:
        db.execute("CREATE (:SelfCheck {at: 1})")
        refused = False
    except Exception as e:  # Relate raises on any write to a read-only connection
        refused = True
        reason = type(e).__name__
    step({"step": "writes refused", "ms": _ms(t0), "ok": refused, "error": reason if refused else None})
    if not refused:
        out["problems"].append("the store accepted a write on a read-only connection")

    t0 = time.perf_counter()
    have = fingerprint(db)
    firms = have["labels"]["Taxpayer"]
    want, planted = expected_for(db, seed, have)
    same = have["labels"] == want["labels"] and have["links"] == want["links"]
    step({"step": "answer key", "ms": _ms(t0), "ok": same, "firms": firms,
          "records": sum(have["labels"].values()), "recordedLinks": have["links"]})
    if not same:
        diff = {k: [have["labels"].get(k), v] for k, v in want["labels"].items() if have["labels"].get(k) != v}
        if have["links"] != want["links"]:
            diff["links"] = [have["links"], want["links"]]
        out["problems"].append(f"the store is not the seed-{seed} world with {firms:,} firms "
                               f"(store vs seed: {json.dumps(diff)}); pass the seed it was built with")

    p = params(db)
    hits, per = [], []
    for iid in IDS:
        t0 = time.perf_counter()
        h = run(db, [iid])
        per.append({"check": iid, "title": load(iid)[0], "ms": _ms(t0), "hits": h})
        hits += h
    checks_ms = round(sum(c["ms"] for c in per), 1)
    step({"step": "nine checks", "ms": checks_ms, "params": p})

    got = {(h["check"], tuple(h["members"])) for h in hits}
    want_hits = {(x["check"], tuple(x["members"])) for x in planted if x["role"] == "hit"}
    looks = {(x["check"], tuple(x["members"])) for x in planted if x["role"] == "lookalike"}
    for c in per:
        mine = {k for k in want_hits if k[0] == c["check"]}
        c["expected"] = [list(k[1]) for k in sorted(mine)]
        c["caught"] = [list(k[1]) for k in sorted(mine & got)]
        c["other"] = [h["members"] for h in c["hits"] if (h["check"], tuple(h["members"])) not in want_hits]
        c["ok"] = len(c["caught"]) == len(mine) and not c["other"]
    out["checks"] = [{k: v for k, v in c.items() if k != "hits"} for c in per]
    missed = sorted(want_hits - got)
    other = sorted(got - want_hits)
    flagged_looks = sorted(looks & got)
    out["caught"], out["planted"] = len(want_hits & got), len(want_hits)
    out["lookalikesLeftAlone"], out["lookalikes"] = len(looks - got), len(looks)
    out["otherFlags"] = len(other)
    if same:
        for k in missed:
            out["problems"].append(f"{k[0]} missed its planted case {' + '.join(k[1])}")
        for k in flagged_looks:
            out["problems"].append(f"{k[0]} flagged the lawful lookalike {' + '.join(k[1])}")
        for k in other:
            if k not in looks:
                out["problems"].append(f"{k[0]} flagged {' + '.join(k[1])}, which was not planted")

    t0 = time.perf_counter()
    refs = sorted({r for h in hits for r in h["refs"]})
    found = {r["id"] for r in db.execute("MATCH (n) WHERE n.id IN $ids RETURN n.id AS id", {"ids": refs})}
    rest = [x for x in refs if x not in found]   # register rows are the source records behind DIRECTS/OWNS links
    if rest:
        found |= {r["id"] for r in db.execute(
            "MATCH ()-[r]->() WHERE r.sourcePk IN $ids RETURN DISTINCT r.sourcePk AS id", {"ids": rest})}
    lost = [r for r in refs if r not in found]
    uncited = [f"{h['check']} {' + '.join(h['members'])}" for h in hits if not h["refs"] or not h["why"]]
    step({"step": "cited records", "ms": _ms(t0), "ok": not lost and not uncited, "records": len(refs),
          "found": len(found)})
    if lost:
        out["problems"].append(f"{len(lost)} cited record(s) are not in the store: {', '.join(lost[:5])}")
    if uncited:
        out["problems"].append(f"finding(s) without records or reason: {', '.join(uncited)}")

    db.close()
    out["ms"] = _ms(t_all)
    out["checksMs"] = checks_ms
    out["ready"] = not out["problems"]
    return out


def _ms(t0):
    return round((time.perf_counter() - t0) * 1000, 1)


def report(r):
    """The result as the lines the command prints."""
    s = {x["step"]: x for x in r["steps"]}
    o, k, c = s["open"], s["answer key"], s["cited records"]
    w = s["writes refused"]
    key = f"answer key (seed {r['seed']})"
    lines = [f"Tracelink self-check · {r['store']}",
             f"  {'opened read-only':<24}{o['ms']:>8.1f} ms   {o['nodes']:,} nodes · {o['links']:,} links",
             f"  {'writes refused':<24}{w['ms']:>8.1f} ms   {'yes (' + w['error'] + ')' if w['ok'] else 'NO'}",
             f"  {key:<24}{k['ms']:>8.1f} ms   "
             + (f"store matches: {k['firms']:,} firms, {k['records']:,} records, {k['recordedLinks']:,} recorded links"
                if k["ok"] else "store does NOT match this seed")]
    for ch in r["checks"]:
        if ch["caught"] and ch["ok"]:
            what = "caught " + "; ".join(" + ".join(m) for m in ch["caught"])
        elif ch["ok"]:
            what = "nothing planted, nothing flagged"
        else:
            what = (f"caught {len(ch['caught'])}/{len(ch['expected'])}"
                    + (f", also flagged {'; '.join(' + '.join(m) for m in ch['other'])}" if ch["other"] else ""))
        lines.append(f"  {ch['check'] + ' ' + ('ok' if ch['ok'] else 'NO'):<24}{ch['ms']:>8.1f} ms   {what:<38} {ch['title']}")
    lines += [f"  {'cited records exist':<24}{c['ms']:>8.1f} ms   {c['found']:,} of {c['records']:,}",
              f"  planted cases caught {r['caught']}/{r['planted']} · lawful lookalikes left alone "
              f"{r['lookalikesLeftAlone']}/{r['lookalikes']} · other flags {r['otherFlags']}"]
    if r["ready"]:
        lines.append(f"ready · nine checks in {r['checksMs']:,.0f} ms · self-check {r['ms']:,.0f} ms")
    else:
        lines += [f"NOT ready: {p}" for p in r["problems"]]
    return lines


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("store", nargs="?", default=str(ROOT / "data" / "demo.rl"))
    ap.add_argument("--seed", type=int, default=7, help="the seed the store was built with (default 7, the demo)")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    if not pathlib.Path(a.store).exists():
        print(f"NOT ready: no store at {a.store} (build it: python world/generate.py --seed {a.seed} --out {a.store})")
        return 1
    r = selfcheck(a.store, a.seed)
    print(json.dumps(r, indent=1, default=str) if a.json else "\n".join(report(r)))
    return 0 if r["ready"] else 1


if __name__ == "__main__":
    sys.exit(main())
