"""Measure the explanations test (step 4zi, research 93): how often do the records stand behind an UNLAWFUL
explanation for a firm with a lawful reason, and how often for a planted scheme?

For each firm (the first firm of every blind plant, schemes and lawful lookalikes, and of the demo world's 9 planted
cases and 9 lookalikes) the case copy is made exactly as the server makes it, and the scripted explanations (every
one that applies, the same as with no model key) are tested on their throwaway copies. An explanation "stands" when
the records hold at least one line for it and none against it. That word is for this count only: the case page shows
no verdict, score or ranking.

    python -m world.blind.explanations --out /tmp/blind --json results/explanations-measure.json
    python -m world.blind.explanations --out /tmp/blind --seeds 201 --limit 6          # a quick look

Each blind world is rebuilt in memory (build + plant are seeded, so the plants are the sealed ones; with --key they
are compared with the sealed key); its .rl in --out is reused, or written if missing. Heavy: run under flock.
"""

import argparse
import json
import pathlib
import time

from world.blind.grade import FAMILIES, FIRMS, parse_seeds, planter_of

RUNS = {"1": {"seeds": "201-205", "planter": "world.blind.plants_a"},
        "2": {"seeds": "301-305", "planter": "world.blind.plants_b"}}


def firm_result(db, hits, x):
    from tracelink import casecopy as C
    from tracelink import explain as X
    script, _ = C.extract(db, x, hits, "office")
    out = X.explain(script, x)
    es = out["explanations"]
    return {"firm": x, "subject": (out["subject"] or {}).get("kind"), "copies": out["copies"], "ms": out["ms"],
            "explanations": {e["key"]: {"lawful": e["lawful"], "for": len(e["supports"]),
                                        "against": len(e["contradicts"]), "stands": X.stands(e),
                                        "dropped": len(e["dropped"])} for e in es}}


def tally(rows):
    def n(f):
        return sum(1 for r in rows if f(r))
    stands = lambda r, lawful: any(e["stands"] for e in r["explanations"].values() if e["lawful"] is lawful)  # noqa
    against = lambda r, lawful: [e for e in r["explanations"].values() if e["lawful"] is lawful]  # noqa
    return {"firms": len(rows),
            "unlawfulStands": n(lambda r: stands(r, False)),
            "lawfulStands": n(lambda r: stands(r, True)),
            "onlyUnlawfulStands": n(lambda r: stands(r, False) and not stands(r, True)),
            "onlyLawfulStands": n(lambda r: stands(r, True) and not stands(r, False)),
            "neitherStands": n(lambda r: not stands(r, True) and not stands(r, False)),
            "everyUnlawfulHasRecordsAgainst": n(lambda r: against(r, False) and
                                                all(e["against"] for e in against(r, False))),
            "noSubject": n(lambda r: r["subject"] is None),
            "linesDropped": sum(e["dropped"] for r in rows for e in r["explanations"].values()),
            "copies": sum(r["copies"] for r in rows),
            "medianMs": sorted(r["ms"] for r in rows)[len(rows) // 2] if rows else 0}


def one_world(seed, out, planter, sealed=None, limit=None, firms=FIRMS):
    import relate

    from checks.run import run
    from world.generate import build, write
    w = build(seed, firms)
    key = planter_of(planter)(w, seed)
    if sealed is not None and json.dumps(key, sort_keys=True) != json.dumps(sealed, sort_keys=True):
        raise SystemExit(f"seed {seed}: rebuilt plants differ from the sealed key")
    rl = pathlib.Path(out) / f"w{seed}.rl"
    if not rl.exists():
        rl.parent.mkdir(parents=True, exist_ok=True)
        write(w, rl).close()
    db = relate.connect(str(rl), read_only=True)
    try:
        hits = run(db)
        flagged = {m for h in hits for m in h["members"]}
        rows = []
        for p in key[:limit] if limit else key:
            x = p["members"][0]
            rows.append({**firm_result(db, hits, x), "seed": seed, "plant": p["id"], "family": p["family"],
                         "role": p["role"], "flagged": x in flagged})
    finally:
        db.close()
    return rows


def demo_world(seed=7):
    import relate

    from checks.run import run
    from world.generate import build, write
    import tempfile
    w = build(seed)
    with tempfile.TemporaryDirectory() as d:
        write(w, pathlib.Path(d) / "demo.rl").close()
        db = relate.connect(str(pathlib.Path(d) / "demo.rl"), read_only=True)
        try:
            hits = run(db)
            return [{**firm_result(db, hits, p["members"][0]), "seed": seed, "plant": p["check"],
                     "role": "scheme" if p["role"] == "hit" else "lookalike", "family": p["check"]}
                    for p in w.planted]
        finally:
            db.close()


def summary(rows):
    out = {role: tally([r for r in rows if r["role"] == role]) for role in ("scheme", "lookalike")}
    out["byFamily"] = {f: {role: tally([r for r in rows if r["family"] == f and r["role"] == role])
                           for role in ("scheme", "lookalike")}
                       for f in sorted({r["family"] for r in rows}, key=lambda f: (len(f), f))}
    return out


def summary_only(res):
    """The counts without the per-firm rows: what the About page reads (results/explanations-summary.json)."""
    out = {k: res[k] for k in ("schema", "about", "seconds", "families") if k in res}
    for k in ("blind1", "blind2", "demo"):
        if k in res:
            out[k] = {a: b for a, b in res[k].items() if a != "firms"}
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", required=True, help="folder with (or for) the blind worlds' .rl stores")
    ap.add_argument("--run", default="1", choices=sorted(RUNS), help="blind run 1 (201-205) or 2 (301-305)")
    ap.add_argument("--key", help="the sealed answer key, to confirm the rebuilt plants are the same")
    ap.add_argument("--seeds", help="only these seeds (default: the run's five)")
    ap.add_argument("--limit", type=int, help="only the first N plants per world (a quick look)")
    ap.add_argument("--json", help="write the result here (merged with the other run if the file has it)")
    a = ap.parse_args(argv)
    run = RUNS[a.run]
    seeds = parse_seeds(a.seeds or run["seeds"])
    sealed = {w["seed"]: w["plants"] for w in json.loads(pathlib.Path(a.key).read_text())["worlds"]} if a.key else {}
    t0 = time.perf_counter()
    rows = []
    for s in seeds:
        rows += one_world(s, a.out, run["planter"], sealed.get(s), a.limit)
        print(f"seed {s}: {len(rows)} firms so far, {round(time.perf_counter() - t0)} s", flush=True)
    demo = demo_world()
    res = {"schema": "tracelink.explanations-measure/1",
           "about": ("Scripted explanations (every one that applies) tested on throwaway copies of each firm's case "
                     "copy. 'Stands' = at least one record line for it and none against it; for this count only, "
                     "never shown on a case page. Schemes and lookalikes are the blind plants (first firm of each) "
                     "and the demo world's planted cases and lookalikes."),
           "seconds": round(time.perf_counter() - t0)}
    path = pathlib.Path(a.json) if a.json else None
    if path and path.exists():
        res = {**json.loads(path.read_text()), **res}
    res[f"blind{a.run}"] = {"seeds": seeds, "planter": run["planter"], "summary": summary(rows), "firms": rows}
    res["demo"] = {"seed": 7, "summary": summary(demo), "firms": demo}
    res["families"] = FAMILIES
    s = res[f"blind{a.run}"]["summary"]
    for role in ("scheme", "lookalike"):
        t = s[role]
        print(f"{role}: {t['firms']} firms; an unlawful explanation stands for {t['unlawfulStands']}, a lawful one "
              f"for {t['lawfulStands']} (only unlawful {t['onlyUnlawfulStands']}, only lawful "
              f"{t['onlyLawfulStands']}, neither {t['neitherStands']}); lines dropped {t['linesDropped']}")
    d = res["demo"]["summary"]
    print(f"demo: schemes unlawful stands {d['scheme']['unlawfulStands']}/{d['scheme']['firms']}, lookalikes "
          f"{d['lookalike']['unlawfulStands']}/{d['lookalike']['firms']}")
    if path:
        path.write_text(json.dumps(res, indent=1) + "\n")
        path.with_name("explanations-summary.json").write_text(json.dumps(summary_only(res), indent=1) + "\n")


if __name__ == "__main__":
    main()
