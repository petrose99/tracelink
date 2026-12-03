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


def graph(hits, rec):
    """A fresh in-memory Relate graph holding the findings (use it on the thread that made it)."""
    return write(relate.connect(":memory:"), hits, rec)


def worklist(db, slots):
    """The cases in queue order: [{key, members [{id, amount}], addressee, findings [finding id], lead, value,
    position, status}]."""
    return [dict(r) for r in db.execute(query(), {"money": MONEY_KINDS, "slots": slots})]


def query():
    return "\n".join(ln for ln in WORKLIST.read_text().splitlines() if not ln.startswith("//"))
