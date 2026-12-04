"""Two worked examples for docs/LIMITS.md: where the nine checks are wrong. Both start from the demo world (seed 7)
and change it in memory; data/demo.rl is never touched.

    python -m world.limits

1. A lawful pair the checks would question: two ordinary firms buy the same steel racking from one foreign
   supplier at its list price, through the clearing agent at the port. Nothing ties them together, but R3 fires.
2. A planted arrangement the checks miss when one fact changes: the R4 pair (Rosa Lima directs both Elm Minerals
   and Zephyr Pharma; they pay each other and declare nothing). Make her brother the director of Zephyr Pharma
   instead and every record of the money stays the same, yet no check fires: no record links brother and sister.
"""

import pathlib
import tempfile

import relate

from checks.run import run
from world.generate import build, write

SEED = 7


def _hits(w):
    with tempfile.TemporaryDirectory() as d:
        out = pathlib.Path(d) / "limits.rl"
        write(w, out).close()
        db = relate.connect(str(out), read_only=True)
        try:
            return run(db)
        finally:
            db.close()


def _label(w, tin):
    return next(t["label"] for t in w.nodes["Taxpayer"] if t["id"] == tin)


def lawful_pair():
    """Two unrelated firms, one supplier's list price, the port's usual agent: R3 questions them."""
    w = build(SEED, registers=False)   # the examples as written in docs/LIMITS.md
    agent = next(a for a in w.nodes["ClearingAgent"] if a["label"] == "Portside Clearing")["id"]
    supplier = w.fparty(13)                       # Northgate Metals, a steel supplier abroad (HS 7308.90: steel structures)
    list_price = 2_350.0                          # its published price per rack
    pair = []
    for units in ((24, 31), (28, 22)):
        f = w.firm()
        w.role("Person", w.person(), f)           # each has its own director, address and bank account
        for k, u in enumerate(units):
            w.declare(f, supplier, agent, "7308.90", u, u * list_price, w.day(40 + 150 * k, 180 + 150 * k))
        w.returns(f)
        pair.append(f["tin"])
    hits = [h for h in _hits(w) if set(h["members"]) & set(pair)]
    return {"firms": [{"id": t, "label": _label(w, t)} for t in pair], "supplier": supplier["label"],
            "agent": "Portside Clearing", "hits": hits}


def changed_director():
    """The R4 case with the shared director replaced at one firm by her brother: the checks no longer see it."""
    w = build(SEED, registers=False)   # the examples as written in docs/LIMITS.md
    case = next(p for p in w.planted if p["check"] == "R4" and p["role"] == "hit")
    a, b = case["members"]
    shared = next(fid for typ, fl, fid, tl, tid, _ in w.links if typ == "DIRECTS" and tid == a and any(
        x[0] == "DIRECTS" and x[2] == fid and x[4] == b for x in w.links))
    name = next(p["label"] for p in w.nodes["Person"] if p["id"] == shared)
    brother = w.nid("P", "NV-P")
    w.nodes["Person"].append({"id": brother, "label": "Tomas " + name.split()[-1]})
    w.links = [(typ, fl, brother if (typ == "DIRECTS" and fid == shared and tid == b) else fid, tl, tid, props)
               for typ, fl, fid, tl, tid, props in w.links]
    before = [h for h in _hits(build(SEED, registers=False)) if set(h["members"]) == {a, b}]
    after = [h for h in _hits(w) if set(h["members"]) & {a, b}]
    return {"firms": [{"id": t, "label": _label(w, t)} for t in (a, b)], "director": {"id": shared, "label": name},
            "brother": {"id": brother, "label": "Tomas " + name.split()[-1]}, "before": before, "after": after}


def main():
    x = lawful_pair()
    print("1. Lawful pair:", " and ".join(f"{f['label']} ({f['id']})" for f in x["firms"]))
    for h in x["hits"]:
        print(f"   {h['check']} fires: {h['why']}")
    y = changed_director()
    print("2. Changed director:", " and ".join(f"{f['label']} ({f['id']})" for f in y["firms"]))
    print(f"   with {y['director']['label']} directing both: " + "; ".join(f"{h['check']} fires" for h in y["before"]))
    print(f"   with {y['brother']['label']} directing {y['firms'][1]['label']}: "
          + ("; ".join(f"{h['check']} fires" for h in y["after"]) or "no check fires"))


if __name__ == "__main__":
    main()
