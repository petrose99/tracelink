"""Tracelink's model as Relate's own ontology document, stored in data/demo.rl and in every case copy (tm1 part 3).

    python -m tracelink.ontology --apply data/demo.rl    # store the document in a Relate file and apply it
    python -m tracelink.ontology --get cases/NV-T-047.rl # the version stored in a file ("none" when there is none)

model/tracelink.relate.json is generated with the other model files (`python -m tracelink.model --write`), from the
same model, never edited by hand. It follows the Ontology Graph Spec 1.1.0, which Relate reads with
`db.ontology.set` and turns into the store's graph type with `db.ontology.apply`.

What Relate then refuses in that file: a record without its key (`id`), a second record with the same key, a
required field missing, a value of the wrong type, a VatReturn without the Return label, and a link whose ends are
the wrong types, for the link types that join one pair of types. Link types that join several pairs (HOLDS,
DISCLOSES_RELATED, MAY_BE_SAME, RESOLVES, SUPERSEDES, SUPPLIED_BY) are written in with every pair but Relate does
not enforce them; they keep their names. Code lists and definitions are stored for reading only. The full check
stays the SHACL shapes (`python -m tracelink.model --validate`).

Relate's ontology procedures are a preview: they need RELATE_PREVIEW=ontology (and graph-type-implied-labels for `apply`) when the store is opened. Only this
module's own process sets it, so the server, the MCP server and the agent open stores without it: they can't
change the document, and the rules still hold in the file. Applying runs in a child process for that reason.
"""

import argparse
import json
import os
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
DOC = ROOT / "model" / "tracelink.relate.json"
SPEC = "https://neo4j.com/docs/ontology-graph-spec/1.1.0/schema.json"
FLAG = "RELATE_PREVIEW"
PREVIEW = "ontology,graph-type-implied-labels"   # apply needs the second for VatReturn implying Return
TYPES = {"string": "STRING", "integer": "INTEGER", "double": "FLOAT", "boolean": "BOOLEAN", "date": "DATE"}
ABOUT = ("Tracelink's own model: the records a revenue office's case files hold and the links between them. "
         "Generated from the code by python -m tracelink.model --write. The SHACL shapes in model/ are the full "
         "check; this document carries what Relate can enforce.")


def _prop(f, key=False):
    p = {"type": ("LIST<%s>" if f["many"] else "%s") % TYPES[f["type"]], "description": f["definition"][:1024]}
    if key:
        p["key"] = True
    elif f["required"]:
        p["must_exist"] = True
    if f["values"]:
        p["one_of"] = [str(v) for v in f["values"]]
    return p


def document(m):
    """The Relate ontology document for model `m` (tracelink.model.build_model)."""
    nodes = {}
    for c in m["classes"]:
        if c["parent"]:
            nodes[c["name"]] = {"labels": {"identifier": c["name"], "implied": [c["parent"]]},
                                "description": c["definition"][:1024]}
            continue
        # The key is `id` where every record of the type has one (the two run notes, GraphMeta and LinkageRun, don't).
        keyed = any(f["name"] == "id" and f["required"] and not f["many"] for f in c["fields"])
        nodes[c["name"]] = {"label": c["name"], "description": c["definition"][:1024],
                            "properties": {f["name"]: _prop(f, keyed and f["name"] == "id") for f in c["fields"]}}
    rels = {}
    for t in m["links"]:
        for a, b in t["pairs"]:
            rid = t["name"] if len(t["pairs"]) == 1 else f"{t['name']}_{a}_{b}"
            rels[rid] = {"type": t["name"], "from": {"node": a}, "to": {"node": b},
                         "description": t["definition"][:1024],
                         "properties": {f["name"]: _prop(f) for f in t["fields"]}}
    return {"schema": SPEC, "version": m["version"], "id": "tracelink", "name": "Tracelink model",
            "description": ABOUT, "nodes": nodes, "relationships": rels}


def render(m):
    return json.dumps(document(m), indent=1, ensure_ascii=False, sort_keys=False) + "\n"


def written():
    """The committed document (model/tracelink.relate.json)."""
    return json.loads(DOC.read_text())


def enforced(doc=None):
    """The link types Relate enforces (declared for one pair) and the ones it only describes."""
    doc = doc or written()
    pairs = {}
    for r in doc["relationships"].values():
        pairs.setdefault(r["type"], set()).add((r["from"]["node"], r["to"]["node"]))
    return (sorted(t for t, p in pairs.items() if len(p) == 1), sorted(t for t, p in pairs.items() if len(p) > 1))


# ---------- in this process, with the preview flag set ----------

def _open(path, read_only=False):
    if os.environ.get(FLAG) != PREVIEW:
        raise RuntimeError(f"{FLAG}={PREVIEW} is not set in this process; use apply() or stored()")
    import relate
    return relate.connect(str(path), read_only=read_only)


def _apply_here(path, doc):
    db = _open(path)
    try:
        db.execute("CALL db.ontology.set($o)", {"o": json.dumps(doc)})
        out = db.execute("CALL db.ontology.apply()")
        db.flush()
        rows = [dict(r) for r in out] if out is not None else []
        return rows[0] if rows else {}
    finally:
        db.close()


def _get_here(path):
    db = _open(path, read_only=True)       # a sealed file is read, never opened for writing
    try:
        rows = list(db.execute("CALL db.ontology.get('json') YIELD ontology RETURN ontology"))
        text = rows[0]["ontology"] if rows else None
        return json.loads(text) if text else None
    finally:
        db.close()


# ---------- from any process: a child process with the flag ----------

def _child(*args, timeout=120):
    env = {**os.environ, FLAG: PREVIEW}
    p = subprocess.run([sys.executable, "-m", "tracelink.ontology", *args], cwd=ROOT, env=env,
                       capture_output=True, text=True, timeout=timeout)
    if p.returncode != 0:
        last = (p.stderr.strip() or p.stdout.strip() or f"exit {p.returncode}").splitlines()[-1]
        raise RuntimeError(f"Relate refused the model: {last[:400]}")
    return json.loads(p.stdout)


def apply(path):
    """Store the committed document in the Relate file at `path` (closed by the caller) and apply it. Returns
    Relate's apply row. Raises RuntimeError naming the record when the file's data does not fit."""
    return _child("--apply", str(path), "--json")


def stored(path):
    """The document stored in the Relate file at `path` (closed by the caller), or None."""
    return _child("--get", str(path), "--json")["document"]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--apply", metavar="STORE", help="store the model in a Relate file and apply it")
    ap.add_argument("--get", metavar="STORE", help="the model version stored in a Relate file")
    ap.add_argument("--json", action="store_true", help="answer as JSON (used by apply() and stored())")
    a = ap.parse_args(argv)
    if a.apply or a.get:
        os.environ[FLAG] = PREVIEW       # this command's own process only; it opens the one store it names
    if a.apply:
        row = _apply_here(a.apply, written())
        print(json.dumps(row, default=str) if a.json else
              f"{a.apply}: model {written()['version']} applied" + (f" ({row})" if row else ""))
    elif a.get:
        doc = _get_here(a.get)
        print(json.dumps({"document": doc}) if a.json else
              f"{a.get}: model {doc['version'] if doc else 'none'}")
    else:
        ap.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
