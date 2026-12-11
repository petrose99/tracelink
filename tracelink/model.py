"""Tracelink's own model, written down from what the code writes, and a check of a store against it (step tm1).

    python -m tracelink.model --write            # regenerate model/tracelink.ttl, model/tracelink.shapes.ttl, docs/MODEL.md
    python -m tracelink.model --check            # exit 1 when the files differ from what the code writes now
    python -m tracelink.model --validate data/demo.rl   # export a Relate store to RDF and check it against the shapes

The files are generated, never edited by hand. The generator builds the seed-7 world the way data/demo.rl is
built (registers, record linkage, derived links) plus the dated amendments rc1 writes to the office store, and
reads back every label, link type, property, value type and code value the code actually wrote. The plain-English
definitions below are the only hand-written part; a term the code writes without a definition stops the build.

Case-work types (the case copy's notes, the agent's run trace, the review's working stores) are found by scanning
the Cypher in the code. They go into the model as classes and link types with definitions, without shapes: their
fields are the app's working notes, checked by the code that writes them (verify_case, the seal).

The RDF export is plain: a record becomes a resource typed by each of its labels, with one value per property
(a list gives one value per item); a link becomes its own resource of the link type's class, with `from`, `to`
and the link's properties. Nothing is read from data/planted.json.
"""

import argparse
import ast
import datetime as dt
import hashlib
import json
import pathlib
import re
import sys
import urllib.parse

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

NS = "https://tracelink.invalid/model#"
LINK_NS = "https://tracelink.invalid/model/link#"
DATA_NS = "https://tracelink.invalid/data/"
TTL = ROOT / "model" / "tracelink.ttl"
SHAPES = ROOT / "model" / "tracelink.shapes.ttl"
DOC = ROOT / "docs" / "MODEL.md"

# ---------- the hand-written part: what each term means, in our words ----------

CLASSES = {
    "Taxpayer": "A firm registered with the revenue office, known by its tax number.",
    "Person": "A natural person as one register wrote them down: a director, an owner or a payee.",
    "ForeignParty": "A firm or person abroad that deals with a local firm: a supplier, an owner or a payee.",
    "ClearingAgent": "A customs broker who lodges import entries for importers.",
    "Address": "A street address as written in a register; several firms or people can share one.",
    "BankAccount": "An account at a bank, local or abroad, as the bank's registry lists it.",
    "Declaration": "A customs import entry: goods, value and units, lodged for an importer by an agent.",
    "Invoice": "A tax invoice a supplier abroad issued to a local firm.",
    "Payment": "One bank transfer from one account to another on a value date.",
    "Return": "A tax return a firm filed for one tax and one period.",
    "VatReturn": "A value-added tax return.",
    "CitReturn": "A corporate income tax return; it can disclose related parties.",
    "WhtReturn": "A withholding tax return; it reports the payees tax was withheld from.",
    "LedgerEntry": "The office's account for one firm, tax and period: what was assessed and what was paid.",
    "Entity": "A reading of several register entries as one real party, made by record linkage. The entries "
              "stay as they are; an officer can overrule the reading.",
    "LinkageRun": "One record-linkage run: its frozen settings, cutoff and counts.",
    "GraphMeta": "Facts about the store itself: that it is made up, the window it covers, its money floor.",
    "Amendment": "A dated correction from a source system that replaces an earlier record with a new one.",
}

WORK_CLASSES = {
    "CaseCopy": "The note in a case file that says which case it is, where it was copied from and, once closed, "
                "how it ended.",
    "Guess": "A suggestion in a case file that two records are the same party or are linked, with the officer's "
             "decision on it.",
    "Setting": "A limit the agent works within, stored in the case file (rows, calls, characters).",
    "Finding": "One hit of a check: the firms it is on, the value it measured and the records it cites.",
    "Record": "A record a finding cites, held by its key, kind, other party and amount.",
    "Procedure": "A written procedure the agent follows, as steps in order.",
    "Step": "One step of a procedure: what it reads, what it writes and which step comes next.",
    "AgentRun": "One run of the agent on a case: when, which model, how it ended.",
    "StepRun": "One step the agent took in a run, and the records it read.",
    "AgentText": "A text the agent wrote in a step, kept so the writing rules can be checked against it.",
    "WritingRule": "One writing rule, as a pattern and the reason a match is worth a second look.",
    "Rec": "A record key in the review's working store, used to carry an officer's rejections forward.",
    "SelfCheck": "A marker written to test that a store can be written to; removed straight away.",
}

LINKS = {
    "FILED": "The firm filed this return.",
    "CHARGED_TO": "This ledger entry is the firm's account for one tax and period.",
    "LOCATED_AT": "The register gives this address for the firm.",
    "LIVES_AT": "The register gives this address for the person.",
    "DIRECTS": "The company register lists this person as a director of the firm, from a date.",
    "OWNS": "The party owns a share of the firm, from a date.",
    "HOLDS": "The party holds this bank account, by the bank's registry.",
    "PAID_FROM": "The payment left this account.",
    "PAID_TO": "The payment reached this account.",
    "IMPORTED_BY": "The firm is the importer on this customs entry.",
    "DECLARED_BY": "This agent lodged the customs entry.",
    "SUPPLIED_BY": "The party abroad supplied the goods on this entry or invoice.",
    "BILLED_TO": "The invoice was issued to this firm.",
    "DISCLOSES_RELATED": "The return names this party as related to the firm that filed it.",
    "REPORTS_PAYEE": "The withholding return reports tax withheld on a payment to this payee.",
    "SHARES_DIRECTOR": "Worked out: the two firms have a director in common.",
    "SHARES_ADDRESS": "Worked out: the two firms give the same address.",
    "SHARES_ACCOUNT": "Worked out: the two firms hold the same bank account.",
    "SHARES_AGENT": "Worked out: the same agent lodged customs entries for both firms.",
    "SAME_NAME": "Worked out: two register entries for people whose names are one slip of the pen apart.",
    "MAY_BE_SAME": "Record linkage suggests the two entries are the same party, with its weight and how each "
                   "field scored. A suggestion, not a decision.",
    "RESOLVES": "The entity is a reading of this register entry.",
    "SUPERSEDES": "The amendment replaces this record.",
}

WORK_LINKS = {
    "CITES": "The finding cites this record.",
    "ON": "The finding is on this firm.",
    "HAS_STEP": "The procedure has this step.",
    "FIRST": "The run started at this step.",
    "NEXT": "This step comes after that one.",
    "ROUTES_TO": "This step can send the agent to that one, on a condition.",
    "OF_PROCEDURE": "The run followed this procedure.",
    "OF_STEP": "The step run carried out this step.",
    "THEN": "The agent took this step run after that one.",
    "READ": "The step run read this record.",
    "WROTE": "The step run wrote this text.",
    "BREAKS": "The text matches this writing rule's pattern: worth a second look, not a finding.",
    "NOT_SAME": "The officer ruled that the two entries are not the same party.",
    "NOT_LINKED": "The officer ruled that the two records are not linked.",
}

# A property means the same thing on every type unless "Type.name" says otherwise.
PROPS = {
    "id": "The record's key in its source system.",
    "label": "The name as written in the source.",
    "status": "Where the link comes from: observed in a source, derived by a rule, suggested or resolved by "
              "record linkage.",
    "sourcePk": "The key of the source row the link was read from.",
    "validFrom": "The date the link starts to hold.",
    "sector": "The firm's line of business.",
    "regDate": "The date the firm registered.",
    "nameKeys": "Keys that let two names one slip of the pen apart find each other.",
    "knownShared": "Why the address is known to be shared by many (an office park, an agent's office).",
    "bankBic": "The bank's identifier code.",
    "country": "The country code.",
    "accountKind": "The kind of account.",
    "holderName": "The holder's name as the bank keeps it.",
    "valueDate": "The date the money moved.",
    "amount": "The amount in the store's currency.",
    "currency": "The currency code.",
    "remittanceInfo": "The free text the payer wrote on the payment.",
    "dateRegistered": "The date customs registered the entry.",
    "hsCode": "The goods' tariff heading.",
    "customsValue": "The value declared to customs.",
    "units": "The number of units imported.",
    "unitValue": "The declared value of one unit.",
    "invoiceNumber": "The supplier's invoice number.",
    "importerName": "The importer's name as customs wrote it.",
    "issueDate": "The date the invoice was issued.",
    "tax": "The tax: VAT, CIT or WHT.",
    "period": "The tax period as year and month (202501) or year (2025).",
    "filedAt": "The date the return was filed.",
    "kind": "The kind of record.",
    "assessed": "The tax assessed for the period.",
    "paid": "The tax paid for the period.",
    "sharePct": "The share owned, in per cent.",
    "via": "The key of the record the two firms share.",
    "evidenceIds": "The keys of the records the link rests on.",
    "method": "How the link or reading was made.",
    "settings": "The linkage settings, frozen as text.",
    "weight": "The match weight: how much more likely the pair is a match than not.",
    "probability": "The chance the pair is a match, from the weight and the prior.",
    "prior": "The chance two entries match before any field is compared.",
    "aboveCutoff": "Whether the weight reaches the run's cutoff.",
    "aWritten": "The first entry's name as written.",
    "bWritten": "The second entry's name as written.",
    "fields": "The fields compared, in order.",
    "levels": "How closely each field agreed, in the same order.",
    "fieldWeights": "What each field added to or took from the weight, in the same order.",
    "cutoff": "The weight at or above which a pair counts as a match.",
    "size": "How many register entries the entity reads as one.",
    "recordIds": "The keys of the register entries the entity reads as one.",
    "floor": "The money floor below which the checks do not look.",
    "seed": "The seed the made-up world was built from.",
    "synthetic": "True: every record in the store is made up.",
    "windowFrom": "The first day the store covers.",
    "windowTo": "The last day the store covers.",
    "firms": "The number of firms the world was built with.",
    "registers": "Whether the world has the register mess (spelling slips, reregistered firms).",
    "pairs": "The number of scored pairs.",
    "entities": "The number of entities made.",
    "entitiesOfMany": "The number of entities that read more than one entry as one.",
    "personRecords": "The number of person entries compared.",
    "taxpayerRecords": "The number of firm entries compared.",
    "abroadRecords": "The number of entries abroad compared.",
    "on": "The date the amendment took effect.",
    "source": "The source system the amendment came from.",
    "record": "Whether the amendment replaces a record or a link.",
    "supersedes": "The key of the record or link it replaces.",
    "replacement": "The key of the new record or link.",
    "what": "The change in one plain sentence.",
    "change": "The changed values, as JSON text.",
    "pulledFrom": "Set in a case copy on a record pulled in from outside the case: the store it came from.",
    "pulledAt": "Set in a case copy on a pulled record: when it was read, in UTC.",
    "pulledSha256": "Set in a case copy on a pulled record: the fingerprint of its values as read.",
    "Return.kind": "The kind of return: VatReturn, CitReturn or WhtReturn.",
    "Entity.kind": "The kind of register entry the entity reads: Person, Taxpayer or ForeignParty.",
    "Entity.label": "The name the entity goes by.",
    "Amendment.kind": "The kind of correction.",
    "Amendment.label": "The type of the record or link it replaces.",
    "GraphMeta.country": "The made-up country the world is in.",
    "LinkageRun.floor": "The weight below which a pair is not stored.",
    "REPORTS_PAYEE.amount": "The amount paid to the payee.",
    "SHARES_ADDRESS.knownShared": "Why the shared address is known to be shared by many.",
}

# The properties whose values come from a fixed list (sh:in). The list is what the code writes.
CODED = {"Taxpayer.sector", "Taxpayer.status", "Return.tax", "Return.kind", "LedgerEntry.tax",
         "BankAccount.accountKind", "BankAccount.country", "ForeignParty.country", "Payment.currency",
         "Address.knownShared", "Entity.kind", "Amendment.kind", "Amendment.record", "Amendment.label",
         "Amendment.source", "GraphMeta.currency", "*.status", "*.method", "SHARES_ADDRESS.knownShared"}

# ---------- what the code writes ----------

XSD = {"str": "string", "int": "integer", "float": "double", "bool": "boolean", "date": "date"}


def _kind(v):
    if isinstance(v, bool):
        return "bool"
    if isinstance(v, dt.datetime):
        return "dateTime"
    if isinstance(v, dt.date):
        return "date"
    return type(v).__name__


def _labelset(labels):
    return tuple(sorted(labels))


def observed_store():
    """An in-memory Relate store holding what the code writes into a world store and the office store: the seed-7
    world with the register mess, record linkage and derived links (as data/demo.rl), and rc1's amendments."""
    import relate
    from world import corrections as C
    from world import generate as G

    w = G.build(7, registers=True, linkage=True)
    # Two derived links the seed-7 world happens not to need: firms that hold one account, and two register
    # entries for people whose names are one slip apart. Added so every link the generator can write is read.
    a, b = w.firm(), w.firm()
    w.link("HOLDS", "Taxpayer", b["tin"], "BankAccount", a["acc"], sourcePk=f"bank-registry:{a['acc']}")
    for name in ("Tomas Okafor", "Thomas Okafor"):
        w.nodes["Person"].append({"id": w.nid("P", "NV-P"), "label": name})
    db = relate.connect(":memory:")
    G.write_into(db, w)
    C.write(db, C.corrections(w, 7))
    # A case copy stamps each record it pulls in from outside its two steps (tracelink/casecopy.py): one record of
    # each kind gets the stamps here, through the same function, so they are read as optional fields.
    from tracelink import casecopy
    firsts = db.execute("MATCH (n) WHERE n.id IS NOT NULL WITH labels(n) AS l, min(n.id) AS id RETURN l, id")
    for r in firsts:
        node = next(iter(db.execute("MATCH (n {id: $id}) RETURN n", {"id": r["id"]})))["n"]
        p = casecopy.stamp({"labels": node.labels, "props": dict(node.properties)}, "demo file",
                           "2025-12-31T00:00:00Z")["props"]
        db.execute("MATCH (n {id: $id}) SET n += $p",
                   {"id": r["id"], "p": {k: p[k] for k in casecopy.PULL_STAMPS}})
    return db


def read_schema(db):
    """{'nodes': {labelset: {count, props: {name: {types, count, values}}}}, 'links': {type: {pairs, count, props}}}
    from every record and link in `db`."""
    nodes, links = {}, {}

    def add(bucket, props):
        bucket["count"] += 1
        for k, v in props.items():
            p = bucket["props"].setdefault(k, {"types": set(), "item": set(), "count": 0, "values": set()})
            if isinstance(v, list):
                if not v:
                    continue
                p["types"].add("list")
                p["item"].update(_kind(x) for x in v)
            else:
                p["types"].add(_kind(v))
                if isinstance(v, str) and len(p["values"]) <= 64:
                    p["values"].add(v)
            p["count"] += 1

    for r in db.execute("MATCH (n) RETURN n"):
        n = r["n"]
        add(nodes.setdefault(_labelset(n.labels), {"count": 0, "props": {}}), dict(n.properties))
    for r in db.execute("MATCH (a)-[x]->(b) RETURN labels(a) AS a, x, labels(b) AS b"):
        x = r["x"]
        b = links.setdefault(x.type, {"count": 0, "props": {}, "pairs": set()})
        b["pairs"].add((_labelset(r["a"]), _labelset(r["b"])))
        add(b, dict(x.properties))
    return {"nodes": nodes, "links": links}


KEYWORDS = re.compile(r"\b(MATCH|MERGE|CREATE|UNWIND|RETURN)\b")
LABEL_RE = re.compile(r"\(\s*`?\w*`?\s*((?::\s*`?[A-Z]\w*`?\s*)+)")
LINK_RE = re.compile(r"\[\s*\w*\s*:\s*([A-Z][A-Z0-9_]*(?:\s*\|\s*:?[A-Z][A-Z0-9_]*)*)")
SKIP_DIRS = {".venv", "node_modules", ".git", "web", "site", "tests", "__pycache__", "cases", "data", "results"}


def _cypher_texts(root=ROOT):
    for p in sorted(root.rglob("*")):
        if SKIP_DIRS & set(p.relative_to(root).parts) or not p.is_file():
            continue
        if p.suffix == ".cypher":
            yield p, p.read_text()
        elif p.suffix == ".py":
            for n in ast.walk(ast.parse(p.read_text())):
                if isinstance(n, ast.Constant) and isinstance(n.value, str) and KEYWORDS.search(n.value):
                    yield p, n.value
                elif isinstance(n, ast.JoinedStr):
                    s = "".join(v.value if isinstance(v, ast.Constant) else "{}" for v in n.values)
                    if KEYWORDS.search(s):
                        yield p, s


def scan_code(root=ROOT):
    """The labels and link types the Cypher in the code names: {'labels': {name: [files]}, 'links': {...}}."""
    labels, links = {}, {}
    for p, text in _cypher_texts(root):
        rel = str(p.relative_to(root))
        for m in LABEL_RE.finditer(text):
            for name in re.findall(r"[A-Z]\w*", m.group(1)):
                labels.setdefault(name, set()).add(rel)
        for m in LINK_RE.finditer(text):
            for name in re.findall(r"[A-Z][A-Z0-9_]*", m.group(1)):
                links.setdefault(name, set()).add(rel)
    return {"labels": {k: sorted(v) for k, v in labels.items()}, "links": {k: sorted(v) for k, v in links.items()}}


# ---------- the model ----------

def _define(owner, name):
    for key in (f"{owner}.{name}", name):
        if key in PROPS:
            return PROPS[key]
    raise KeyError(f"no definition for property {owner}.{name}: add it to PROPS in tracelink/model.py")


def _coded(owner, name, is_link):
    return f"{owner}.{name}" in CODED or f"*.{name}" in CODED


def _fields(owner, bucket, is_link, parents=()):
    out = []
    for name, p in sorted(bucket["props"].items()):
        if len(p["types"]) != 1:
            raise ValueError(f"{owner}.{name} is written with more than one value type: {sorted(p['types'])}")
        (t,) = p["types"]
        many = t == "list"
        if many:
            if len(p["item"]) != 1:
                raise ValueError(f"{owner}.{name} holds items of more than one value type: {sorted(p['item'])}")
            (t,) = p["item"]
        if t not in XSD:
            raise ValueError(f"{owner}.{name}: value type {t} has no place in the model")
        coded = _coded(owner, name, is_link) or any(_coded(x, name, is_link) for x in parents)
        out.append({"name": name, "type": XSD[t], "many": many, "required": p["count"] == bucket["count"],
                    "values": sorted(p["values"]) if coded else None,
                    "definition": _define(owner, name) if not parents else _define(parents[0], name)})
    return out


def build_model(schema, code):
    """The model as plain data from the observed schema and the code scan. Raises on a term with no definition,
    a property with two value types, or a label or link type the code names that the model lacks."""
    sets = schema["nodes"]
    labels = sorted({x for s in sets for x in s})
    # A label that only ever comes with another one is a kind of it (VatReturn with Return).
    parent = {}
    for x in labels:
        withx = [s for s in sets if x in s]
        common = set.intersection(*(set(s) for s in withx)) - {x}
        for c in sorted(common):
            if any(c in s and x not in s for s in sets):
                parent[x] = c
    classes = []
    for x in labels:
        if x not in CLASSES:
            raise KeyError(f"no definition for type {x}: add it to CLASSES in tracelink/model.py")
        if x in parent:
            classes.append({"name": x, "definition": CLASSES[x], "parent": parent[x], "fields": None})
            continue
        merged = {"count": 0, "props": {}}
        for s, b in sets.items():
            if x in s:
                merged["count"] += b["count"]
                for k, p in b["props"].items():
                    q = merged["props"].setdefault(k, {"types": set(), "item": set(), "count": 0, "values": set()})
                    for f in ("types", "item", "values"):
                        q[f] |= p[f]
                    q["count"] += p["count"]
        classes.append({"name": x, "definition": CLASSES[x], "parent": None, "fields": _fields(x, merged, False)})

    def top(s):
        return [x for x in s if x not in parent][0] if len(s) > 1 else s[0]

    links = []
    for t, b in sorted(schema["links"].items()):
        if t not in LINKS:
            raise KeyError(f"no definition for link type {t}: add it to LINKS in tracelink/model.py")
        pairs = sorted({(top(a), top(z)) for a, z in b["pairs"]})
        links.append({"name": t, "definition": LINKS[t], "pairs": pairs, "fields": _fields(t, b, True)})

    seen_l, seen_t = set(labels), {x["name"] for x in links}
    work = [{"name": k, "definition": v} for k, v in sorted(WORK_CLASSES.items()) if k not in seen_l]
    work_links = [{"name": k, "definition": v} for k, v in sorted(WORK_LINKS.items()) if k not in seen_t]
    missing = ([f"type {k} ({', '.join(v)})" for k, v in sorted(code["labels"].items())
                if k not in seen_l and k not in WORK_CLASSES]
               + [f"link type {k} ({', '.join(v)})" for k, v in sorted(code["links"].items())
                  if k not in seen_t and k not in WORK_LINKS])
    if missing:
        raise KeyError("the code uses terms the model lacks: " + "; ".join(missing))
    body = {"classes": classes, "links": links, "work": work, "workLinks": work_links}
    version = "1." + hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()[:12]
    return {"version": version, **body}


def current_model():
    return build_model(read_schema(observed_store()), scan_code())


# ---------- writing it down ----------

def _lit(s):
    return json.dumps(s, ensure_ascii=False)


def _local(name):
    return f"tl:{name}"


def render_ttl(m):
    out = ["# Tracelink's own model. Generated by `python -m tracelink.model --write`; do not edit by hand.",
           "@prefix tl: <%s> ." % NS, "@prefix tll: <%s> ." % LINK_NS,
           "@prefix owl: <http://www.w3.org/2002/07/owl#> .",
           "@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .",
           "@prefix xsd: <http://www.w3.org/2001/XMLSchema#> .", "",
           "<%s> a owl:Ontology ;" % NS.rstrip("#"),
           "    rdfs:label \"Tracelink model\" ;",
           f"    owl:versionInfo {_lit(m['version'])} ;",
           "    rdfs:comment \"The records a revenue office's case files hold, the links between them, and the "
           "case work around them. Made-up data only.\" .", "",
           "tl:from a owl:ObjectProperty ; rdfs:label \"from\" ; rdfs:comment \"The record a link starts at.\" .",
           "tl:to a owl:ObjectProperty ; rdfs:label \"to\" ; rdfs:comment \"The record a link ends at.\" .", ""]
    props = {}
    for c in m["classes"]:
        out.append(f"{_local(c['name'])} a owl:Class ; rdfs:label {_lit(c['name'])} ;"
                   + (f" rdfs:subClassOf {_local(c['parent'])} ;" if c["parent"] else "")
                   + f"\n    rdfs:comment {_lit(c['definition'])} .")
        for f in c["fields"] or []:
            props.setdefault(f["name"], []).append((c["name"], f))
    out.append("")
    for t in m["links"]:
        out.append(f"{_local(t['name'])} a owl:ObjectProperty ; rdfs:label {_lit(t['name'])} ;\n"
                   f"    rdfs:comment {_lit(t['definition'])} ;\n"
                   f"    tl:joins {_lit('; '.join(f'{a} -> {b}' for a, b in t['pairs']))} .")
        out.append(f"tll:{t['name']} a owl:Class ; rdfs:label {_lit(t['name'] + ' link')} ;\n"
                   f"    rdfs:comment {_lit('One ' + t['name'] + ' link as a record, with its properties.')} .")
        for f in t["fields"]:
            props.setdefault(f["name"], []).append((t["name"], f))
    out.append("")
    out.append("tl:joins a owl:AnnotationProperty ; rdfs:comment \"The pairs of types a link type joins.\" .")
    for name, uses in sorted(props.items()):
        types = sorted({f["type"] for _, f in uses})
        defs = sorted({f["definition"] for _, f in uses})
        rng = f" rdfs:range xsd:{types[0]} ;" if len(types) == 1 else ""
        out.append(f"tl:{name} a owl:DatatypeProperty ; rdfs:label {_lit(name)} ;{rng}\n"
                   f"    rdfs:comment {_lit(' / '.join(defs))} .")
    out.append("")
    out.append("tl:CaseWork a owl:Class ; rdfs:label \"case work\" ;\n"
               "    rdfs:comment \"What the app and the agent write while a case is worked: checked by the code that "
               "writes it, not by the shapes.\" .")
    for c in m["work"]:
        out.append(f"{_local(c['name'])} a owl:Class ; rdfs:label {_lit(c['name'])} ; rdfs:subClassOf tl:CaseWork ;\n"
                   f"    rdfs:comment {_lit(c['definition'])} .")
    for t in m["workLinks"]:
        out.append(f"{_local(t['name'])} a owl:ObjectProperty ; rdfs:label {_lit(t['name'])} ;\n"
                   f"    rdfs:comment {_lit(t['definition'])} .")
    return "\n".join(out) + "\n"


def _field_shape(f):
    parts = [f"sh:path tl:{f['name']}", f"sh:datatype xsd:{f['type']}"]
    if f["required"]:
        parts.append("sh:minCount 1")
    if not f["many"]:
        parts.append("sh:maxCount 1")
    if f["values"]:
        parts.append("sh:in ( " + " ".join(_lit(v) for v in f["values"]) + " )")
    return "    sh:property [ " + " ; ".join(parts) + " ]"


def render_shapes(m):
    out = ["# Tracelink's shapes: what a record or link must hold. Generated by `python -m tracelink.model --write`.",
           "@prefix tl: <%s> ." % NS, "@prefix tll: <%s> ." % LINK_NS,
           "@prefix sh: <http://www.w3.org/ns/shacl#> .",
           "@prefix rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#> .",
           "@prefix xsd: <http://www.w3.org/2001/XMLSchema#> .", "",
           f"tl:Shapes sh:name {_lit('Tracelink shapes ' + m['version'])} .", ""]
    for c in m["classes"]:
        if c["parent"]:
            out.append(f"tl:{c['name']}Shape a sh:NodeShape ; sh:targetClass tl:{c['name']} ;\n"
                       f"    sh:class tl:{c['parent']} .")
            continue
        body = [f"tl:{c['name']}Shape a sh:NodeShape ; sh:targetClass tl:{c['name']} ;",
                "    sh:closed true ; sh:ignoredProperties ( rdf:type ) ;"]
        body += [s + " ;" for s in map(_field_shape, c["fields"])]
        body[-1] = body[-1][:-2] + " ."
        out += body
    out.append("")
    for t in m["links"]:
        body = [f"tll:{t['name']}Shape a sh:NodeShape ; sh:targetClass tll:{t['name']} ;",
                "    sh:closed true ; sh:ignoredProperties ( rdf:type ) ;",
                "    sh:property [ sh:path tl:from ; sh:minCount 1 ; sh:maxCount 1 ] ;",
                "    sh:property [ sh:path tl:to ; sh:minCount 1 ; sh:maxCount 1 ] ;"]
        ends = [f"[ sh:property [ sh:path tl:from ; sh:class tl:{a} ] ; sh:property [ sh:path tl:to ; sh:class tl:{b} ] ]"
                for a, b in t["pairs"]]
        body.append("    sh:or ( " + "\n            ".join(ends) + " ) ;")
        body += [s + " ;" for s in map(_field_shape, t["fields"])]
        body[-1] = body[-1][:-2] + " ."
        out += body
    return "\n".join(out) + "\n"


def render_doc(m):
    out = ["# The model", "",
           "Generated by `python -m tracelink.model --write` from what the code writes; do not edit by hand. "
           f"Version `{m['version']}`. The machine-readable files are `model/tracelink.ttl` (OWL) and "
           "`model/tracelink.shapes.ttl` (SHACL).", "",
           "## Records", "", "| Type | What it is | Fields (required in bold) |", "|---|---|---|"]
    for c in m["classes"]:
        if c["parent"]:
            fields = f"as {c['parent']}"
        else:
            fields = ", ".join(f"**{f['name']}**" if f["required"] else f["name"] for f in c["fields"])
        out.append(f"| {c['name']} | {c['definition']} | {fields} |")
    out += ["", "## Links", "", "| Link | What it says | Joins |", "|---|---|---|"]
    for t in m["links"]:
        out.append(f"| {t['name']} | {t['definition']} | {'; '.join(f'{a} → {b}' for a, b in t['pairs'])} |")
    out += ["", "## Code lists", "", "| Field | Values |", "|---|---|"]
    for owner in m["classes"] + m["links"]:
        for f in owner["fields"] or []:
            if f["values"]:
                out.append(f"| {owner['name']}.{f['name']} | {', '.join(f['values'])} |")
    from tracelink import ontology
    strict, loose = ontology.enforced(ontology.document(m))
    out += ["", "## What Relate enforces", "",
            "`model/tracelink.relate.json` is the same model as Relate's own ontology document (Ontology Graph Spec "
            "1.1.0). `data/demo.rl` and every case file store it with `db.ontology.set` and `db.ontology.apply` "
            "(`python -m tracelink.ontology --apply FILE`), and the case seal records its version. Relate then refuses, "
            "in that file:", "",
            "- a record without its key (`id`), or a second record with the same key;",
            "- a record missing a required field (bold above), or a field holding the wrong type of value;",
            "- a CIT, VAT or WHT return without the Return label;",
            "- a link whose ends are the wrong types, for the link types that join one pair: " + ", ".join(strict) + ".",
            "",
            "Relate keeps the rest for reading only: the definitions, the code lists, and the link types that join "
            "several pairs (" + ", ".join(loose) + "), which keep their names. Fields and types the model does not "
            "name are still accepted, so the app's case work can be written. The SHACL shapes check all of it "
            "(`python -m tracelink.model --validate FILE`).", "",
            "The ontology procedures are a Relate preview. Only `tracelink/ontology.py` turns the preview on, in its "
            "own process; the server, the MCP server and the agent open stores without it, so no client can change "
            "the model, and the rules still hold in the file. Relate in the browser cannot load the model, so the "
            "no-install demo leaves the rules to the case files of the installed app. A file holding the model needs "
            "Relate 1.5 or later to open; the app pins relate-db 1.5.0, because 1.6.0 renamed the ontology preview "
            "features it uses."]
    out += ["", "## Case work", "",
            "What the app and the agent write while a case is worked. These types are named in the model but have "
            "no shapes: the code that writes them checks them (the seal and `verify_case`).", "",
            "| Type or link | What it is |", "|---|---|"]
    out += [f"| {c['name']} | {c['definition']} |" for c in m["work"] + m["workLinks"]]
    return "\n".join(out) + "\n"


def render(m):
    from tracelink import ontology
    return {TTL: render_ttl(m), SHAPES: render_shapes(m), DOC: render_doc(m), ontology.DOC: ontology.render(m)}


def write(m=None):
    m = m or current_model()
    for path, text in render(m).items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    return m


def stale(m=None):
    """The generated files that differ from what the code writes now."""
    m = m or current_model()
    return [p for p, text in render(m).items() if not p.exists() or p.read_text() != text]


def written_version():
    """The model version in model/tracelink.ttl as committed."""
    hit = re.search(r'owl:versionInfo "([^"]+)"', TTL.read_text())
    return hit.group(1) if hit else None


# ---------- checking a store against the model ----------

def _iri(kind, key):
    return DATA_NS + kind + "/" + urllib.parse.quote(str(key), safe="")


def export_rdf(db):
    """The store as an rdflib Graph (see the module text), and the labels and link types the model lacks."""
    from rdflib import RDF, Graph, Literal, Namespace, URIRef

    tl, tll = Namespace(NS), Namespace(LINK_NS)
    g = Graph()
    known = {c["name"] for c in _model_terms()["classes"]}
    known_links = {t["name"] for t in _model_terms()["links"]}
    work, work_links = set(WORK_CLASSES), set(WORK_LINKS)
    unknown = set()
    ref = {}

    def put(s, k, v):
        for x in v if isinstance(v, list) else [v]:
            g.add((s, tl[k], Literal(x)))

    for r in db.execute("MATCH (n) RETURN n"):
        n = r["n"]
        s = URIRef(_iri("node", n.element_id))
        ref[n.element_id] = s
        if set(n.labels) & work:
            continue
        for x in n.labels:
            if x not in known:
                unknown.add(f"type {x}")
            g.add((s, RDF.type, tl[x]))
        for k, v in n.properties.items():
            put(s, k, v)
    for r in db.execute("MATCH (a)-[x]->(b) RETURN x"):
        x = r["x"]
        if x.type in work_links:
            continue
        if x.type not in known_links:
            unknown.add(f"link type {x.type}")
        s = URIRef(_iri("link", x.element_id))
        g.add((s, RDF.type, tll[x.type]))
        g.add((s, tl["from"], ref[x.start_node_element_id]))
        g.add((s, tl["to"], ref[x.end_node_element_id]))
        for k, v in x.properties.items():
            put(s, k, v)
    return g, sorted(unknown)


_TERMS = {}


def _model_terms():
    """The model as committed, read from model/tracelink.ttl (not rebuilt: checking a store never builds a world)."""
    if "m" not in _TERMS:
        from rdflib import OWL, RDF, RDFS, Graph, Namespace

        g = Graph().parse(TTL)
        tl, tll = Namespace(NS), Namespace(LINK_NS)
        work = {str(s) for s in g.subjects(RDFS.subClassOf, tl.CaseWork)}
        classes = [{"name": str(s)[len(NS):]} for s in g.subjects(RDF.type, OWL.Class)
                   if str(s).startswith(NS) and str(s) not in work and s != tl.CaseWork]
        links = [{"name": str(s)[len(LINK_NS):]} for s in g.subjects(RDF.type, OWL.Class) if str(s).startswith(LINK_NS)]
        _TERMS["m"] = {"classes": classes, "links": links}
    return _TERMS["m"]


def validate(db):
    """Problems in `db` against the model: labels and link types the model lacks, then each SHACL violation as
    one line ('<focus> <path>: <message>'). An empty list means the store fits the model."""
    import pyshacl
    from rdflib import Graph

    g, unknown = export_rdf(db)
    shapes = Graph().parse(SHAPES)
    ok, report, _ = pyshacl.validate(g, shacl_graph=shapes, inference="none", allow_warnings=False)
    out = [f"not in the model: {u}" for u in unknown]
    if not ok:
        from rdflib import Namespace
        SH = Namespace("http://www.w3.org/ns/shacl#")
        for res in report.subjects(SH.resultSeverity, SH.Violation):
            focus = report.value(res, SH.focusNode)
            path = report.value(res, SH.resultPath)
            msg = report.value(res, SH.resultMessage)
            out.append(f"{_short(g, focus)} {str(path).rsplit('#', 1)[-1] if path else ''}: {msg}")
    return sorted(out)


def _short(g, focus):
    """A violation's record by its key (a link by its source row), else by its place in the store."""
    from rdflib import RDF, Namespace
    tl = Namespace(NS)
    kind = ",".join(sorted(str(t).rsplit("#", 1)[-1] for t in g.objects(focus, RDF.type)))
    key = g.value(focus, tl["id"]) or g.value(focus, tl["sourcePk"]) or str(focus).rsplit("/", 1)[-1]
    return f"{kind} {key}"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--write", action="store_true", help="regenerate the model files")
    ap.add_argument("--check", action="store_true", help="exit 1 when the model files are stale")
    ap.add_argument("--validate", metavar="STORE", help="check a Relate store against the shapes")
    a = ap.parse_args(argv)
    if a.write:
        m = write()
        print(f"model {m['version']}: {len(m['classes'])} types, {len(m['links'])} link types, "
              f"{len(m['work'])} case-work types; wrote {TTL.relative_to(ROOT)}, {SHAPES.relative_to(ROOT)}, "
              f"{DOC.relative_to(ROOT)}")
    if a.check:
        bad = stale()
        print("model files up to date" if not bad else "stale: " + ", ".join(str(p.relative_to(ROOT)) for p in bad))
        if bad:
            return 1
    if a.validate:
        import relate
        problems = validate(relate.connect(a.validate, read_only=True))
        print(f"{a.validate}: fits the model {written_version()}" if not problems
              else "\n".join(problems) + f"\n{len(problems)} problems")
        return 1 if problems else 0
    if not (a.write or a.check or a.validate):
        ap.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
