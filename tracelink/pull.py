"""Records the agent cites from the office store, pulled into the case's own copy (step 4zr, research 95 option 3).

Brief me reads the case's records from the office store (the Neo4j graph server when it runs, else data/demo.rl).
The case copy (tracelink/casecopy.py) holds the firm "two steps out", so nearly everything the agent cites is already
in it. A cited record that is not is copied in before the facts check, so the check, the sealed case file and a
reviewer all see the same records. Each pulled node carries where and when it came from and a fingerprint of what it
said then:

    pulledFrom   the office store's engine ("Neo4j", "NornicDB" or "demo file")
    pulledAt     UTC time of the read
    pulledSha256 sha256 of its properties as read (sorted JSON)

What comes with a cited record is what its card and the facts check need: the record, its direct neighbours, and the
holders of any bank account among them (who paid whom). For a register row (the source record behind a link, e.g.
customs:CUS-00035) it is the link and its two ends. Nothing already in the copy is written again. Reads on the office
store are plain reads; the only writes go to the case copy.
"""

import datetime as dt
import hashlib
import json

from tracelink import dump as D

Q_IS_NODE = "UNWIND $ids AS i MATCH (n {id: i}) RETURN DISTINCT n.id AS id"
Q_IS_ROW = ("UNWIND $ids AS i MATCH (a)-[r]->(b) WHERE r.sourcePk = i "
            "RETURN DISTINCT i AS id, a.id AS a, b.id AS b")
Q_NEAR = "UNWIND $ids AS i MATCH (n {id: i})-[]-(m) RETURN DISTINCT m.id AS id, labels(m) AS labels"
Q_HOLDERS = "UNWIND $ids AS i MATCH (h)-[:HOLDS]->(a:BankAccount {id: i}) RETURN DISTINCT h.id AS id"
Q_NODES = "MATCH (n) WHERE n.id IN $ids RETURN labels(n) AS labels, properties(n) AS props"
Q_LINKS = ("MATCH (a)-[r]->(b) WHERE a.id IN $ids AND b.id IN $ids "
           "RETURN a.id AS s, labels(a) AS al, type(r) AS type, properties(r) AS props, b.id AS e, labels(b) AS bl")
Q_HAVE_LINKS = ("UNWIND $pairs AS p MATCH (a {id: p[0]})-[r]->(b {id: p[1]}) "
                "RETURN DISTINCT a.id AS s, type(r) AS type, b.id AS e")

KEEP_OUT = {"GraphMeta", "CaseCopy", "Guess", "AgentRun", "StepRun", "Step", "Procedure", "Setting",
            "AgentText", "WritingRule"}


def rows(db, q, p=None):
    return [dict(r) for r in db.execute(q, p or {})]


def fingerprint(props):
    return hashlib.sha256(json.dumps(props, sort_keys=True, separators=(",", ":"), default=str).encode()).hexdigest()


def present(db, ids):
    """Which of these ids are in `db`: as a node, or as the source record behind a link."""
    ids = [str(i) for i in dict.fromkeys(ids) if i]
    if not ids:
        return set()
    have = {r["id"] for r in rows(db, Q_IS_NODE, {"ids": ids})}
    rest = [i for i in ids if i not in have]
    if rest:
        have |= {r["id"] for r in rows(db, Q_IS_ROW, {"ids": rest})}
    return have


def gather(office, ids):
    """What a pull of `ids` needs from the office store: node rows and link rows (tracelink/dump.py's shape).
    Returns (nodes, links, found ids)."""
    ids = [str(i) for i in dict.fromkeys(ids) if i]
    nodes = {r["id"] for r in rows(office, Q_IS_NODE, {"ids": ids})}
    row_ends = rows(office, Q_IS_ROW, {"ids": [i for i in ids if i not in nodes]})
    found = nodes | {r["id"] for r in row_ends}
    want = set(nodes) | {x for r in row_ends for x in (r["a"], r["b"]) if x}
    near = rows(office, Q_NEAR, {"ids": sorted(nodes)})
    want |= {r["id"] for r in near if r["id"] and not KEEP_OUT & set(r["labels"])}
    accounts = [r["id"] for r in near if "BankAccount" in (r["labels"] or [])]
    want |= {r["id"] for r in rows(office, Q_HOLDERS, {"ids": accounts}) if r["id"]}
    want = sorted(want)
    node_rows = [r for r in rows(office, Q_NODES, {"ids": want}) if not KEEP_OUT & set(r["labels"])]
    link_rows = rows(office, Q_LINKS, {"ids": want})
    return node_rows, link_rows, found


def write(copy, nodes, links, source, at=None):
    """Write what `gather` read into the case copy: nodes not in it yet (marked as pulled), and links not in it yet
    with at least one end new. Returns (nodes written, links written)."""
    at = at or dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    have = present(copy, [n["props"].get("id") for n in nodes])
    new_nodes = []
    for n in nodes:
        p = dict(n["props"])
        if p.get("id") in have:
            continue
        sha = fingerprint(p)
        new_nodes.append({"labels": n["labels"], "props": {**p, "pulledFrom": source, "pulledAt": at,
                                                           "pulledSha256": sha}})
    new_ids = {n["props"]["id"] for n in new_nodes}
    cand = [lk for lk in links if lk["s"] in new_ids or lk["e"] in new_ids]
    if not new_nodes and not cand:
        return 0, 0
    script = D.build(new_nodes, cand)
    for b in script["batches"]:
        if b["rows"] is not None:          # the copy has its indexes already
            copy.execute(b["cypher"], {"rows": b["rows"]})
    if hasattr(copy, "flush"):
        copy.flush()
    return len(new_nodes), len(cand)


def pulled_ids(copy):
    """The records an earlier run pulled into this copy (for "Get changes", which makes the copy again)."""
    return [r["id"] for r in rows(copy, "MATCH (n) WHERE n.pulledFrom IS NOT NULL RETURN n.id AS id ORDER BY id")]
