"""The agent's only way into the data: a Relate store opened read-only.

Relate refuses every write on a read-only connection, so a tool call can look but never change the graph.
Each tool returns plain JSON-able data and the record ids it touched, so any claim can be checked later.
"""

import datetime as dt
import json
import pathlib
import sys

import relate

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from checks import run as checks  # noqa: E402

MAX_ROWS = 200


def plain(v):
    """Relate values -> JSON: nodes and relationships become small dicts, dates become ISO strings."""
    if isinstance(v, relate.Node):
        return {"labels": sorted(v.labels), **{k: plain(x) for k, x in dict(v.properties).items()}}
    if isinstance(v, relate.Relationship):
        return {"type": v.type, **{k: plain(x) for k, x in dict(v.properties).items()}}
    if isinstance(v, relate.Path):
        return [plain(x) for x in v]
    if isinstance(v, (dt.date, dt.datetime)):
        return v.isoformat()
    if isinstance(v, (list, tuple)):
        return [plain(x) for x in v]
    if isinstance(v, dict):
        return {k: plain(x) for k, x in v.items()}
    if v is None or isinstance(v, (str, int, float, bool)):
        return v
    return str(v)


class Graph:
    def __init__(self, store):
        self.store = str(store)
        self.db = relate.connect(self.store, read_only=True)
        self.params = checks.params(self.db)
        self._hits = None

    def rows(self, q, p=None):
        return [plain(dict(r)) for r in self.db.execute(q, p or {})]

    # ---------- tools ----------
    def schema(self):
        """Node labels with counts, relationship types with counts, and the window and floor the checks use."""
        labels = self.rows("MATCH (n) UNWIND labels(n) AS l RETURN l AS label, count(*) AS n ORDER BY label")
        rels = self.rows("MATCH ()-[r]->() RETURN type(r) AS type, count(*) AS n ORDER BY type")
        return {"labels": labels, "relationships": rels, "window": [self.params["from"], self.params["to"]],
                "floor": self.params["floor"], "currency": "XTS",
                "note": "Derived links SHARES_DIRECTOR/ADDRESS/ACCOUNT/AGENT join two Taxpayers; `via` names what "
                        "they share and `evidenceIds` the register rows behind it."}

    def cypher(self, query, params=None):
        """Run a read-only Cypher query. Writes are refused by the engine. At most MAX_ROWS rows come back."""
        try:
            out = self.rows(query, params or {})
        except Exception as e:      # the model sees the error and can fix its query
            return {"error": str(e)[:500]}
        return {"rows": out[:MAX_ROWS], "truncated": len(out) > MAX_ROWS}

    def hits(self):
        if self._hits is None:
            self._hits = checks.run(self.db)
        return self._hits

    def run_checks(self, tin=None):
        """What the nine relationship checks find, for one taxpayer or for everyone."""
        hs = self.hits()
        return [h for h in hs if tin is None or tin in h["members"]]

    def taxpayer(self, tin):
        """One taxpayer: register details, who and what it is connected to, and record counts."""
        t = self.rows("MATCH (t:Taxpayer {id: $id}) RETURN t", {"id": tin})
        if not t:
            return {"error": f"no taxpayer {tin}"}
        q = """
        MATCH (t:Taxpayer {id: $id})
        OPTIONAL MATCH (h)-[r:DIRECTS|OWNS]->(t)
        WITH t, collect(DISTINCT {who: h.id, name: h.label, role: type(r), sharePct: r.sharePct, ref: r.sourcePk}) AS roles
        OPTIONAL MATCH (t)-[:LOCATED_AT]->(a:Address)
        OPTIONAL MATCH (t)-[:HOLDS]->(b:BankAccount)
        OPTIONAL MATCH (t)-[s:SHARES_DIRECTOR|SHARES_ADDRESS|SHARES_ACCOUNT|SHARES_AGENT]-(o:Taxpayer)
        RETURN roles, collect(DISTINCT a.label) AS addresses, collect(DISTINCT b.id) AS accounts,
               collect(DISTINCT {link: type(s), other: o.id, name: o.label, via: s.via, knownShared: s.knownShared,
                                 refs: s.evidenceIds}) AS links"""
        info = self.rows(q, {"id": tin})[0]
        counts = self.rows("""
            MATCH (t:Taxpayer {id: $id})
            CALL { WITH t MATCH (t)-[:FILED]->(r:Return) RETURN count(r) AS returns }
            CALL { WITH t MATCH (t)<-[:IMPORTED_BY]-(d:Declaration) RETURN count(d) AS declarations }
            CALL { WITH t MATCH (t)-[:HOLDS]->(:BankAccount)<-[:PAID_FROM|PAID_TO]-(p:Payment) RETURN count(p) AS payments }
            RETURN returns, declarations, payments""", {"id": tin})[0]
        info["links"] = [x for x in info["links"] if x.get("other")]
        info["roles"] = [x for x in info["roles"] if x.get("who")]
        return {"taxpayer": t[0]["t"], **info, "counts": counts}

    def money(self, tin):
        """Bank payments in and out of the taxpayer's accounts, grouped by counterparty, with payment ids."""
        return self.rows("""
            MATCH (t:Taxpayer {id: $id})-[:HOLDS]->(x:BankAccount)
            MATCH (p:Payment)-[d:PAID_FROM|PAID_TO]->(x)
            MATCH (p)-[:PAID_FROM|PAID_TO]->(y:BankAccount) WHERE y <> x
            OPTIONAL MATCH (o)-[:HOLDS]->(y)
            WITH CASE type(d) WHEN 'PAID_FROM' THEN 'out' ELSE 'in' END AS dir, o, y, p
            RETURN dir, o.id AS counterparty, o.label AS name, y.country AS country, count(p) AS n,
                   sum(p.amount) AS total, collect(p.id)[0..12] AS payments
            ORDER BY total DESC""", {"id": tin})

    def record(self, rid):
        """Any record or party by id, with its direct neighbours."""
        r = self.rows("""MATCH (n {id: $id}) OPTIONAL MATCH (n)-[r]-(m)
            RETURN n, collect({rel: type(r), out: startNode(r) = n, other: m.id, label: m.label,
                               labels: labels(m)})[0..40] AS next""", {"id": rid})
        return r[0] if r else {"error": f"no record {rid}"}

    def exists(self, ids):
        """Which of these ids name a node, or the source record behind a link, in the graph."""
        ids = list(dict.fromkeys(ids))
        nodes = {r["id"] for r in self.rows("UNWIND $ids AS i MATCH (n {id: i}) RETURN n.id AS id", {"ids": ids})}
        rest = [i for i in ids if i not in nodes]
        pks = set()
        if rest:
            pks = {r["id"] for r in self.rows(
                "UNWIND $ids AS i MATCH ()-[r]->() WHERE r.sourcePk = i RETURN DISTINCT r.sourcePk AS id", {"ids": rest})}
        return {i: (i in nodes or i in pks) for i in ids}

    def taxpayers(self):
        return self.rows("MATCH (t:Taxpayer) RETURN t.id AS id, t.label AS name, t.sector AS sector, "
                         "t.status AS status ORDER BY id")


TOOLS = {
    "schema": ("What is in the graph: labels, relationship types, window and money floor.", {}),
    "taxpayer": ("Register details and connections of one taxpayer.", {"tin": "taxpayer id, e.g. NV-T-012"}),
    "money": ("Bank payments in and out of a taxpayer's accounts by counterparty.", {"tin": "taxpayer id"}),
    "run_checks": ("Hits of the nine relationship checks for one taxpayer (or all if tin is empty).",
                   {"tin": "taxpayer id or empty"}),
    "record": ("One record or party by id with its neighbours.", {"id": "any node id"}),
    "cypher": ("Run a read-only Cypher query on the Relate graph (writes are refused). Use $params, not string "
               "building. Up to 200 rows.", {"query": "Cypher", "params": "JSON object of parameters"}),
}


def call(g, name, args):
    """Dispatch a tool call by name; bad calls come back as {'error': ...} for the model to fix."""
    try:
        if name == "schema":
            return g.schema()
        if name == "taxpayer":
            return g.taxpayer(args["tin"])
        if name == "money":
            return g.money(args["tin"])
        if name == "run_checks":
            return g.run_checks(args.get("tin") or None)
        if name == "record":
            return g.record(args["id"])
        if name == "cypher":
            p = args.get("params") or {}
            if isinstance(p, str):
                p = json.loads(p or "{}")
            return g.cypher(args["query"], p)
    except Exception as e:
        return {"error": f"{type(e).__name__}: {e}"[:500]}
    return {"error": f"unknown tool {name}"}
