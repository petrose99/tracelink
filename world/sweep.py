"""Seed sweep: the nine checks on many seeded worlds of the same size, with Relate timings, summed into one file.

Runs the same here (a small smoke) and on Kaggle (the full sweep, see world/kaggle_sweep.py):

    python -m world.sweep --seeds 1-40 --firms 2000 --out results/sweep.json
    python -m world.sweep --seeds 1-2 --firms 300 --out /tmp/sweep.json      # smoke

Each world is written by the seeded script (world/generate.py), loaded into a Relate store, and checked with
checks/*.cypher. The score uses the world's own list of planted cases; the app and the agent never see it.
The output holds counts and timings only, never which firms were planted.
"""

import argparse
import concurrent.futures as cf
import datetime as dt
import json
import os
import pathlib
import platform
import statistics
import sys
import tempfile
import time

from world.scale import one
from world.usualpick import LABEL, METHODS

SCHEMA = "tracelink.sweep/2"


def parse_seeds(text):
    out = []
    for part in str(text).split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            a, b = (int(x) for x in part.split("-", 1))
            out.extend(range(a, b + 1))
        else:
            out.append(int(part))
    if not out:
        raise ValueError("no seeds")
    return sorted(set(out))


def _one(args):
    seed, firms = args
    with tempfile.TemporaryDirectory() as d:
        r = one(seed, firms, d)
    r.pop("background", None)
    return r


def summarise(rows):
    def tot(k):
        return sum(r[k] for r in rows)

    def spread(k):
        v = [r[k] for r in rows]
        return {"median": round(statistics.median(v), 3), "min": min(v), "max": max(v)}

    return {
        "worlds": len(rows),
        "firmsScanned": tot("firms"),
        "nodes": spread("nodes"),
        "links": spread("links"),
        "planted": tot("planted"),
        "caught": tot("caught"),
        "lookalikes": tot("lookalikes"),
        "lookalikesFlagged": tot("lookalikesFlagged"),
        "otherFlags": tot("otherFlags"),
        "firmsFlagged": tot("firmsFlagged"),
        "proofRecords": tot("proofRecords"),
        "worldsAllCaughtNothingElse": sum(
            1 for r in rows if r["caught"] == r["planted"] and r["lookalikesFlagged"] == 0 and r["otherFlags"] == 0),
        "loadS": spread("loadS"),
        "deriveS": spread("deriveS"),
        "checksS": spread("checksS"),
        "usualPick": {m: {"label": LABEL[m],
                          "picked": sum(r["usualPick"]["n"] for r in rows),
                          "reached": sum(r["usualPick"][m]["reached"] for r in rows),
                          "allFirms": sum(r["usualPick"][m]["allFirms"] for r in rows),
                          "plantedFirmsPicked": sum(r["usualPick"][m]["plantedFirmsPicked"] for r in rows)}
                      for m in METHODS},
    }


def sweep(seeds, firms, workers=1, say=print):
    rows = []
    jobs = [(s, firms) for s in seeds]
    t0 = time.perf_counter()
    if workers <= 1:
        it = map(_one, jobs)
        ex = None
    else:
        ex = cf.ProcessPoolExecutor(workers)
        it = ex.map(_one, jobs)
    try:
        for r in it:
            rows.append(r)
            say(f"seed {r['seed']:>3}: {r['firms']:,} firms, {r['nodes']:,} nodes | load {r['loadS']} s, derive "
                f"{r['deriveS']} s, nine checks {r['checksS']} s | caught {r['caught']}/{r['planted']}, lookalikes "
                f"flagged {r['lookalikesFlagged']}/{r['lookalikes']}, other {r['otherFlags']}")
    finally:
        if ex:
            ex.shutdown()
    wall = time.perf_counter() - t0
    try:
        import importlib.metadata as md
        relate_v = md.version("relate-db")
    except Exception:  # pragma: no cover
        relate_v = "?"
    return {
        "schema": SCHEMA,
        "config": {"seeds": seeds, "firms": firms, "workers": workers},
        "env": {"python": platform.python_version(), "relate": relate_v, "machine": platform.machine(),
                "cores": os.cpu_count(), "host": "kaggle" if os.environ.get("KAGGLE_KERNEL_RUN_TYPE") else "local"},
        "at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "wallS": round(wall, 1),
        "summary": summarise(rows),
        "rows": sorted(rows, key=lambda r: r["seed"]),
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--seeds", default="1-40", help="e.g. 1-40 or 7,11,23")
    ap.add_argument("--firms", type=int, default=2000)
    ap.add_argument("--workers", type=int, default=1, help="worlds built at once (each needs ~1.5 GB at 2,000 firms)")
    ap.add_argument("--out", default="results/sweep.json")
    a = ap.parse_args(argv)
    res = sweep(parse_seeds(a.seeds), a.firms, a.workers)
    s = res["summary"]
    print(f"{s['worlds']} worlds, {s['firmsScanned']:,} firms: caught {s['caught']}/{s['planted']}, lookalikes flagged "
          f"{s['lookalikesFlagged']}/{s['lookalikes']}, other flags {s['otherFlags']}; median load {s['loadS']['median']} s, "
          f"derive {s['deriveS']['median']} s, nine checks {s['checksS']['median']} s; wall {res['wallS']} s")
    print("usual audit pick, same number of firms as the worklist: " + "; ".join(
        f"{u['label'].lower()} reaches {u['reached']}/{s['planted']}" for u in s["usualPick"].values()))
    out = pathlib.Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(res, indent=1) + "\n")
    print("wrote", out)
    return 0 if s["caught"] == s["planted"] else 1


if __name__ == "__main__":
    sys.exit(main())
