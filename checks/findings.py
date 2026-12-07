"""The nine checks' findings as nodes in Relate, and the worklist read from them (step 4zt part 2).

Each hit becomes (:Finding {id, check, key, members, value, why, version, refs}) -[:ON]-> each member (:Taxpayer)
and -[:CITES {seq}]-> each record it cites, held as (:Record {id, kind, party, amount}) as tracelink/records.py reads
it from the store. `version` is the first 12 hex of the sha256 of the check file that found it, so a finding says
which wording of its check fired. The office store stays read-only: the findings go into a Relate graph of their
own, in memory, opened on the thread that owns the store connection. checks/worklist.cypher groups them into cases
and puts the cases in queue order.
"""

import hashlib
import pathlib

import relate

HERE = pathlib.Path(__file__).resolve().parent
WORKLIST = HERE / "worklist.cypher"
MONEY_KINDS = ["Bank payment", "Customs declaration", "Taxpayer account entry"]

WRITE = """
UNWIND $fs AS x
CREATE (f:Finding {id: x.id, check: x.check, title: x.title, key: x.key, members: x.members, value: x.value,
                   why: x.why, version: x.version, refs: x.refs})
WITH f, x
UNWIND x.members AS m
MERGE (t:Taxpayer {id: m})
CREATE (f)-[:ON]->(t)
"""

CITE = """
UNWIND $cs AS c
MATCH (f:Finding {id: c.finding})
MERGE (r:Record {id: c.id})
  ON CREATE SET r.kind = c.kind, r.party = c.party, r.amount = c.amount
CREATE (f)-[:CITES {seq: c.seq}]->(r)
"""


def version(iid, folder=HERE):
    return hashlib.sha256((pathlib.Path(folder) / f"{iid}.cypher").read_bytes()).hexdigest()[:12]


def key(members):
    return "+".join(members)


def fid(h):
    return f"{h['check']}:{key(h['members'])}"


def amount(v):
    try:
        return float(v) if v is not None else None
    except (TypeError, ValueError):
        return None


def write(db, hits, rec):
    """Write the hits as Finding nodes into `db` (a writable Relate graph); `rec` = records.lookup of their refs."""
    vs = {}
    fs = [{"id": fid(h), "check": h["check"], "title": h.get("title"), "key": key(h["members"]),
           "members": list(h["members"]), "value": float(h["value"]), "why": h.get("why"),
           "version": vs.setdefault(h["check"], version(h["check"])), "refs": list(h["refs"])} for h in hits]
    if fs:
        db.execute(WRITE, {"fs": fs})
    cs = [{"finding": fid(h), "id": x, "seq": i, "kind": rec[x]["kind"], "party": rec[x]["party"],
           "amount": amount(rec[x]["amount"])} for h in hits for i, x in enumerate(h["refs"])]
    if cs:
        db.execute(CITE, {"cs": cs})
    return db


def graph(hits, rec, routing="file"):
    """A fresh in-memory Relate graph holding the findings (use it on the thread that made it), with the routing
    settings and each check's route (tracelink/routing.py, step pd1) that checks/worklist.cypher reads. `routing`:
    "file" reads checks/routing.json; None leaves them out (every case then opens in Prepare)."""
    from tracelink import routing as RT
    db = write(relate.connect(":memory:"), hits, rec)
    return RT.write(db, RT.load() if routing == "file" else routing)


def worklist(db, slots):
    """The cases in queue order: [{key, members [{id, amount}], addressee, findings [finding id], lead, value,
    position, status}]."""
    return [dict(r) for r in db.execute(query(), {"money": MONEY_KINDS, "slots": slots})]


def query():
    return text(WORKLIST)


WHATIF = HERE / "whatif.cypher"

SIDES = """
UNWIND $fs AS x
CREATE (:Finding {id: x.id, check: x.check, key: x.key, members: x.members, side: x.side, seq: x.seq})
"""


def text(path):
    """A .cypher file without its comment lines."""
    return "\n".join(ln for ln in pathlib.Path(path).read_text().splitlines() if not ln.startswith("//"))


def compare(db, before, after, ref=None):
    """Which findings a guess adds and takes away, worked out by checks/whatif.cypher in `db` (the throwaway graph):
    {"added": [hit], "gone": [hit], "before": n, "after": n} (counts on `ref`, None without one)."""
    fs, hit = [], {}
    for side, hs in (("before", before), ("after", after)):
        for h in hs:
            i = f"{side}:{fid(h)}"
            if i in hit:
                continue
            hit[i] = h
            fs.append({"id": i, "check": h["check"], "key": key(sorted(h["members"])), "members": list(h["members"]),
                       "side": side, "seq": len(fs)})
    if fs:
        db.execute(SIDES, {"fs": fs})
    rows = [dict(r) for r in db.execute(text(WHATIF), {"ref": ref})]
    r = rows[0] if rows else {"added": [], "gone": [], "before": 0, "after": 0}
    return {"added": [hit[i] for i in r["added"]], "gone": [hit[i] for i in r["gone"]],
            "before": r["before"] if ref else None, "after": r["after"] if ref else None}


RECHECK = HERE / "recheck.cypher"

SEALED = """
UNWIND $fs AS x
CREATE (:Finding {id: x.id, check: x.check, key: x.key, members: x.members, value: x.value, why: x.why,
                  refs: x.refs, side: x.side})
"""


def recheck(officer, now):
    """What differs between the officer's sealed result and the findings now, worked out by checks/recheck.cypher in a
    throwaway graph: [{what 'gone'|'new'|'changed', officer hit or None, now hit or None, fields, uncited, cited}]."""
    fs, hit = [], {}
    for side, hs in (("officer", officer), ("now", now)):
        for h in {fid(h): h for h in hs}.values():   # one finding per check and firms; the last one wins
            i = f"{side}:{fid(h)}"
            hit[i] = h
            fs.append({"id": i, "check": h["check"], "key": key(h["members"]), "members": list(h["members"]),
                       "value": h.get("value"), "why": h.get("why"), "refs": list(h.get("refs") or []), "side": side})
    db = relate.connect(":memory:")
    try:
        if fs:
            db.execute(SEALED, {"fs": fs})
        rows = [dict(r) for r in db.execute(text(RECHECK))]
    finally:
        db.close()
    out = []
    for r in rows:
        a = hit[r["finding"]]
        b = hit[r["now"]] if r["now"] else None
        out.append({"what": r["what"], "officer": a if r["what"] != "new" else None,
                    "now": b if r["what"] == "changed" else (a if r["what"] == "new" else None),
                    "fields": list(r["fields"] or []), "uncited": sorted(set(r["uncited"] or [])),
                    "cited": sorted(set(r["cited"] or []))})
    return out
