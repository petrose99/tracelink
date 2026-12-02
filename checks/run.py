"""Run the relationship checks (R1-R9) on a Relate store and print what each one finds.

    python -m checks.run data/demo.rl            # a table
    python -m checks.run data/demo.rl --json     # the hits as JSON
"""

import argparse
import json
import pathlib
import re

import relate

HERE = pathlib.Path(__file__).resolve().parent
IDS = [f"R{i}" for i in range(1, 10)]
# A whole number of four or more digits standing on its own: not part of a date (2025-04-15), an id or an HS code.
AMOUNT = re.compile(r"(?<![\w.\-/])(?<!HS )\d{4,}(?![\d\-/:])")


def amounts(text):
    """Thousands separators in a check's sentence: '478267 XTS' -> '478,267 XTS'. The hit's value stays a number."""
    return AMOUNT.sub(lambda m: f"{int(m.group()):,}", text) if text else text


def load(iid):
    """(title, description, cypher) from checks/<iid>.cypher; comment lines hold the title and description."""
    lines = (HERE / f"{iid}.cypher").read_text().splitlines()
    notes = [ln[2:].strip() for ln in lines if ln.startswith("//")]
    title = notes[0].split("—", 1)[1].strip()
    return title, " ".join(notes[1:]), "\n".join(ln for ln in lines if not ln.startswith("//"))


def params(db):
    m = list(db.execute("MATCH (g:GraphMeta) RETURN g.windowFrom AS f, g.windowTo AS t, g.floor AS floor"))[0]
    return {"from": str(m["f"]), "to": str(m["t"]), "floor": float(m["floor"]), "home": "XN"}


def run(db, ids=IDS):
    """[hit]: {check, title, members, value, why, refs}, biggest value first within each check."""
    p = params(db)
    out = []
    for iid in ids:
        title, _, q = load(iid)
        rows = sorted((dict(r) for r in db.execute(q, p)), key=lambda r: -r["value"])
        seen = set()
        for r in rows:
            key = tuple(sorted(r["members"]))
            if key in seen:
                continue
            seen.add(key)
            refs = list(dict.fromkeys(x for x in r["refs"] if x))
            out.append({"check": iid, "title": title, "members": sorted(r["members"]),
                        "value": round(float(r["value"]), 2), "why": amounts(r["why"]), "refs": refs})
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("store", nargs="?", default="data/demo.rl")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    hits = run(relate.connect(a.store, read_only=True))
    if a.json:
        print(json.dumps(hits, indent=1))
        return
    for h in hits:
        print(f"{h['check']}  {', '.join(h['members'])}  {h['value']:>12,.0f} XTS\n    {h['why']}\n    {len(h['refs'])} records cited")
    print(f"{len(hits)} hits")


if __name__ == "__main__":
    main()
