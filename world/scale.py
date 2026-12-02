"""The same nine planted cases hidden in a bigger ordinary economy: build a world per seed, run the nine checks on
Relate, and count what they catch. Reads planted.json (the answer key) to score; the app and the agent never do.

    python -m world.scale --firms 2000 --seeds 7 11 23 31 47
    python -m world.scale --firms 2000 --seeds 7 --json scale.json
"""

import argparse
import json
import pathlib
import shutil
import statistics
import tempfile
import time

import relate

from checks.run import run
from world.generate import build, write
from world.usualpick import reach


def one(seed, firms, where):
    w = build(seed, firms)
    tm = {}
    out = pathlib.Path(where) / f"w{seed}.rl"
    write(w, out, tm).close()
    db = relate.connect(str(out), read_only=True)
    n = list(db.execute("MATCH (n) RETURN count(n) AS n"))[0]["n"]
    m = list(db.execute("MATCH ()-[r]->() RETURN count(r) AS n"))[0]["n"]
    t0 = time.perf_counter()
    hits = run(db)
    tm["checks"] = time.perf_counter() - t0
    got = {(h["check"], tuple(h["members"])) for h in hits}
    want = {(p["check"], tuple(p["members"])) for p in w.planted if p["role"] == "hit"}
    look = {(p["check"], tuple(p["members"])) for p in w.planted if p["role"] == "lookalike"}
    flagged = {x for h in hits for x in h["members"]}
    db.close()
    shutil.rmtree(out) if out.is_dir() else out.unlink()
    return {"seed": seed, "firms": len(w.nodes["Taxpayer"]), "nodes": n, "links": m,
            "loadS": round(tm["load"], 2), "deriveS": round(tm["derive"], 2), "checksS": round(tm["checks"], 3),
            "planted": len(want), "caught": len(want & got), "lookalikes": len(look), "lookalikesFlagged": len(look & got),
            "otherFlags": len(got - want), "firmsFlagged": len(flagged),
            "proofRecords": sum(len(h["refs"]) for h in hits), "background": getattr(w, "stats", {}),
            "usualPick": reach(w, len(flagged), seed)}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--firms", type=int, default=2000)
    ap.add_argument("--seeds", type=int, nargs="+", default=[7, 11, 23, 31, 47])
    ap.add_argument("--json", help="also write the rows here")
    a = ap.parse_args(argv)
    rows = []
    with tempfile.TemporaryDirectory() as d:
        for s in a.seeds:
            r = one(s, a.firms, d)
            rows.append(r)
            print(f"seed {s:>3}: {r['firms']:,} firms, {r['nodes']:,} nodes, {r['links']:,} links | load {r['loadS']} s, "
                  f"derive {r['deriveS']} s, nine checks {r['checksS']} s | caught {r['caught']}/{r['planted']}, "
                  f"lookalikes flagged {r['lookalikesFlagged']}/{r['lookalikes']}, other flags {r['otherFlags']}, "
                  f"{r['firmsFlagged']} of {r['firms']:,} firms flagged", flush=True)
    med = {k: statistics.median(r[k] for r in rows) for k in ("loadS", "deriveS", "checksS")}
    print(f"{len(rows)} seeds: caught {sum(r['caught'] for r in rows)}/{sum(r['planted'] for r in rows)}, "
          f"lookalikes flagged {sum(r['lookalikesFlagged'] for r in rows)}/{sum(r['lookalikes'] for r in rows)}, "
          f"other flags {sum(r['otherFlags'] for r in rows)}; median load {med['loadS']} s, derive {med['deriveS']} s, "
          f"nine checks {med['checksS']} s")
    if rows and rows[0]["background"]:
        print("background, seed", rows[0]["seed"], json.dumps(rows[0]["background"]))
    if a.json:
        pathlib.Path(a.json).write_text(json.dumps(rows, indent=1))


if __name__ == "__main__":
    main()
