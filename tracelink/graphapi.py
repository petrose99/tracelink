"""The graph explorer on Relate: search, one node, expand, the legend, and a read-only Cypher box.

Every answer comes from Cypher run on a read-only connection to the office store: the office's graph server over
Bolt (read transactions, tracelink/office.py) when it runs, else the read-only Relate connection on data/demo.rl,
which then plays the office store. Nothing can change either. The shapes follow Neo4j Browser's model, which the front-end draws:

  node          {id, labels, kind, caption, properties, expandable, hub, opens, degree?}
  relationship  {id, type, caption, family, status, start, end, dateKind, date, dates, validFrom, validTo, period,
                 dateBasis, properties}

`id` is the stored `id` property (NV-T-047, PAY-00012, ADR-...). A relationship's id is a short hash of its start,
type, end and source row, so it is the same on every request and after a restart.

Rules kept from the case drawing:
  - A clearing agent is a hub: one counted dot, never opened through. SHARES_AGENT lines (which always run through
    one) are never returned, by expand or by the Cypher box.
  - GraphMeta (the build stamp) is not a dot.
  - Caps: expand 25 lines by default, 100 at most; search 10, at most 25; the Cypher box 500 rows, 10 s.

The Cypher box has three guards, each enough on its own:
  1. a word filter that refuses write and admin clauses with a plain reason (strings and comments taken out first);
  2. the store itself: Relate is opened read_only=True (WriteOnReadOnlyAccessDatabase), and the office server runs
     the box in a read transaction, so either engine refuses any write;
  3. a timeout (Relate's `statement_timeout`, the server's transaction timeout), and reading stops at MAX_ROWS rows.
"""

import datetime as dt
import hashlib
import re
import time

import relate

from tracelink import names
from tracelink import office as O

# Graph values from either store: Relate's own, or the office store's over Bolt (tracelink/office.py).
NODE, REL, PATH = (relate.Node, O.GNode), (relate.Relationship, O.GRel), (relate.Path, O.GPath)

# ── vocabulary ───────────────────────────────────────────────────────────────

HIDDEN_TYPES = frozenset({"SHARES_AGENT"})
HUB_LABELS = frozenset({"ClearingAgent"})
SKIP_LABELS = frozenset({"GraphMeta", "LinkageRun"})
RECORD_LABELS = ("Payment", "Declaration", "Invoice", "Return", "LedgerEntry")

EXPAND_LIMIT, EXPAND_MAX, EXPAND_RAW = 25, 100, 2_000
SEARCH_LIMIT, SEARCH_MAX, SEARCH_RAW = 10, 25, 200
ACCEPTS = "A firm, person, account or record id (NV-T-047), or a name as any record writes it"
QUERY_MIN, QUERY_MAX = 2, 80
ID = re.compile(r"^[A-Za-z0-9_.:-]{1,120}\Z")

# "Who else does this party deal with?" (4u): from a party, every taxpayer it connects to and the records between them.
DEALS_KINDS = ("Person", "ClearingAgent", "Address", "ForeignParty", "BankAccount")
DEALS_THIS = {"Person": "this person", "ClearingAgent": "this agent", "Address": "this address",
              "ForeignParty": "this party abroad", "BankAccount": "this account"}
DEALS_DIRECT = {"DIRECTS": "Director of it (company register)", "OWNS": "Owns shares in it (company register)",
                "LOCATED_AT": "Registered at {this} (taxpayer register)", "HOLDS": "Holds {this} (bank registry)"}
DEALS_VIA = {"DECLARED_BY:Declaration": "Customs entries {this} cleared for it",
             "SUPPLIED_BY:Declaration": "Customs entries: it imported goods from {this}",
             "SUPPLIED_BY:Invoice": "Invoices from {this} billed to it",
             "DISCLOSES_RELATED:Return": "Its tax return names {this} as a related party",
             "REPORTS_PAYEE:Return": "Its withholding tax return reports paying {this}"}
DEALS_PAID = {"PAID_FROM": "Bank payments from {this} to it", "PAID_TO": "Bank payments from it to {this}"}
DEALS_ORDER = ["DIRECTS", "OWNS", "LOCATED_AT", "HOLDS", "DISCLOSES_RELATED", "REPORTS_PAYEE", "DECLARED_BY",
               "SUPPLIED_BY", "PAID_TO", "PAID_FROM"]
DEALS_MAX, DEALS_RECORDS, DEALS_RAW = 200, 12, 5_000

REL_CAPTION = {
    "FILED": "Filed", "HOLDS": "Holds this bank account", "LOCATED_AT": "At this address", "DIRECTS": "Director",
    "OWNS": "Owner", "IMPORTED_BY": "Imported by", "SUPPLIED_BY": "Supplied by",
    "DECLARED_BY": "Cleared by (clearing agent)", "BILLED_TO": "Billed to", "PAID_FROM": "Paid from",
    "PAID_TO": "Paid to", "DISCLOSES_RELATED": "Related party (company income tax return)",
    "REPORTS_PAYEE": "Paid abroad (withholding tax return)", "CHARGED_TO": "Charged to (taxpayer account)",
    "SHARES_ACCOUNT": "Same bank account", "SHARES_DIRECTOR": "Same director", "SHARES_ADDRESS": "Same address",
    "SHARES_AGENT": "Same clearing agent", "LIVES_AT": "Lives at (company register)",
    "MAY_BE_SAME": "May be the same entry (record linkage)", "RESOLVES": "Entity of this entry (record linkage)",
}
REL_FAMILY = {
    "DIRECTS": "register", "OWNS": "register", "LOCATED_AT": "register", "SHARES_DIRECTOR": "register",
    "SHARES_ADDRESS": "register", "HOLDS": "bank", "PAID_FROM": "bank", "PAID_TO": "bank", "SHARES_ACCOUNT": "bank",
    "IMPORTED_BY": "customs", "DECLARED_BY": "customs", "SHARES_AGENT": "customs", "SUPPLIED_BY": "invoices",
    "BILLED_TO": "invoices", "FILED": "returns", "DISCLOSES_RELATED": "returns", "REPORTS_PAYEE": "returns",
    "CHARGED_TO": "returns", "LIVES_AT": "register", "MAY_BE_SAME": "register", "RESOLVES": "register",
}
REL_DATED = {"DIRECTS": "validFrom", "OWNS": "validFrom", **{t: "record" for t in (
    "FILED", "SUPPLIED_BY", "BILLED_TO", "PAID_FROM", "PAID_TO", "IMPORTED_BY", "DECLARED_BY", "DISCLOSES_RELATED",
    "REPORTS_PAYEE", "CHARGED_TO")}}
FAMILIES = ("register", "bank", "customs", "invoices", "returns")
STATUS_ORDER = {"observed": 0, "derived": 1}
STATE_TYPES = frozenset({"DIRECTS", "OWNS", "HOLDS", "LOCATED_AT", "SHARES_ACCOUNT", "SHARES_DIRECTOR",
                         "SHARES_ADDRESS", "SHARES_AGENT"})
KIND_WORD = {
    "Taxpayer": "Taxpayer", "Person": "Person", "ForeignParty": "Party abroad", "ClearingAgent": "Clearing agent",
    "Address": "Address", "BankAccount": "Bank account", "VatReturn": "VAT return",
    "CitReturn": "Company income tax return", "WhtReturn": "Withholding tax return", "Return": "Tax return",
    "LedgerEntry": "Taxpayer account entry", "Declaration": "Customs declaration", "Invoice": "Invoice",
    "Payment": "Payment", "Entity": "Entity (the entries record linkage joins)",
}
CAPTION_PROPERTY = {
    "Taxpayer": "label", "Person": "label", "ForeignParty": "label", "ClearingAgent": "label", "Address": "label",
    "BankAccount": "id", "Declaration": "id", "Invoice": "invoiceNumber", "Payment": "id", "Return": "period",
    "VatReturn": "period", "CitReturn": "period", "WhtReturn": "period", "LedgerEntry": "period", "Entity": "label",
}


# ── small helpers ────────────────────────────────────────────────────────────

def iso(v):
    return v.isoformat()[:10] if isinstance(v, (dt.date, dt.datetime)) else None


def plain(v):
    if isinstance(v, (dt.date, dt.datetime)):
        return v.isoformat()
    if isinstance(v, (list, tuple)):
        return [plain(x) for x in v]
    if isinstance(v, dict):
        return {k: plain(x) for k, x in v.items()}
    return v


def month_text(period):
    """202503 -> '2025-03'."""
    try:
        y, m = divmod(int(period), 100)
        return f"{y:04d}-{m:02d}" if 1 <= m <= 12 else None
    except (TypeError, ValueError):
        return None


def month_range(period):
    t = month_text(period)
    if not t:
        return None, None
    y, m = map(int, t.split("-"))
    nxt = dt.date(y + (m == 12), m % 12 + 1, 1)
    return f"{t}-01", (nxt - dt.timedelta(days=1)).isoformat()


def kind_of(labels):
    labels = list(labels)
    return next((x for x in labels if x != "Return"), None) or (labels[0] if labels else "Node")


def family_of(rtype, a_labels=(), b_labels=()):
    if rtype == "SUPPLIED_BY" and ("Declaration" in a_labels or "Declaration" in b_labels):
        return "customs"
    return REL_FAMILY.get(rtype, "register")


def caption_of(labels, props):
    kind = kind_of(labels)
    key = CAPTION_PROPERTY.get(kind)
    v = props.get(key) if key else None
    if key == "period" and v is not None:
        return f"{KIND_WORD.get(kind, kind)} {month_text(v) or v}"
    if kind == "Payment" and props.get("valueDate"):
        return f"Payment {iso(props['valueDate'])}"
    if kind == "Declaration" and props.get("dateRegistered"):
        return f"Import {iso(props['dateRegistered'])}"
    if kind == "Entity" and (props.get("size") or 0) > 1:
        return f"{props.get('label') or props.get('id')} ({props['size']} entries)"
    return str(v if v not in (None, "") else props.get("id") or KIND_WORD.get(kind, kind))


def record_dates(labels, props):
    """A record's own date: the day it happened, or the month its period names."""
    for key in ("valueDate", "issueDate", "dateRegistered"):
        d = iso(props.get(key))
        if d:
            return d, d, key
    if props.get("period") is not None:
        lo, hi = month_range(props["period"])
        if lo:
            return lo, hi, "period"
    return None, None, None


def date_fields(rtype, rp, a, b):
    """The seven time fields every line carries (null when the data has no value)."""
    f = {"dateKind": "none", "date": None, "dates": None, "validFrom": None, "validTo": None, "period": None,
         "dateBasis": None}
    vf, vt = iso(rp.get("validFrom")), iso(rp.get("validTo"))
    if vf or vt:
        f.update(dateKind="state", validFrom=vf, validTo=vt, dateBasis="validFrom")
        return f
    for labels, props in (a, b):
        if any(x in labels for x in RECORD_LABELS):
            lo, hi, basis = record_dates(labels, props)
            if basis == "period":
                f.update(dateKind="period", dates={"first": lo, "last": hi}, period=lo[:7], dateBasis="period")
                return f
            if basis:
                f.update(dateKind="event", date=lo, dateBasis=basis)
                return f
    if rtype in STATE_TYPES:
        f["dateKind"] = "state"
    return f


def rel_id(start, rtype, end, rp):
    src = rp.get("sourcePk") or ",".join(map(str, rp.get("evidenceIds") or []))
    return "R-" + hashlib.sha1(f"{start}|{rtype}|{end}|{src}".encode()).hexdigest()[:16]


def gnode(labels, props, degree=None):
    labels = sorted(labels)
    if not props.get("id") or SKIP_LABELS & set(labels):
        return None
    hub = bool(HUB_LABELS & set(labels))
    n = {"id": props["id"], "labels": labels, "kind": kind_of(labels), "caption": caption_of(labels, props),
         "properties": {k: plain(v) for k, v in props.items()}, "expandable": not hub, "hub": hub, "opens": True}
    if hub and degree is not None:
        n["degree"] = degree
    return n


def grel(rtype, rp, a, b):
    """a and b are (labels, props) of the stored start and end."""
    rp = dict(rp)
    out = {"id": rel_id(a[1]["id"], rtype, b[1]["id"], rp), "type": rtype, "caption": REL_CAPTION.get(rtype, rtype),
           "family": family_of(rtype, a[0], b[0]), "status": rp.get("status") or "observed",
           "start": a[1]["id"], "end": b[1]["id"]}
    out.update(date_fields(rtype, rp, a, b))
    out["properties"] = {k: plain(v) for k, v in rp.items()}
    return out


def _props(node):
    return dict(node.properties)


# ── the explorer ─────────────────────────────────────────────────────────────

class BadRequest(Exception):
    pass


class Explorer:
    """Graph answers for one Relate connection. Call only from the thread that owns the connection."""

    def __init__(self, db, data_as_at=None):
        self.db = db
        self.data_as_at = data_as_at
        self._schema = None

    def q(self, cy, p=None):
        return list(self.db.execute(cy, p or {}))

    def rows(self, cy, p=None):
        """Rows as plain dicts (for tracelink/names.py)."""
        return [{k: plain(v) for k, v in dict(r).items()} for r in self.q(cy, p)]

    # ---------- schema ----------
    def schema(self):
        if self._schema is None:
            labels = [(r["label"], r["n"]) for r in self.q(
                "MATCH (n) UNWIND labels(n) AS label RETURN label, count(*) AS n ORDER BY label")]
            types = [(r["type"], r["n"]) for r in self.q(
                "MATCH ()-[r]->() RETURN type(r) AS type, count(*) AS n ORDER BY type")]
            nodes = self.q("MATCH (n) RETURN count(n) AS n")[0]["n"]   # a node can carry two labels: count it once
            dates = self.q("""
                MATCH (n) WHERE n:Payment OR n:Declaration OR n:Invoice
                WITH coalesce(n.valueDate, n.dateRegistered, n.issueDate) AS d
                RETURN min(d) AS lo, max(d) AS hi""")[0]
            fam = {f: 0 for f in FAMILIES}
            for t, n in types:
                if t not in HIDDEN_TYPES:
                    fam[REL_FAMILY.get(t, "register")] += n
            self._schema = {
                "ready": True,
                "labels": [{"label": l, "count": n, "caption": KIND_WORD.get(l, l),
                            "captionProperty": CAPTION_PROPERTY.get(l), "layer": False, "hub": l in HUB_LABELS}
                           for l, n in labels if l not in SKIP_LABELS],
                "relationshipTypes": [{"type": t, "count": n, "caption": REL_CAPTION.get(t, t),
                                       "dated": REL_DATED.get(t), "expand": t not in HIDDEN_TYPES}
                                      for t, n in types],
                "families": [{"family": f, "links": fam[f], "loaded": fam[f] > 0} for f in FAMILIES],
                "timeRange": {"dateFrom": iso(dates["lo"]), "dateTo": iso(dates["hi"])},
                "totals": {"nodes": nodes, "relationships": sum(n for _, n in types)},
            }
        return {**self._schema, "dataAsAt": self.data_as_at}

    # ---------- search ----------
    def search(self, q, limit=SEARCH_LIMIT):
        q = (q or "").strip()
        if not QUERY_MIN <= len(q) <= QUERY_MAX:
            raise BadRequest(f"type {QUERY_MIN} to {QUERY_MAX} characters")
        limit = _int(limit, SEARCH_LIMIT, 1, SEARCH_MAX, "limit")
        low = q.lower()
        rows = self.q("""
            MATCH (n) WHERE n.id IS NOT NULL AND NOT n:GraphMeta
              AND (toLower(n.id) STARTS WITH $q OR toLower(coalesce(n.label, '')) STARTS WITH $q
                   OR toLower(coalesce(n.label, '')) CONTAINS (' ' + $q)
                   OR toLower(coalesce(n.invoiceNumber, '')) STARTS WITH $q)
            RETURN n LIMIT $raw""", {"q": low, "raw": SEARCH_RAW})
        found = []
        for r in rows:
            n = r["n"]
            p = _props(n)
            g = gnode(n.labels, p)
            if not g:
                continue
            ident, name = p["id"].lower(), str(p.get("label") or p.get("invoiceNumber") or "").lower()
            rank = 0 if ident == low else 1 if ident.startswith(low) else 2 if name.startswith(low) else 3
            g["matched"] = "id" if rank < 2 else "name"
            found.append((rank, g["kind"] != "Taxpayer", g["caption"].lower(), g))
        # One firm, many spellings (tracelink/names.py): names as customs and the banks wrote them, and register
        # names with a slip of the pen, through Relate's full-text index. Never merges two register entries.
        by_id = {x[3]["id"]: x[3] for x in found}
        spelt = names.find(self.rows, q, limit)
        extra = [e["id"] for e in spelt if e["id"] not in by_id]
        nodes = {}
        if extra:
            for r in self.q("MATCH (n) WHERE n.id IN $ids RETURN n", {"ids": extra}):
                nodes[_props(r["n"])["id"]] = r["n"]
        for i, e in enumerate(spelt):
            g = by_id.get(e["id"])
            if g is None and e["id"] in nodes:
                n = nodes[e["id"]]
                g = gnode(n.labels, _props(n))
                if not g:
                    continue
                g["matched"] = "spelling"
                found.append((4 if e["exact"] else 5, i, "", g))
            if g is None:
                continue
            fa = names.found_as(e, q)
            if fa:
                g["foundAs"] = fa
            if e.get("sameName"):
                g["sameName"] = e["sameName"]
        found.sort(key=lambda x: x[:3])
        shown = [x[3] for x in found[:limit]]
        return {"q": q, "accepts": ACCEPTS, "results": shown,
                "total": len(found), "shown": len(shown), "capped": len(rows) >= SEARCH_RAW,
                "state": "ok" if shown else "empty"}

    # ---------- one node ----------
    def _find(self, nid):
        if not isinstance(nid, str) or not ID.match(nid):
            raise BadRequest("not a node id")
        rows = self.q("MATCH (n {id: $id}) OPTIONAL MATCH (n)-[r]-() RETURN n, count(r) AS deg", {"id": nid})
        if not rows or rows[0]["n"] is None or SKIP_LABELS & set(rows[0]["n"].labels):
            return None
        n = rows[0]["n"]
        return gnode(n.labels, _props(n), rows[0]["deg"])

    def _available(self, nid):
        rows = self.q("""
            MATCH (n {id: $id})-[r]-(m)
            RETURN type(r) AS type, startNode(r) = n AS out, labels(m) AS ml, labels(n) AS nl, count(*) AS c""",
                      {"id": nid})
        avail, by_family = {}, {}
        for r in rows:
            t = r["type"]
            if t in HIDDEN_TYPES:
                continue
            d = "out" if r["out"] else "in"
            fam = family_of(t, r["nl"], r["ml"])
            k = (t, d, fam)
            avail[k] = avail.get(k, 0) + r["c"]
            by_family[fam] = by_family.get(fam, 0) + r["c"]
        out = [{"type": t, "direction": d, "family": f, "caption": REL_CAPTION.get(t, t), "count": c}
               for (t, d, f), c in sorted(avail.items())]
        return out, by_family

    def node(self, nid):
        g = self._find(nid)
        if g is None:
            return None
        avail, by_family = self._available(nid)
        out = {"node": g, "available": avail, "byFamily": by_family, "neighbourCount": sum(by_family.values()),
               "dataAsAt": self.data_as_at}
        if g["kind"] in ("Taxpayer", "ForeignParty"):
            out["spellings"] = names.spellings_of(self.rows, nid)
        return out

    # ---------- expand ----------
    def expand(self, nid, type_=None, family=None, dir_="both", limit=EXPAND_LIMIT):
        g = self._find(nid)
        if g is None:
            return None
        limit = _int(limit, EXPAND_LIMIT, 1, EXPAND_MAX, "limit")
        if dir_ not in ("out", "in", "both"):
            raise BadRequest("dir is out, in or both")
        types = _list(type_, 20, "type", re.compile(r"^[A-Z_]{1,40}\Z"))
        fams = _list(family, len(FAMILIES), "family", re.compile(r"^[a-z]{1,20}\Z"))
        if fams and not set(fams) <= set(FAMILIES):
            raise BadRequest(f"family is one of {', '.join(FAMILIES)}")
        avail, by_family = self._available(nid)
        base = {"node": g, "available": avail, "byFamily": by_family, "limit": limit, "dataAsAt": self.data_as_at,
                "filter": {"type": types, "family": fams, "dir": dir_}}
        if g["hub"]:
            return {**base, "nodes": [], "relationships": [], "total": g.get("degree", 0), "shown": 0, "more": 0,
                    "capped": False, "state": "hub",
                    "refused": "A clearing agent works for many firms, so it is not opened. Open a firm instead."}
        rows = self.q("""
            MATCH (n {id: $id})-[r]-(m)
            RETURN r, startNode(r) = n AS out, m LIMIT $raw""", {"id": nid, "raw": EXPAND_RAW})
        me = (g["labels"], self.q("MATCH (n {id: $id}) RETURN n", {"id": nid})[0]["n"].properties)
        me = (me[0], dict(me[1]))
        lines = []
        for r in rows:
            rel, m = r["r"], r["m"]
            if rel.type in HIDDEN_TYPES or SKIP_LABELS & set(m.labels):
                continue
            out = bool(r["out"])
            if (dir_ == "out" and not out) or (dir_ == "in" and out) or (types and rel.type not in types):
                continue
            other = (sorted(m.labels), _props(m))
            a, b = (me, other) if out else (other, me)
            line = grel(rel.type, rel.properties, a, b)
            if fams and line["family"] not in fams:
                continue
            lines.append((line, other))
        lines.sort(key=lambda x: (STATUS_ORDER.get(x[0]["status"], 9), x[0]["type"],
                                  _neg(x[0]["date"] or (x[0]["dates"] or {}).get("last") or x[0]["validFrom"] or ""),
                                  x[0]["id"]))   # a tie (same type and date) in link id order, on any engine
        shown = lines[:limit]
        nodes = {}
        for _, (labels, props) in shown:
            nodes.setdefault(props["id"], gnode(labels, props))
        return {**base, "nodes": [n for n in nodes.values() if n], "relationships": [x[0] for x in shown],
                "total": len(lines), "shown": len(shown), "more": len(lines) - len(shown),
                "capped": len(rows) >= EXPAND_RAW, "undatedKept": True, "state": "ok" if shown else "empty"}

    # ---------- who else does this party deal with ----------
    def dealings(self, nid):
        """Every taxpayer a director, clearing agent, address, party abroad or bank account connects to, and the records
        that connect them: a register row, a customs entry, an invoice, a tax return, or a payment between accounts."""
        g = self._find(nid)
        if g is None:
            return None
        if g["kind"] not in DEALS_KINDS:
            raise BadRequest("dealings are for a person, clearing agent, address, party abroad or bank account")
        this = DEALS_THIS[g["kind"]]
        firms = {}

        def add(tin, name, key, caption, rec, amount=None):
            f = firms.setdefault(tin, {"id": tin, "name": name, "ways": {}})
            w = f["ways"].setdefault(key, {"how": key, "caption": caption, "records": [], "amount": None, "_amounts": {}})
            if rec is not None and rec not in w["records"]:
                w["records"].append(rec)
                if amount is not None:
                    w["_amounts"][rec] = amount

        raw = 0
        rows = self.q("""
            MATCH (x {id: $id})-[r]-(t:Taxpayer)
            RETURN type(r) AS type, r.sourcePk AS rec, t.id AS tin, t.label AS name LIMIT $raw""",
                      {"id": nid, "raw": DEALS_RAW})
        raw = max(raw, len(rows))
        for r in rows:
            if r["type"] in HIDDEN_TYPES:
                continue
            add(r["tin"], r["name"], r["type"], DEALS_DIRECT.get(r["type"], REL_CAPTION.get(r["type"], r["type"])).format(this=this),
                r["rec"])
        rows = self.q("""
            MATCH (x {id: $id})-[r1]-(rec)-[r2]-(t:Taxpayer)
            WHERE rec:Declaration OR rec:Invoice OR rec:Return
            RETURN type(r1) AS type, labels(rec) AS kinds, rec.id AS rec, t.id AS tin, t.label AS name LIMIT $raw""",
                       {"id": nid, "raw": DEALS_RAW})
        raw = max(raw, len(rows))
        for r in rows:
            kind = "Declaration" if "Declaration" in r["kinds"] else "Invoice" if "Invoice" in r["kinds"] else "Return"
            key = f"{r['type']}:{kind}"
            add(r["tin"], r["name"], key, DEALS_VIA.get(key, f"{KIND_WORD.get(kind, kind)} records").format(this=this), r["rec"])
        if g["kind"] == "BankAccount":
            accts = [nid]
        else:
            accts = [r["id"] for r in self.q("MATCH (x {id: $id})-[:HOLDS]->(a:BankAccount) RETURN a.id AS id", {"id": nid})]
        if accts:
            rows = self.q("""
                MATCH (a:BankAccount)<-[r1]-(p:Payment)-[r2]->(b:BankAccount)<-[:HOLDS]-(t:Taxpayer)
                WHERE a.id IN $accts AND NOT b.id IN $accts
                RETURN type(r1) AS side, p.id AS rec, p.amount AS amount, t.id AS tin, t.label AS name LIMIT $raw""",
                           {"accts": accts, "raw": DEALS_RAW})
            raw = max(raw, len(rows))
            for r in rows:
                key = r["side"]   # PAID_FROM: the payment left this party's account, so the firm was paid
                add(r["tin"], r["name"], key, DEALS_PAID[key].format(this=this), r["rec"], float(r["amount"] or 0))
        out = []
        for f in firms.values():
            ways = sorted(f["ways"].values(), key=lambda w: (DEALS_ORDER.index(w["how"].split(":")[0])
                                                             if w["how"].split(":")[0] in DEALS_ORDER else 99, w["how"]))
            for w in ways:
                w["records"].sort()
                amounts = w.pop("_amounts")
                if amounts:   # summed in record order, so Relate in the browser adds them up the same way
                    w["amount"] = round(sum(amounts[r] for r in w["records"]), 2)
                w["count"] = len(w["records"])
                w["more"] = max(0, w["count"] - DEALS_RECORDS)
                w["records"] = w["records"][:DEALS_RECORDS]
            out.append({"id": f["id"], "name": f["name"], "ways": ways, "records": sum(w["count"] for w in ways)})
        # A tie on a register (director, owner, address, account holder) first, then the firms with most records.
        out.sort(key=lambda f: (not any(w["how"] in DEALS_DIRECT for w in f["ways"]), -f["records"], f["id"]))
        shown = out[:DEALS_MAX]
        return {"node": g, "this": this, "firms": shown, "total": len(out), "shown": len(shown),
                "capped": raw >= DEALS_RAW, "state": "ok" if shown else "empty", "dataAsAt": self.data_as_at}


def _neg(s):
    """Sort key for 'latest first' on ISO text."""
    return "".join(chr(0x10FFFF - ord(c)) for c in s)


def _int(v, default, lo, hi, name):
    if v in (None, ""):
        return default
    try:
        n = int(v)
    except (TypeError, ValueError):
        raise BadRequest(f"{name} must be a number")
    if not lo <= n <= hi:
        raise BadRequest(f"{name} must be {lo} to {hi}")
    return n


def _list(v, most, name, pat):
    if not v:
        return []
    xs = [x.strip() for x in v.split(",") if x.strip()]
    if len(xs) > most or not all(pat.match(x) for x in xs):
        raise BadRequest(f"bad {name}")
    return xs


# ── the Cypher box ───────────────────────────────────────────────────────────

TIMEOUT_S = 10
MAX_ROWS = 500
MAX_CHARS = 4000
MAX_NODES = 3000
MAX_RELS = 6000

ADMIN = "is a command for the database's administrators"
WRITE_WORDS = {
    "CREATE": "CREATE would change it", "MERGE": "MERGE would change it", "SET": "SET would change it",
    "DELETE": "DELETE would change it", "DETACH": "DETACH DELETE would change it", "REMOVE": "REMOVE would change it",
    "DROP": "DROP would change it", "FOREACH": "FOREACH is for changing data", "INSERT": "INSERT would change it",
    "LOAD": "LOAD CSV would bring files into it", "USE": "USE switches to another database; this box reads this one",
    "SHOW": f"SHOW {ADMIN}", "GRANT": f"GRANT {ADMIN}", "DENY": f"DENY {ADMIN}", "REVOKE": f"REVOKE {ADMIN}",
    "ALTER": f"ALTER {ADMIN}", "START": f"START {ADMIN}", "STOP": f"STOP {ADMIN}", "TERMINATE": f"TERMINATE {ADMIN}",
    "TRANSACTIONS": "IN TRANSACTIONS is for changing data in batches", "BEGIN": "BEGIN opens a transaction",
    "COMMIT": "COMMIT ends a transaction", "ROLLBACK": "ROLLBACK ends a transaction",
}
ALLOWED_PROCS = ("db.labels", "db.relationshiptypes")
WORD = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
WRITE_REFUSED = "This box only reads data; Relate refused this query because it would change the store."
NO_RETURN = "Add RETURN to say what to show, for example RETURN p."
GENERIC = "Relate could not read this query. Check the brackets, arrows and names against the examples."


class Refused(Exception):
    def __init__(self, words, layer, detail=None):
        super().__init__(words)
        self.words, self.layer, self.detail = words, layer, detail

    def body(self):
        return {"error": self.words, "refused": self.layer, **({"detail": self.detail} if self.detail else {})}


def tokens(cy):
    """Cypher text -> [(kind, text)]: word | name (backtick) | sym | str. Strings and comments are taken out in one
    pass, so a quote in a comment or a comment marker in a string cannot hide what follows."""
    out, i, n = [], 0, len(cy)
    while i < n:
        c = cy[i]
        if c.isspace():
            i += 1
        elif c in "'\"":
            j = i + 1
            while j < n and cy[j] != c:
                j += 2 if cy[j] == "\\" else 1
            if j >= n:
                raise Refused("A quote is not closed.", "filter")
            out.append(("str", "''"))
            i = j + 1
        elif c == "`":
            k = cy.find("`", i + 1)
            if k < 0:
                raise Refused("A backtick name is not closed.", "filter")
            out.append(("name", cy[i + 1:k]))
            i = k + 1
        elif cy.startswith("//", i):
            k = cy.find("\n", i)
            i = n if k < 0 else k + 1
        elif cy.startswith("/*", i):
            k = cy.find("*/", i + 2)
            if k < 0:
                raise Refused("A /* comment is not closed.", "filter")
            i = k + 2
        else:
            m = WORD.match(cy, i)
            if m:
                out.append(("word", m.group()))
                i = m.end()
            else:
                out.append(("sym", c))
                i += 1
    return out


def refusal(cy):
    """Guard 1: the query with a trailing ';' taken off, or Refused with the plain reason."""
    if not isinstance(cy, str) or not cy.strip():
        raise Refused("Type a Cypher query first.", "filter")
    if len(cy) > MAX_CHARS:
        raise Refused(f"The query is longer than {MAX_CHARS} characters.", "filter")
    toks = tokens(cy)
    while toks and toks[-1] == ("sym", ";"):
        toks.pop()
        cy = cy.rstrip().rstrip(";")
    if not toks:
        raise Refused("Type a Cypher query first.", "filter")
    if ("sym", ";") in toks:
        raise Refused("Run one query at a time: take out the ';' between them.", "filter")
    for i, (kind, text) in enumerate(toks):
        if kind != "word":
            continue
        if i and toks[i - 1] in (("sym", "."), ("sym", ":")):   # a property, label or type name, never a clause
            continue
        up = text.upper()
        if up in WRITE_WORDS:
            raise Refused(f"This box only reads data; {WRITE_WORDS[up]}.", "filter")
        if up in ("EXPLAIN", "PROFILE"):
            raise Refused(f"Leave out {up}: the box shows results, not plans.", "filter")
        if up == "CALL":
            nxt = toks[i + 1] if i + 1 < len(toks) else None
            if nxt in (("sym", "{"), ("sym", "(")):
                continue
            name, j = [], i + 1
            while j < len(toks) and toks[j][0] == "word":
                name.append(toks[j][1])
                if j + 1 < len(toks) and toks[j + 1] == ("sym", "."):
                    j += 2
                    continue
                break
            proc = ".".join(name).lower()
            if proc not in ALLOWED_PROCS:
                raise Refused("This box only reads data: CALL runs db.labels() and db.relationshipTypes() only"
                              + (f", not {'.'.join(name)}." if name else "."), "filter")
    if not any(k == "word" and t.upper() == "RETURN" for k, t in toks) and not any(
            k == "word" and t.upper() == "CALL" for k, t in toks):
        raise Refused(NO_RETURN, "syntax")
    return cy


def _walk(v, nodes, rels):
    if isinstance(v, NODE):
        nodes.setdefault(v.element_id, v)
    elif isinstance(v, REL):
        rels.setdefault(v.element_id, v)
    elif isinstance(v, PATH):
        for x in v.nodes:
            _walk(x, nodes, rels)
        for x in v.relationships:
            _walk(x, nodes, rels)
    elif isinstance(v, (list, tuple)):
        for x in v:
            _walk(x, nodes, rels)
    elif isinstance(v, dict):
        for x in v.values():
            _walk(x, nodes, rels)


def _is_graph(v):
    if isinstance(v, NODE + REL + PATH):
        return True
    return isinstance(v, (list, tuple)) and bool(v) and all(_is_graph(x) for x in v)


def _first_line(e):
    return str(e).strip().splitlines()[0][:300] if str(e).strip() else type(e).__name__


class CypherBox:
    """Runs an analyst's own Cypher on the read-only connection. Call only from the thread that owns it."""

    def __init__(self, db):
        self.db = db

    def answer(self, cy):
        t0 = time.monotonic()
        try:
            cy = refusal(cy)
        except Refused as r:
            return 400, r.body()
        if isinstance(self.db, O.Bolt):     # the office store: a read transaction the server stops after TIMEOUT_S
            try:
                columns, got = self.db.capped(cy, MAX_ROWS + 1, TIMEOUT_S)
            except O.QueryError as e:
                if e.kind == "write":
                    return 400, {"error": WRITE_REFUSED, "refused": "database", "detail": str(e)}
                if e.kind == "timeout":
                    return 504, {"error": f"Stopped after {TIMEOUT_S} s: try adding LIMIT or a WHERE.",
                                 "refused": "timeout", "detail": str(e)}
                return 400, {"error": GENERIC, "refused": "syntax", "detail": str(e)}
            return 200, self._body(columns, got, t0)
        self.db.statement_timeout = TIMEOUT_S
        try:
            cur = self.db.execute(cy)
            columns = [d[0] for d in (cur.description or [])]
            got = cur.fetchmany(MAX_ROWS + 1)
        except relate.Error as e:
            msg = _first_line(e)
            if "ReadOnly" in msg or "read-only" in msg:
                return 400, {"error": WRITE_REFUSED, "refused": "database", "detail": msg}
            if "timed out" in msg:
                return 504, {"error": f"Stopped after {TIMEOUT_S} s: try adding LIMIT or a WHERE.",
                             "refused": "timeout", "detail": msg}
            return 400, {"error": GENERIC, "refused": "syntax", "detail": msg}
        finally:
            self.db.statement_timeout = None
        return 200, self._body(columns, got, t0)

    def _body(self, columns, got, t0):
        more = len(got) > MAX_ROWS
        got = [list(r.values()) if hasattr(r, "values") else list(r) for r in got[:MAX_ROWS]]
        if not columns and got:
            columns = [f"col{i + 1}" for i in range(len(got[0]))]
        body = self.convert(columns, got)
        body.update({"shown": len(got), "more": more, "cap": MAX_ROWS, "ms": round((time.monotonic() - t0) * 1000)})
        notes = []
        if more:
            notes.append(f"Showing the first {MAX_ROWS} rows.")
        if body["capped"]:
            notes.append(f"Drawing the first {MAX_NODES} dots and {MAX_RELS} lines.")
        if body["dropped"]["relationships"]:
            notes.append("Links through a clearing agent (Same clearing agent) are never drawn and were left out.")
        body["notes"] = notes
        return body

    def convert(self, columns, rows):
        nodes, rels = {}, {}
        for row in rows:
            _walk(row, nodes, rels)
        # A relationship returned on its own carries only its ends' element ids: read those ends once.
        missing = {e for r in rels.values() if r.type not in HIDDEN_TYPES
                   for e in (r.start_node_element_id, r.end_node_element_id)} - set(nodes)
        if missing:
            for r in self.db.execute("MATCH (n) WHERE elementId(n) IN $ids RETURN n", {"ids": sorted(missing)}):
                nodes[r["n"].element_id] = r["n"]
        pub, raw, uniq, dropped, capped = {}, {}, {}, {"nodes": 0, "relationships": 0}, False
        for eid, n in nodes.items():
            labels, props = sorted(n.labels), _props(n)
            g = gnode(labels, props)
            if g is None:
                dropped["nodes"] += 1
                continue
            if g["id"] not in uniq:
                if len(uniq) >= MAX_NODES:
                    capped = True
                    continue
                uniq[g["id"]] = g
            pub[eid], raw[eid] = g["id"], (labels, props)
        out_rels, seen = [], set()
        for r in rels.values():
            a, b = r.start_node_element_id, r.end_node_element_id
            if r.type in HIDDEN_TYPES or a not in pub or b not in pub:
                dropped["relationships"] += 1
                continue
            if len(out_rels) >= MAX_RELS:
                capped = True
                continue
            line = grel(r.type, r.properties, raw[a], raw[b])
            if line["id"] not in seen:
                seen.add(line["id"])
                out_rels.append(line)
        table = any(not _is_graph(v) for row in rows for v in row if v is not None) or (bool(rows) and not uniq)
        cells = [[self.cell(v, nodes) for v in row] for row in rows] if table else []
        return {"nodes": list(uniq.values()), "relationships": out_rels, "columns": columns, "rows": cells,
                "table": table, "graph": bool(uniq), "dropped": dropped, "capped": capped}

    def cell(self, v, nodes):
        if isinstance(v, NODE):
            n = nodes.get(v.element_id, v)
            return caption_of(sorted(n.labels), _props(n))
        if isinstance(v, REL):
            return REL_CAPTION.get(v.type, v.type)
        if isinstance(v, PATH):
            return f"path of {len(v.relationships)} link{'s' * (len(v.relationships) != 1)}"
        return plain(v)
