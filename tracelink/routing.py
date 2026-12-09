"""Where a check's hits open: Prepare or Decide (step pd1, two-part-case-ux.md §11).

    python -m tracelink.routing           # write checks/routing.json from checks/routing-settings.json and the blind run
    python -m tracelink.routing --check   # exit 1 when checks/routing.json differs from what the rule gives now

The rule: a check's hits open in Decide when, in its latest blind run, it raised at least `decide.minSchemes` planted
schemes and at most `decide.maxLawfulShare` of everything it raised was lawful (a lookalike or an ordinary firm).
Otherwise they open in Prepare, where someone looks first. A check with no blind run of its own opens in Prepare.
Only blind runs move a check; officers' outcomes never do.

The two numbers live in checks/routing-settings.json, changed by a reviewed commit, never from the app. The result,
checks/routing.json, goes into the findings graph as (:Setting {name, value}) nodes and one
(:Setting {name: 'route', check, part, ...}) per check (checks/findings.py), where checks/worklist.cypher reads them to give each case its part. With no
routing.json (a new office, new checks), every check counts as having no blind run, so every case opens in Prepare.
"""

import argparse
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from checks.run import IDS  # noqa: E402

SETTINGS = ROOT / "checks" / "routing-settings.json"
OUT = ROOT / "checks" / "routing.json"
MIN, SHARE = "decide.minSchemes", "decide.maxLawfulShare"

WRITE = """
UNWIND $settings AS s
CREATE (:Setting {name: s.name, value: s.value})
WITH count(*) AS n
UNWIND $routes AS r
CREATE (:Setting {name: 'route', check: r.check, part: r.part, run: r.run, schemes: r.schemes, lawful: r.lawful,
                  why: r.why})
"""


def per_check(blind):
    """{check: {schemes, lawful}} from a blind run's result: planted schemes raised, and lawful firms raised
    (lookalikes, and ordinary firms the grader listed). Checks the run never raised anything with are left out."""
    out = {}
    for c, n in (blind.get("summary", {}).get("perCheck") or {}).items():
        out[c] = {"schemes": int(n.get("schemes", 0)), "lawful": int(n.get("lookalikes", 0))}
    for w in blind.get("worlds") or []:
        for o in w.get("ordinary") or []:
            out.setdefault(o["check"], {"schemes": 0, "lawful": 0})["lawful"] += 1
    return out


def route(check, numbers, settings):
    """One check's route: {check, part, run, schemes, lawful, why} with why one of ok, few, lawful, noblind."""
    run = settings.get("runName")
    if numbers is None:
        return {"check": check, "part": "prepare", "run": None, "schemes": 0, "lawful": 0, "why": "noblind"}
    s, lw = numbers["schemes"], numbers["lawful"]
    if s < settings[MIN]:
        why = "few"
    elif lw > settings[SHARE] * (s + lw):
        why = "lawful"
    else:
        why = "ok"
    return {"check": check, "part": "decide" if why == "ok" else "prepare", "run": run, "schemes": s, "lawful": lw,
            "why": why}


def routes(settings=None, blind=None, ids=IDS):
    settings = settings or json.loads(SETTINGS.read_text())
    blind = blind if blind is not None else json.loads((ROOT / settings["run"]).read_text())
    nums = per_check(blind)
    return {"settings": {MIN: settings[MIN], SHARE: settings[SHARE], "run": settings["run"],
                         "runName": settings.get("runName")},
            "routes": [route(c, nums.get(c), settings) for c in ids]}


def load(path=OUT):
    """checks/routing.json, or None when there is none (every check then opens in Prepare)."""
    p = pathlib.Path(path)
    return json.loads(p.read_text()) if p.is_file() else None


def write(db, routing):
    """The settings and routes as nodes in `db` (the findings graph); nothing without a routing file."""
    if not routing:
        return db
    st = routing["settings"]
    db.execute(WRITE, {"settings": [{"name": MIN, "value": st[MIN]}, {"name": SHARE, "value": st[SHARE]}],
                       "routes": routing["routes"]})
    return db


def by_check(routing):
    return {r["check"]: r for r in (routing or {}).get("routes", [])}


def strip_line(r):
    """The case strip's line for a check routed to Prepare (two-part-case-ux.md §11.3)."""
    c = r["check"]
    if r["why"] == "noblind":
        return f"Prepare first: {c} is new and not tested yet"
    if r["why"] == "few":
        return f"Prepare first: {c} is not tested enough to trust alone"
    if r["why"] == "lawful":
        return (f"Prepare first: {c} often raises firms that did nothing wrong ({r['lawful']} of the "
                f"{r['schemes'] + r['lawful']} it raised in our test)")
    return None


def worklist_line(r):
    """The muted line under "Preparing" on the worklist."""
    return {"noblind": f"{r['check']} is new and not tested yet", "few": f"{r['check']} is not tested enough to trust alone",
            "lawful": f"{r['check']} often raises firms that did nothing wrong"}.get(r["why"])


def case_route(checks_, routing, guess=False):
    """The part a case opens in, from its checks' routes and whether record matching lists a pair on its copy that
    adds or removes a finding (`guess`): {part, run, why: [{check?, kind, strip, line}]}. Prepare when any reason
    says so; Decide otherwise (a case with nothing to judge opens in Decide)."""
    rs = by_check(routing)
    why = []
    if guess:
        why.append({"kind": "guess", "strip": "Judge the possible links", "line": "A possible link to judge"})
    for c in checks_:
        r = rs.get(c) or route(c, None, {})
        if r["part"] == "prepare":
            why.append({"check": c, "kind": r["why"], "strip": strip_line(r), "line": worklist_line(r)})
    return {"part": "prepare" if why else "decide", "run": (routing or {}).get("settings", {}).get("runName"),
            "why": why, "checks": list(checks_)}


def text(routing):
    return json.dumps(routing, indent=1) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true", help="exit 1 when checks/routing.json is out of date")
    a = ap.parse_args(argv)
    r = routes()
    if a.check:
        same = OUT.is_file() and OUT.read_text() == text(r)
        print("checks/routing.json is up to date" if same else "checks/routing.json is out of date: run "
              "python -m tracelink.routing")
        return 0 if same else 1
    OUT.write_text(text(r))
    for x in r["routes"]:
        print(f"{x['check']}: {x['part']:7} {x['schemes']} schemes, {x['lawful']} lawful ({x['why']})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
