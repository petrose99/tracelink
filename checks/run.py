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


def load(iid, folder=HERE):
    """(title, description, cypher) from checks/<iid>.cypher; comment lines hold the title and description.
    `folder` = another set of the same nine files (checks/run1: the checks as they were for blind run 1)."""
    lines = (pathlib.Path(folder) / f"{iid}.cypher").read_text().splitlines()
    notes = [ln[2:].strip() for ln in lines if ln.startswith("//")]
    title = notes[0].split("—", 1)[1].strip()
    return title, " ".join(notes[1:]), "\n".join(ln for ln in lines if not ln.startswith("//"))


def params(db):
    m = list(db.execute("MATCH (g:GraphMeta) RETURN g.windowFrom AS f, g.windowTo AS t, g.floor AS floor"))[0]
    return {"from": str(m["f"]), "to": str(m["t"]), "floor": float(m["floor"]), "home": "XN"}


def literal(v):
    """A parameter value written as a Cypher literal (strings quoted, numbers as they are)."""
    if isinstance(v, str):
        return "'" + v.replace("\\", "\\\\").replace("'", "\\'") + "'"
    if isinstance(v, float) and v.is_integer():
        return f"{v:.1f}"
    return repr(v)


def inline(q, p):
    """The query with each $param replaced by its value, so it runs as typed (in the Cypher box or the relate CLI)."""
    return re.sub(r"\$(\w+)", lambda m: literal(p[m.group(1)]), q)


def finding_query(iid, p, members):
    """The check's own Cypher, params inlined, narrowed to one finding: the final RETURN becomes WITH, then only the
    row whose members are exactly `members` is returned. Runs read-only and gives the same row as the check."""
    q = inline(load(iid)[2], p)
    last = list(re.finditer(r"\bRETURN\b", q))[-1]
    ms = "[" + ", ".join(literal(m) for m in members) + "]"
    return (q[:last.start()] + "WITH" + q[last.end():].rstrip()
            + f"\nWHERE size(members) = {len(members)} AND all(m IN {ms} WHERE m IN members)"
            + "\nRETURN members, value, why, refs ORDER BY value DESC")


def cypher_of(iid, p, members):
    """What 'Show the Cypher' shows for one finding: the check file as written, its params, and the runnable text."""
    return {"file": f"checks/{iid}.cypher", "text": load(iid)[2], "params": p, "run": finding_query(iid, p, members)}


def run(db, ids=IDS, folder=HERE):
    """[hit]: {check, title, members, value, why, refs}, biggest value first within each check."""
    p = params(db)
    out = []
    for iid in ids:
        title, _, q = load(iid, folder)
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
