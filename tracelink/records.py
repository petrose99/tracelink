"""The records a check cites, looked up in Relate: what kind of record, from which source, about whom, when, how much.

A check's refs are node ids (PAY-00061, CUS-00025, RET-00482, FP-junoadvisory) or the `sourcePk` of a link
(company-register:NV-T-041:FP-atlasholdingsltd, taxpayer-register:NV-T-051, bank-registry:ACC-0001). Each becomes one
record description; the export turns it into a ProofRef and the API into a RelSource.
"""

import datetime as dt

# Source systems: key -> plain label (the drawing maps the key to its source family).
SYSTEM_LABEL = {"bank": "Bank records", "customs": "Customs declarations", "invoice": "Invoices",
                "returns": "Tax returns", "ledger": "Taxpayer account", "register": "Company register",
                "parties": "Parties named on records"}

# Node label -> (the record's kind in words, source system)
KIND = {
    "Payment": ("Bank payment", "bank"),
    "Declaration": ("Customs declaration", "customs"),
    "Invoice": ("Invoice", "invoice"),
    "CitReturn": ("Company income tax return", "returns"),
    "VatReturn": ("VAT return", "returns"),
    "WhtReturn": ("Withholding tax return", "returns"),
    "LedgerEntry": ("Taxpayer account entry", "ledger"),
    "ForeignParty": ("Foreign party", "parties"),
    "ClearingAgent": ("Clearing agent", "customs"),
    "Taxpayer": ("Taxpayer register", "register"),
    "Person": ("Person on the company register", "register"),
    "Address": ("Address", "register"),
    "BankAccount": ("Bank account", "bank"),
}

# sourcePk prefix -> (kind in words, system, label override)
PK_KIND = {
    "company-register": ("Company register", "register", "Company register"),
    "taxpayer-register": ("Taxpayer register", "register", "Taxpayer register"),
    "bank-registry": ("Bank account register", "bank", "Bank account register"),
    "bank-feed": ("Bank payment", "bank", None),
    "customs": ("Customs declaration", "customs", None),
    "e-invoice": ("Invoice", "invoice", None),
    "tax-returns": ("Tax return", "returns", None),
    "ledger": ("Taxpayer account entry", "ledger", None),
}

NODES = """
UNWIND $ids AS i
MATCH (n {id: i})
OPTIONAL MATCH (n)-[:PAID_FROM]->(:BankAccount)<-[:HOLDS]-(payer)
OPTIONAL MATCH (n)-[:PAID_TO]->(:BankAccount)<-[:HOLDS]-(payee)
OPTIONAL MATCH (n)-[:IMPORTED_BY|BILLED_TO|CHARGED_TO]->(about:Taxpayer)
OPTIONAL MATCH (filer:Taxpayer)-[:FILED]->(n)
RETURN n.id AS id, labels(n) AS labels, properties(n) AS p, payer.id AS payer, payee.id AS payee,
       about.id AS about, filer.id AS filer
"""

LINKS = """
UNWIND $pks AS k
MATCH (a)-[r]->(b) WHERE r.sourcePk = k
RETURN k AS pk, type(r) AS type, a.id AS a, a.label AS alabel, labels(a) AS alabels, b.id AS b, b.label AS blabel, properties(r) AS p
"""


def iso(v):
    if isinstance(v, (dt.date, dt.datetime)):
        return v.isoformat()[:10]
    return str(v)[:10] if v else None


def yyyymm(p):
    """A return's period 202512 -> '2025-12'."""
    return f"{p // 100}-{p % 100:02d}" if isinstance(p, int) else None


def lookup(db, refs):
    """{ref: record} for every ref; a ref found nowhere is kept with system None (it never is, the checks cite ids)."""
    refs = list(dict.fromkeys(refs))
    out = {}
    seen = set()
    for r in db.execute(NODES, {"ids": refs}):
        r = dict(r)
        if r["id"] in seen:          # several optional matches: the first row is enough
            continue
        seen.add(r["id"])
        out[r["id"]] = node_record(r)
    rest = [x for x in refs if x not in out]
    if rest:
        for r in db.execute(LINKS, {"pks": rest}):
            r = dict(r)
            if r["pk"] not in out:
                out[r["pk"]] = link_record(r)
    for x in refs:
        out.setdefault(x, {"rec": x, "kind": "Record", "system": None, "label": "Record", "party": None,
                           "period": None, "amount": None, "extra": []})
    return out


def node_record(r):
    labels, p = r["labels"], r["p"]
    lab = next((x for x in labels if x in KIND and x != "Return"), labels[0] if labels else "Record")
    kind, system = KIND.get(lab, (lab, None))
    rec = {"rec": r["id"], "kind": kind, "system": system, "label": SYSTEM_LABEL.get(system, kind),
           "party": None, "period": None, "amount": None, "extra": []}
    if lab == "Payment":
        rec.update(party=r["payer"], period=iso(p.get("valueDate")), amount=p.get("amount"))
        rec["extra"] = [("paid to", r["payee"])]
    elif lab == "Declaration":
        rec.update(party=r["about"], period=iso(p.get("dateRegistered")), amount=p.get("customsValue"))
        rec["extra"] = [("hs code", p.get("hsCode")), ("units", p.get("units")), ("invoice", p.get("invoiceNumber"))]
    elif lab == "Invoice":
        rec.update(party=r["about"], period=iso(p.get("issueDate")), amount=p.get("amount"))
        rec["extra"] = [("invoice", p.get("invoiceNumber"))]
    elif lab in ("CitReturn", "VatReturn", "WhtReturn"):
        rec.update(party=r["filer"], period=yyyymm(p.get("period")))
        rec["extra"] = [("filed", iso(p.get("filedAt")))]
    elif lab == "LedgerEntry":
        unpaid = round(float(p.get("assessed") or 0) - float(p.get("paid") or 0), 2)
        rec.update(party=r["about"], period=yyyymm(p.get("period")), amount=unpaid)
        rec["extra"] = [("tax", p.get("tax"))]
    else:
        rec["party"] = r["id"]
        rec["extra"] = [("name", p.get("label")), ("country", p.get("country"))]
    rec["extra"] = [(k, v) for k, v in rec["extra"] if v is not None]
    return rec


def link_record(r):
    pk = r["pk"]
    kind, system, label = PK_KIND.get(pk.split(":", 1)[0], ("Record", None, None))
    p = r["p"]
    rec = {"rec": pk, "kind": kind, "system": system, "label": label or SYSTEM_LABEL.get(system, kind),
           "party": None, "period": None, "amount": None, "extra": []}
    t = r["type"]
    if t in ("DIRECTS", "OWNS"):
        rec.update(party=r["b"], period=iso(p.get("validFrom")))
        rec["extra"] = [("holder", r["a"]), ("holder name", r.get("alabel")), ("role", "director" if t == "DIRECTS" else "owner"),
                        ("share %", p.get("sharePct"))]
    elif t == "LOCATED_AT":
        rec["party"] = r["a"]
        rec["extra"] = [("address", r["blabel"])]
    elif t == "HOLDS":
        rec["party"] = r["a"]
        rec["extra"] = [("account", r["b"])]
    else:
        rec["party"] = r["a"]
    rec["extra"] = [(k, v) for k, v in rec["extra"] if v is not None]
    return rec


def proof_ref(rec):
    """The export's ProofRef for one record (a world record: no file row, no cell)."""
    c = [["system", None, rec["label"]], ["party", None, rec["party"]]]
    if rec["amount"] is not None:
        c.append(["amount", None, rec["amount"]])
    c += [[k, None, v] for k, v in rec["extra"]]
    return {"f": "synthetic world", "s": rec["kind"], "r": None, "p": rec["period"], "c": c, "rec": rec["rec"]}


def rel_source(rec):
    """The API's RelSource for one record."""
    return {"system": rec["system"] or "record", "label": rec["label"], "recordId": rec["rec"], "party": rec["party"],
            "period": rec["period"], "amount": rec["amount"]}
