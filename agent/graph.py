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
from tracelink import names  # noqa: E402

MAX_ROWS = 200
ASK_ROWS = 50      # rows any one of Ask's fixed questions returns
PEER_MIN = 5       # importers a peer price needs
PATH_MAX = 6       # links in path_between's chain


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
    if hasattr(v, "start_node_element_id") and hasattr(v, "properties"):   # a link from the office store (office.GRel)
        return {"type": v.type, **{k: plain(x) for k, x in dict(v.properties).items()}}
    if hasattr(v, "relationships") and hasattr(v, "nodes"):                # ... a path (office.GPath)
        return [plain(x) for x in v]
    if hasattr(v, "start_node") and hasattr(v, "items"):    # a relationship from a Bolt office store (neo4j driver)
        return {"type": v.type, **{k: plain(x) for k, x in v.items()}}
    if hasattr(v, "labels") and hasattr(v, "items"):        # ... and a node
        return {"labels": sorted(v.labels), **{k: plain(x) for k, x in v.items()}}
    if hasattr(v, "to_native"):                             # Bolt dates and times
        return plain(v.to_native())
    return str(v)


SOURCES_MAX = 200   # ids opened per "Check the brief's sources"


class Graph:
    def __init__(self, store):
        self.store = str(store)
        self.db = relate.connect(self.store, read_only=True)
        self.params = checks.params(self.db)
        self._hits = None

    @classmethod
    def on(cls, db, hits=None, store=""):
        """The same tools on a connection someone else owns: the office store (Relate file or Bolt), or a case copy.
        `hits` are the nine checks' findings when they are known already (the office store's, from the server)."""
        g = cls.__new__(cls)
        g.store, g.db, g._hits = str(store), db, hits
        g.params = checks.params(db)
        return g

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

    def find_name(self, name):
        """Taxpayers, people and foreign parties by name, as the register, customs or a bank wrote it (typos too).
        Each says which records tie each spelling to it; register entries sharing a name are never merged."""
        found = names.find(self.rows, name, 8)
        for e in found:
            e.pop("score", None)
        return {"query": name, "found": found,
                "rule": "A spelling counts for a taxpayer only through a record: the register, a customs entry "
                        "quoting its tax number, or a bank account the bank lists as its own."}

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

    def sources(self, ids):
        """Open each cited id in the store, as "Check the brief's sources" does: whether it is there and what it is
        (a node's label, or "Register row" for the source record behind a link)."""
        ids = [str(i) for i in dict.fromkeys(ids)][:SOURCES_MAX]
        kinds = {r["id"]: (r["labels"] or ["Record"])[0] for r in self.rows(
            "UNWIND $ids AS i MATCH (n {id: i}) RETURN n.id AS id, labels(n) AS labels", {"ids": ids})}
        rest = [i for i in ids if i not in kinds]
        if rest:
            for r in self.rows("UNWIND $ids AS i MATCH ()-[r]->() WHERE r.sourcePk = i RETURN DISTINCT r.sourcePk AS id",
                               {"ids": rest}):
                kinds[r["id"]] = "Register row"
        return [{"id": i, "found": i in kinds, "kind": kinds.get(i)} for i in ids]

    def cards(self, ids):
        """A short card for each id that names a record: a node's kind and values, or for a register row the link it
        stands for (who, what, whom). For the briefing panel, so every citation opens on the record itself."""
        ids = list(dict.fromkeys(ids))[:200]
        out = {}
        for r in self.rows("UNWIND $ids AS i MATCH (n {id: i}) RETURN n.id AS id, n AS n", {"ids": ids}):
            n = r["n"]
            out[r["id"]] = {"kind": (n.pop("labels") or ["Record"])[0], "values": {k: v for k, v in n.items() if k != "id"}}
        pays = [i for i, c in out.items() if c["kind"] == "Payment"]
        if pays:   # who paid whom: the holders of the two accounts
            for r in self.rows("""UNWIND $ids AS i MATCH (p:Payment {id: i})-[:PAID_FROM]->(a:BankAccount)
                    MATCH (p)-[:PAID_TO]->(b:BankAccount)
                    OPTIONAL MATCH (x)-[:HOLDS]->(a) OPTIONAL MATCH (y)-[:HOLDS]->(b)
                    RETURN i AS id, x.id AS fromId, x.label AS fromName, y.id AS toId, y.label AS toName,
                           a.id AS fromAcc, b.id AS toAcc""",
                               {"ids": pays}):
                out[r["id"]]["link"] = {"type": "PAID", "from": r["fromId"], "fromName": r["fromName"],
                                        "to": r["toId"], "toName": r["toName"], "fromAccount": r["fromAcc"],
                                        "toAccount": r["toAcc"]}
        rest = [i for i in ids if i not in out]
        if rest:
            for r in self.rows("""UNWIND $ids AS i MATCH (a)-[r]->(b) WHERE r.sourcePk = i
                    RETURN i AS id, type(r) AS type, a.id AS fromId, a.label AS fromName, b.id AS toId,
                           b.label AS toName, r AS r""", {"ids": rest}):
                if r["id"] in out:
                    continue
                vals = {k: v for k, v in r["r"].items() if k not in ("type", "sourcePk", "evidenceIds")}
                out[r["id"]] = {"kind": "Register row", "link": {"type": r["type"], "from": r["fromId"],
                                "fromName": r["fromName"], "to": r["toId"], "toName": r["toName"]}, "values": vals}
        return out

    # ---------- Ask's fixed questions (step 4zp): parameterised, read-only, bounded; no model-written Cypher ----------
    def payments_between(self, a, b):
        """Bank payments between the accounts two parties hold, both ways (at most ASK_ROWS), with the totals."""
        rows = self.rows("""
            MATCH (x {id: $a})-[:HOLDS]->(xa:BankAccount)<-[r1:PAID_FROM|PAID_TO]-(p:Payment)
                  -[r2:PAID_FROM|PAID_TO]->(xb:BankAccount)<-[:HOLDS]-(y {id: $b})
            WHERE type(r1) <> type(r2) AND xa <> xb
            RETURN DISTINCT p.id AS payment, CASE type(r1) WHEN 'PAID_FROM' THEN $a ELSE $b END AS payer,
                   CASE type(r1) WHEN 'PAID_FROM' THEN $b ELSE $a END AS payee,
                   CASE type(r1) WHEN 'PAID_FROM' THEN x.label ELSE y.label END AS payerName,
                   CASE type(r1) WHEN 'PAID_FROM' THEN y.label ELSE x.label END AS payeeName, p.amount AS amount,
                   p.valueDate AS date
            ORDER BY date, payment""", {"a": a, "b": b})
        tot = {}
        for r in rows:
            k = f"{r['payer']} to {r['payee']}"
            tot[k] = round(tot.get(k, 0) + (r["amount"] or 0), 2)
        return {"a": a, "b": b, "payments": rows[:ASK_ROWS], "n": len(rows), "totals": tot,
                "truncated": len(rows) > ASK_ROWS}

    def common_people(self, a, b):
        """People the company register lists as directing or owning both firms; and pairs of register entries one slip
        of the pen apart (R4's rule), which may be one person entered twice and are never merged."""
        same = self.rows("""
            MATCH (p:Person)-[ra:DIRECTS|OWNS]->(:Taxpayer {id: $a}) MATCH (p)-[rb:DIRECTS|OWNS]->(:Taxpayer {id: $b})
            RETURN p.id AS person, p.label AS name, type(ra) AS roleA, ra.sharePct AS pctA, ra.sourcePk AS rowA,
                   type(rb) AS roleB, rb.sharePct AS pctB, rb.sourcePk AS rowB LIMIT $n""", {"a": a, "b": b, "n": ASK_ROWS})
        near = self.rows("""
            MATCH (p:Person)-[ra:DIRECTS|OWNS]->(:Taxpayer {id: $a})
            MATCH (p)-[:SAME_NAME]-(q:Person)-[rb:DIRECTS|OWNS]->(:Taxpayer {id: $b})
            RETURN p.id AS personA, p.label AS nameA, q.id AS personB, q.label AS nameB, ra.sourcePk AS rowA,
                   rb.sourcePk AS rowB LIMIT $n""", {"a": a, "b": b, "n": ASK_ROWS})
        return {"a": a, "b": b, "both": same, "oneSlipApart": near,
                "rule": "oneSlipApart pairs may be one person entered twice, or two people; the register keeps them "
                        "apart and Tracelink never merges them."}

    def declarations_from(self, tin, supplier=""):
        """Customs declarations a firm imported, from one supplier (id or name as written) or all, newest last."""
        rows = self.rows("""
            MATCH (d:Declaration)-[:IMPORTED_BY]->(:Taxpayer {id: $tin}) MATCH (d)-[:SUPPLIED_BY]->(f)
            WHERE $s = '' OR f.id = $s OR toLower(f.label) = toLower($s)
            RETURN d.id AS declaration, f.id AS supplier, f.label AS supplierName, d.hsCode AS hs,
                   d.customsValue AS value, d.units AS units, d.dateRegistered AS date
            ORDER BY date, declaration""", {"tin": tin, "s": supplier or ""})
        return {"tin": tin, "supplier": supplier or None, "declarations": rows[:ASK_ROWS], "n": len(rows),
                "total": round(sum(r["value"] or 0 for r in rows), 2), "truncated": len(rows) > ASK_ROWS}

    def same_place(self, tin):
        """Other parties at the firm's registered addresses or holding its bank accounts, with the register rows."""
        rows = self.rows("""
            MATCH (t:Taxpayer {id: $tin})-[l1:LOCATED_AT|HOLDS]->(x)<-[l2:LOCATED_AT|HOLDS]-(o) WHERE o <> t
            RETURN CASE type(l1) WHEN 'HOLDS' THEN 'bank account' ELSE 'address' END AS shares, x.id AS place,
                   x.label AS placeName, x.knownShared AS knownShared, o.id AS other, o.label AS otherName,
                   labels(o)[0] AS kind, l1.sourcePk AS rowFirm, l2.sourcePk AS rowOther
            ORDER BY shares, other LIMIT $n""", {"tin": tin, "n": ASK_ROWS})
        return {"tin": tin, "shared": rows}

    def near_names(self, name):
        """Office-wide: register entries for people with this name (or this person id) and the entries one slip of the pen
        away from them (R4's rule: one letter dropped, doubled or swapped), with the firms each one directs or owns.
        Code finds the candidates; nothing is merged."""
        people = self.rows("""
            MATCH (p:Person) WHERE p.id = $name OR toLower(p.label) = toLower($name)
            OPTIONAL MATCH (p)-[:SAME_NAME]-(q:Person)
            WITH collect(DISTINCT p) + collect(DISTINCT q) AS ps UNWIND ps AS x WITH DISTINCT x
            OPTIONAL MATCH (x)-[r:DIRECTS|OWNS]->(t:Taxpayer)
            RETURN x.id AS person, x.label AS name, collect({firm: t.id, firmName: t.label, role: type(r),
                   row: r.sourcePk}) AS firms ORDER BY person LIMIT $n""", {"name": name, "n": ASK_ROWS})
        for p in people:
            p["firms"] = [f for f in p["firms"] if f.get("firm")]
        return {"name": name, "people": people,
                "rule": "Entries listed here may be one person or several. Only a document from the firm or the "
                        "registrar settles it; Tracelink never merges them."}

    def peer_price(self, hs, tin=""):
        """Office-wide: the median declared unit value of these goods (HS code) across every importer, and the firm's own.
        Refused when fewer than PEER_MIN importers bring the goods in: too few to compare against."""
        per = self.rows("""
            MATCH (d:Declaration {hsCode: $hs})-[:IMPORTED_BY]->(t:Taxpayer)
            WITH t, sum(d.customsValue) AS v, sum(d.units) AS n WHERE n > 0
            RETURN t.id AS tin, v / n AS unit ORDER BY unit""", {"hs": hs})
        if len(per) < PEER_MIN:
            return {"hs": hs, "importers": len(per), "refused": True,
                    "why": f"only {len(per)} importer{'s' * (len(per) != 1)} bring in HS {hs}; a peer price needs at "
                           f"least {PEER_MIN}"}
        us = sorted(r["unit"] for r in per)
        m = len(us) // 2
        med = us[m] if len(us) % 2 else (us[m - 1] + us[m]) / 2
        out = {"hs": hs, "importers": len(per), "median": round(med, 2), "refused": False}
        if tin:
            own = self.rows("""MATCH (d:Declaration {hsCode: $hs})-[:IMPORTED_BY]->(:Taxpayer {id: $tin})
                RETURN d.id AS declaration, d.customsValue AS value, d.units AS units ORDER BY declaration""",
                            {"hs": hs, "tin": tin})
            n = sum(r["units"] or 0 for r in own)
            out["firm"] = {"tin": tin, "declarations": own[:ASK_ROWS],
                           "unit": round(sum(r["value"] or 0 for r in own) / n, 2) if n else None}
        return out

    def path_between(self, a, b):
        """Office-wide: one shortest chain of source records joining two parties (derived links left out, so every step is
        a record), at most PATH_MAX steps (none if longer)."""
        r = self.rows(f"""
            MATCH p = shortestPath((x {{id: $a}})-[*..{PATH_MAX}]-(y {{id: $b}}))
            WHERE none(r IN relationships(p) WHERE r.status = 'derived')
            RETURN [n IN nodes(p) | {{id: n.id, name: n.label, kind: labels(n)[0]}}] AS nodes,
                   [r IN relationships(p) | {{type: type(r), row: r.sourcePk}}] AS links LIMIT 1""", {"a": a, "b": b})
        if not r:
            return {"a": a, "b": b, "found": False, "why": f"no chain of at most {PATH_MAX} links joins them"}
        return {"a": a, "b": b, "found": True, **r[0]}

    def taxpayers(self):
        return self.rows("MATCH (t:Taxpayer) RETURN t.id AS id, t.label AS name, t.sector AS sector, "
                         "t.status AS status ORDER BY id")


TOOLS = {
    "schema": ("What is in the graph: labels, relationship types, window and money floor.", {}),
    "taxpayer": ("Register details and connections of one taxpayer.", {"tin": "taxpayer id, e.g. NV-T-012"}),
    "money": ("Bank payments in and out of a taxpayer's accounts by counterparty.", {"tin": "taxpayer id"}),
    "find_name": ("Find a taxpayer, person or foreign party by name when you have no id: as the register, customs "
                  "or a bank wrote it, typos included. Says which records tie each spelling to it; namesakes stay "
                  "separate.", {"name": "a name, e.g. ELM MINRALS (PTY)"}),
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
        if name == "find_name":
            return g.find_name(args["name"])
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
