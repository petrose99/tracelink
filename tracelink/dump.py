"""The Relate store as a load script for Relate in the browser (WebAssembly).

Relate's WebAssembly build is in-memory only: it cannot open data/demo.rl. So at build time the store is read
(read-only) and written out as a list of batches. Each batch is one Cypher statement with its rows as a parameter:

  {"version": 1, "nodes": N, "relationships": M, "batches": [{"cypher": "UNWIND $rows AS row CREATE ...", "rows": [...]}]}

Nodes are grouped by label set and property types, so each batch's CREATE names its labels and converts each
property back to its type (date(...) for dates, toFloat(...) for decimals: JSON would turn 1000.0 into 1000).
Relationships are grouped the same way and found by their end nodes' `id`. Loading every batch in order into an
empty Relate gives the same graph: tests/test_dump.py checks counts and the nine checks' hits against the store.

    python -m tracelink.dump data/demo.rl web/public/data/graph.json
"""

import argparse
import datetime as dt
import json
import pathlib
import re

import relate

from world.generate import NAME_INDEX

LABEL = re.compile(r"^[A-Za-z][A-Za-z0-9_]{0,60}\Z")


def kind(v):
    if isinstance(v, bool):
        return "bool"
    if isinstance(v, int):
        return "int"
    if isinstance(v, float):
        return "float"
    if isinstance(v, (dt.date, dt.datetime)):
        return "date"
    if isinstance(v, (list, tuple)):
        return "list"
    return "str"


def plain(v):
    if isinstance(v, (dt.date, dt.datetime)):
        return v.isoformat()
    if isinstance(v, tuple):
        return list(v)
    return v


def cast(key, k):
    if not LABEL.match(key):
        raise ValueError(f"property name not safe to write: {key!r}")
    ref = f"row.p.{key}"
    return {"date": f"date({ref})", "float": f"toFloat({ref})"}.get(k, ref)


def key_label(labels):
    """The one label an end is found by: the most specific (VatReturn, not Return)."""
    labels = sorted(labels)
    return [x for x in labels if x != "Return"][-1] if len(labels) > 1 else labels[0]


def _props(props):
    return {k: v for k, v in dict(props).items() if v is not None}


def dump(db):
    nodes = ({"labels": n.labels, "props": n.properties} for n in (r["n"] for r in db.execute("MATCH (n) RETURN n")))
    links = ({"s": r["s"], "al": r["al"], "type": r["r"].type, "props": r["r"].properties, "e": r["e"], "bl": r["bl"]}
             for r in db.execute("MATCH (a)-[r]->(b) RETURN a.id AS s, labels(a) AS al, r, b.id AS e, labels(b) AS bl"))
    names = any(r["type"] == "FULLTEXT" and r["name"] == "names" for r in db.execute("SHOW INDEXES"))
    return build(nodes, links, names)


def build(nodes, links, names=False, extra=()):
    """The load script from node rows {labels, props} and link rows {s, al, type, props, e, bl} (s and e: the ends'
    `id`). `names` adds the full-text name index; `extra` are statements run last (no rows)."""
    groups, rgroups = {}, {}
    n_nodes = n_rels = 0
    for n in nodes:
        p = _props(n["props"])
        labels = tuple(sorted(n["labels"]))
        sig = (labels, tuple(sorted((k, kind(v)) for k, v in p.items())))
        groups.setdefault(sig, []).append({"p": {k: plain(v) for k, v in p.items()}})
        n_nodes += 1
    for r in links:
        if r["s"] is None or r["e"] is None:
            raise ValueError("a relationship end has no id; the dump finds ends by id")
        p = _props(r["props"])
        sig = (r["type"], key_label(r["al"]), key_label(r["bl"]), tuple(sorted((k, kind(v)) for k, v in p.items())))
        rgroups.setdefault(sig, []).append({"s": r["s"], "e": r["e"], "p": {k: plain(v) for k, v in p.items()}})
        n_rels += 1

    batches = []
    for (labels, keys), rows in sorted(groups.items()):
        if not all(LABEL.match(x) for x in labels):
            raise ValueError(f"label not safe to write: {labels}")
        body = ", ".join(f"{k}: {cast(k, t)}" for k, t in keys)
        batches.append({"cypher": f"UNWIND $rows AS row CREATE (:{':'.join(labels)} {{{body}}})", "rows": rows})
    # Ends are found by id through one index per label (without them each row scans every node: 17 s, not 1 s).
    for lab in sorted({key_label(labels) for labels, _ in groups}):
        batches.insert(0, {"cypher": f"CREATE INDEX {lab.lower()}_id FOR (n:{lab}) ON (n.id)", "rows": None})
    for (rtype, al, bl, keys), rows in sorted(rgroups.items()):
        if not LABEL.match(rtype):
            raise ValueError(f"type not safe to write: {rtype}")
        body = ", ".join(f"{k}: {cast(k, t)}" for k, t in keys)
        batches.append({"cypher": f"UNWIND $rows AS row MATCH (a:{al} {{id: row.s}}), (b:{bl} {{id: row.e}}) "
                                  f"CREATE (a)-[:{rtype} {{{body}}}]->(b)", "rows": rows})
    # The full-text index over every copy of a name (one firm, many spellings: tracelink/names.py).
    if names:
        batches.append({"cypher": NAME_INDEX, "rows": None})
    batches += [{"cypher": q, "rows": None} for q in extra]
    return {"version": 1, "nodes": n_nodes, "relationships": n_rels, "batches": batches}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("store", nargs="?", default="data/demo.rl")
    ap.add_argument("out", nargs="?", default="web/public/data/graph.json")
    a = ap.parse_args(argv)
    db = relate.connect(a.store, read_only=True)
    try:
        d = dump(db)
    finally:
        db.close()
    out = pathlib.Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(d, separators=(",", ":")))
    print(f"{out}: {d['nodes']} nodes, {d['relationships']} relationships, {len(d['batches'])} batches, "
          f"{out.stat().st_size // 1024} KB")


if __name__ == "__main__":
    main()
