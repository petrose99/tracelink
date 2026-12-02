"""The blind test (docs/BLIND-TEST.md): build the five blind worlds, then run the nine checks unchanged and grade
them against the sealed answer key. Two steps, so the key's sha256 can be committed between them.

    python -m world.blind.grade build --out /tmp/blind --key /tmp/blind-key.json     # worlds + key, prints sha256
    python -m world.blind.grade score --out /tmp/blind --key /tmp/blind-key.json --json results/blind.json

Blind run 2 (after the 4zh check fixes): new seeds, a new planter's script, and the same plants graded twice, by the
checks in use and by the checks as they were for run 1 (checks/run1):

    python -m world.blind.grade build --seeds 301-305 --planter world.blind.plants_b --out /tmp/blind2 --key /tmp/blind2-key.json
    python -m world.blind.grade score --out /tmp/blind2 --key /tmp/blind2-key.json --json results/blind-2.json
    python -m world.blind.grade score --checks checks/run1 --out /tmp/blind2 --key /tmp/blind2-key.json --json /tmp/b2-run1.json

The key never goes in the repository; only its sha256 (results/blind-key.sha256) and the result do.
"""

import argparse
import hashlib
import importlib
import json
import pathlib
import time

SEEDS = [201, 202, 203, 204, 205]
FIRMS = 2000
FAMILIES = {
    "F1": "Foreign owner, undeclared", "F2": "Common control, undeclared", "F3": "Fees to a related party abroad",
    "F4": "Shared premises or bank account", "F5": "Money going round", "F6": "Through a firm and out again",
    "F7": "Successor firm", "F8": "Customs value below what was paid", "F9": "Importers moving together",
    "F10": "Split invoices",
}


def planter_of(module):
    """'world.blind.plants_a' -> its plant(w, seed) function."""
    return importlib.import_module(module).plant


def parse_seeds(text):
    from world.sweep import parse_seeds as ps
    return ps(text)


def build_worlds(out, key_path, seeds=SEEDS, firms=FIRMS, say=print, planter="world.blind.plants_a"):
    from world.generate import build, write
    plant = planter_of(planter)
    out = pathlib.Path(out)
    out.mkdir(parents=True, exist_ok=True)
    worlds = []
    for s in seeds:
        t0 = time.perf_counter()
        w = build(s, firms)
        key = plant(w, s)
        write(w, out / f"w{s}.rl").close()
        worlds.append({"seed": s, "firms": len(w.nodes["Taxpayer"]), "plants": key,
                       "demo": [p for p in w.planted]})
        say(f"seed {s}: {len(w.nodes['Taxpayer']):,} firms, {len(key)} blind plants ({time.perf_counter() - t0:.0f} s)")
    meta = {"seeds": seeds, "firms": firms, "worlds": worlds}
    if planter != "world.blind.plants_a":     # run 1's key had no planter field; keep its bytes (and sha) as they were
        meta["planter"] = planter
    data = json.dumps(meta, indent=1, sort_keys=True).encode()
    pathlib.Path(key_path).write_bytes(data)
    digest = hashlib.sha256(data).hexdigest()
    say(f"key sha256 {digest}")
    return digest


def caught_by(members, hits):
    """(caught, touched, checks that caught). One-firm plant: any result flagging it. More firms: one result must
    flag at least two of them, so the link itself is found."""
    m = set(members)
    need = 1 if len(m) == 1 else 2
    by = sorted({h["check"] for h in hits if len(m & set(h["members"])) >= need})
    touched = not by and any(m & set(h["members"]) for h in hits)
    return bool(by), touched, by


def grade_world(hits, world):
    """Grade one world's check results against its key entry."""
    plants = []
    blind_firms = {x for p in world["plants"] for x in p["members"]}
    demo_firms = {x for p in world["demo"] for x in p["members"]}
    for p in world["plants"]:
        c, t, by = caught_by(p["members"], hits)
        plants.append({"seed": world["seed"], "id": p["id"], "family": p["family"], "role": p["role"],
                       "firms": len(p["members"]), "outcome": "caught" if c else "touched" if t else "missed",
                       "checks": by, "note": p.get("note", "")})
    got = {(h["check"], tuple(sorted(h["members"]))) for h in hits}
    demo_hit = [p for p in world["demo"] if p["role"] == "hit"]
    demo_look = [p for p in world["demo"] if p["role"] == "lookalike"]
    ordinary = [h for h in hits if not (set(h["members"]) & (blind_firms | demo_firms))]
    return {"plants": plants,
            "demo": {"caught": sum((p["check"], tuple(p["members"])) in got for p in demo_hit), "of": len(demo_hit),
                     "lookalikesFlagged": sum((p["check"], tuple(p["members"])) in got for p in demo_look),
                     "lookalikes": len(demo_look)},
            "ordinary": [{"seed": world["seed"], "check": h["check"], "members": h["members"]} for h in ordinary]}


def summarise(graded):
    plants = [p for g in graded for p in g["plants"]]

    def count(role, outcome, fam=None):
        return sum(p["role"] == role and p["outcome"] == outcome and (fam is None or p["family"] == fam) for p in plants)

    fams = {}
    for f, name in FAMILIES.items():
        mine = [p for p in plants if p["family"] == f]
        fams[f] = {"name": name,
                   "schemes": sum(p["role"] == "scheme" for p in mine),
                   "caught": count("scheme", "caught", f), "touched": count("scheme", "touched", f),
                   "missed": count("scheme", "missed", f),
                   "lookalikes": sum(p["role"] == "lookalike" for p in mine),
                   "lookalikesFlagged": count("lookalike", "caught", f),
                   "lookalikesTouched": count("lookalike", "touched", f),
                   "checksCatching": sorted({c for p in mine if p["role"] == "scheme" for c in p["checks"]}),
                   "checksFlaggingLookalikes": sorted({c for p in mine if p["role"] == "lookalike" for c in p["checks"]})}
    per_check = {}
    for p in plants:
        for c in p["checks"]:
            k = per_check.setdefault(c, {"schemes": 0, "lookalikes": 0})
            k["schemes" if p["role"] == "scheme" else "lookalikes"] += 1
    return {
        "schemes": sum(p["role"] == "scheme" for p in plants), "caught": count("scheme", "caught"),
        "touched": count("scheme", "touched"), "missed": count("scheme", "missed"),
        "lookalikes": sum(p["role"] == "lookalike" for p in plants), "lookalikesFlagged": count("lookalike", "caught"),
        "lookalikesTouched": count("lookalike", "touched"),
        "ordinaryFlags": sum(len(g["ordinary"]) for g in graded),
        "demoCaught": sum(g["demo"]["caught"] for g in graded), "demoOf": sum(g["demo"]["of"] for g in graded),
        "demoLookalikesFlagged": sum(g["demo"]["lookalikesFlagged"] for g in graded),
        "families": fams, "perCheck": dict(sorted(per_check.items(), key=lambda kv: int(kv[0][1:]))),
    }


def score(out, key_path, say=print, checks=None):
    import relate

    from checks.run import HERE, run
    folder = pathlib.Path(checks) if checks else HERE
    raw = pathlib.Path(key_path).read_bytes()
    key = json.loads(raw)
    graded = []
    for world in key["worlds"]:
        db = relate.connect(str(pathlib.Path(out) / f"w{world['seed']}.rl"), read_only=True)
        t0 = time.perf_counter()
        hits = run(db, folder=folder)
        ms = (time.perf_counter() - t0) * 1000
        db.close()
        g = grade_world(hits, world)
        g["seed"], g["checksMs"], g["results"] = world["seed"], round(ms), len(hits)
        graded.append(g)
        say(f"seed {world['seed']}: {len(hits)} results in {ms:.0f} ms; schemes caught "
            f"{sum(p['role'] == 'scheme' and p['outcome'] == 'caught' for p in g['plants'])}/20, lookalikes flagged "
            f"{sum(p['role'] == 'lookalike' and p['outcome'] == 'caught' for p in g['plants'])}/20, "
            f"ordinary flags {len(g['ordinary'])}, demo {g['demo']['caught']}/{g['demo']['of']}")
    return {"schema": "tracelink.blind/1", "seeds": key["seeds"], "firms": key["firms"],
            "keySha256": hashlib.sha256(raw).hexdigest(),
            "planter": key.get("planter", "world.blind.plants_a").replace(".", "/") + ".py",
            "checks": str(checks or "checks"),
            "summary": summarise(graded),
            "worlds": [{"seed": g["seed"], "results": g["results"], "checksMs": g["checksMs"], "demo": g["demo"],
                        "ordinary": g["ordinary"]} for g in graded],
            "plants": [p for g in graded for p in g["plants"]]}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("step", choices=["build", "score"])
    ap.add_argument("--out", required=True, help="folder for the blind worlds' .rl stores")
    ap.add_argument("--key", required=True, help="the sealed answer key (keep it outside the repository)")
    ap.add_argument("--json", help="score: write the result here")
    ap.add_argument("--seeds", default="201-205", help="build: the worlds' seeds (run 1: 201-205)")
    ap.add_argument("--planter", default="world.blind.plants_a", help="build: the planter's module")
    ap.add_argument("--checks", help="score: another folder of the nine checks (e.g. checks/run1)")
    a = ap.parse_args(argv)
    if a.step == "build":
        build_worlds(a.out, a.key, seeds=parse_seeds(a.seeds), planter=a.planter)
        return
    res = score(a.out, a.key, checks=a.checks)
    s = res["summary"]
    print(f"schemes caught {s['caught']}/{s['schemes']} (touched {s['touched']}, missed {s['missed']}); lookalikes "
          f"flagged {s['lookalikesFlagged']}/{s['lookalikes']}; ordinary flags {s['ordinaryFlags']}; "
          f"demo {s['demoCaught']}/{s['demoOf']}")
    for f, x in s["families"].items():
        print(f"  {f} {x['name']}: caught {x['caught']}/{x['schemes']} touched {x['touched']} | lookalikes flagged "
              f"{x['lookalikesFlagged']}/{x['lookalikes']} | by {','.join(x['checksCatching']) or '-'}")
    if a.json:
        pathlib.Path(a.json).write_text(json.dumps(res, indent=1) + "\n")


if __name__ == "__main__":
    main()
