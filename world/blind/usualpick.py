"""The usual audit pick on the blind worlds: the four ways a tax office often chooses firms without linked records
(world/usualpick.py, unchanged), run on the five blind economies (seeds 201–205) with the same blind plants, and
counted against the same 100 schemes and 100 lawful lookalikes as the nine checks.

    python -m world.blind.usualpick --out /tmp/blind [--key /tmp/blind-key.json] [--json results/blind-usualpick.json]
    python -m world.blind.usualpick --seeds 301-305 --planter world.blind.plants_b --blind results/blind-2.json \
        --out /tmp/blind2 --key /tmp/blind2-key.json --json results/blind-2-usualpick.json      # blind run 2

Each world is rebuilt in memory (build + plant are seeded, so the plants are the sealed ones; with --key the rebuilt
plants are compared with the sealed key and any difference stops the run). The pick size in each world is the number
of firms the nine checks question there (their .rl in --out is reused, or written if missing). A scheme is reached
when the pick holds at least one of its firms: the same generous rule as the self-test, and looser than the checks'
own "caught" (a multi-firm scheme needs two of its firms in one result). So the checks are shown both ways.
"""

import argparse
import json
import pathlib
import statistics
import time

from world.blind.grade import FAMILIES, FIRMS, parse_seeds, planter_of
from world.usualpick import LABEL, METHODS, own_records, picks


def tally(plants, chosen):
    """Per method: schemes reached (any firm in the pick), lookalikes picked, per family."""
    out = {}
    for m, firms in chosen.items():
        fam = {f: {"schemes": 0, "lookalikes": 0} for f in FAMILIES}
        for p in plants:
            if set(p["members"]) & firms:
                fam[p["family"]]["schemes" if p["role"] == "scheme" else "lookalikes"] += 1
        out[m] = {"schemes": sum(v["schemes"] for v in fam.values()),
                  "lookalikes": sum(v["lookalikes"] for v in fam.values()), "families": fam}
    return out


def checks_reach(plants, flagged):
    """The checks under the same generous rule: a scheme is reached when any of its firms is questioned."""
    return tally(plants, {"checks": flagged})["checks"]


def one(seed, out, sealed=None, firms=FIRMS, planter="world.blind.plants_a"):
    import relate

    from checks.run import run
    from world.generate import build, write
    plant = planter_of(planter)
    t0 = time.perf_counter()
    w = build(seed, firms)
    key = plant(w, seed)
    if sealed is not None and json.dumps(key, sort_keys=True) != json.dumps(sealed, sort_keys=True):
        raise SystemExit(f"seed {seed}: rebuilt plants differ from the sealed key")
    rl = pathlib.Path(out) / f"w{seed}.rl"
    if not rl.exists():
        rl.parent.mkdir(parents=True, exist_ok=True)
        write(w, rl).close()
    db = relate.connect(str(rl), read_only=True)
    hits = run(db)
    db.close()
    flagged = {x for h in hits for x in h["members"]}
    chosen, focus = picks(w, len(flagged), seed)
    plant_firms = {x for p in key for x in p["members"]}
    money_in = own_records(w)[0]
    everyone = [t["id"] for t in w.nodes["Taxpayer"]]
    return {"seed": seed, "n": len(flagged), "focusSector": focus, "seconds": round(time.perf_counter() - t0),
            "checks": checks_reach(key, flagged), "methods": tally(key, chosen),
            # the planter's firms carry the arrangement's money on top of ordinary trade: say how much bigger they are
            "plantFirms": len(plant_firms), "allFirms": len(everyone),
            "plantFirmsPicked": {m: len(c & plant_firms) for m, c in chosen.items()},
            "medianMoneyIn": {"plantFirms": round(statistics.median(money_in[f] for f in plant_firms)),
                              "otherFirms": round(statistics.median(money_in[f] for f in everyone
                                                                    if f not in plant_firms))}}


def combine(worlds, blind=None):
    def add(get):
        res = {"schemes": 0, "lookalikes": 0, "families": {f: {"schemes": 0, "lookalikes": 0} for f in FAMILIES}}
        for wd in worlds:
            x = get(wd)
            res["schemes"] += x["schemes"]
            res["lookalikes"] += x["lookalikes"]
            for f, v in x["families"].items():
                for k in ("schemes", "lookalikes"):
                    res["families"][f][k] += v[k]
        return res

    summary = {"picked": sum(wd["n"] for wd in worlds), "schemes": 100, "lookalikes": 100,
               "plantFirms": sum(wd["plantFirms"] for wd in worlds), "allFirms": sum(wd["allFirms"] for wd in worlds),
               "plantFirmsPicked": {m: sum(wd["plantFirmsPicked"][m] for wd in worlds) for m in METHODS},
               "medianMoneyInRatio": round(statistics.median(wd["medianMoneyIn"]["plantFirms"]
                                                             / wd["medianMoneyIn"]["otherFirms"] for wd in worlds), 1),
               "checksAnyFirm": add(lambda wd: wd["checks"]),
               "methods": {m: {"label": LABEL[m], **add(lambda wd, m=m: wd["methods"][m])} for m in METHODS}}
    if blind:
        s = blind["summary"]
        summary["checksCaught"] = {"schemes": s["caught"], "lookalikes": s["lookalikesFlagged"],
                                   "families": {f: {"schemes": v["caught"], "lookalikes": v["lookalikesFlagged"]}
                                                for f, v in s["families"].items()}}
    return summary


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", required=True, help="folder with (or for) the blind worlds' .rl stores")
    ap.add_argument("--key", help="the sealed answer key, to confirm the rebuilt plants are the same")
    ap.add_argument("--json", help="write the result here")
    ap.add_argument("--seeds", default="201-205", help="the blind worlds' seeds (run 1: 201-205, run 2: 301-305)")
    ap.add_argument("--planter", default="world.blind.plants_a", help="the planter's module")
    ap.add_argument("--blind", default="results/blind.json", help="the graded blind result for these worlds")
    a = ap.parse_args(argv)
    seeds = parse_seeds(a.seeds)
    sealed = {}
    if a.key:
        k = json.loads(pathlib.Path(a.key).read_text())
        sealed = {wd["seed"]: wd["plants"] for wd in k["worlds"]}
    worlds = []
    for s in seeds:
        wd = one(s, a.out, sealed.get(s) if a.key else None, planter=a.planter)
        worlds.append(wd)
        print(f"seed {s}: pick size {wd['n']}, checks reach {wd['checks']['schemes']}/20; "
              + "; ".join(f"{m} {wd['methods'][m]['schemes']}" for m in METHODS) + f" ({wd['seconds']} s)")
    root = pathlib.Path(__file__).resolve().parents[2]
    blind = json.loads((root / a.blind).read_text())
    summary = combine(worlds, blind)
    print(f"checks caught {summary['checksCaught']['schemes']}/100 (any firm questioned "
          f"{summary['checksAnyFirm']['schemes']}/100); " + "; ".join(
              f"{v['label']} {v['schemes']}/100 (lookalikes picked {v['lookalikes']})"
              for v in summary["methods"].values()))
    res = {"schema": "tracelink.blind-usualpick/1", "seeds": seeds, "firms": FIRMS, "keySha256": blind["keySha256"],
           "method": "world/usualpick.py picks(), own seed usual-pick:<seed>; pick size = firms the nine checks "
                     "question in that world; reached = the pick holds any firm of the plant",
           "keyChecked": bool(a.key), "summary": summary,
           "worlds": [{k: v for k, v in wd.items() if k != "seconds"} for wd in worlds]}
    if a.json:
        pathlib.Path(a.json).write_text(json.dumps(res, indent=1) + "\n")


if __name__ == "__main__":
    main()
