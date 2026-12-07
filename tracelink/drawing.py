"""The case's neighbourhood from Relate: the Relationships drawing and the "In the graph" summary.

Fixed Cypher with parameters only, read through the read-only connection; the projection is built in Python.
The drawing keeps the front-end's contract (web/src/data.ts `Drawing`): the case's firm, the things it shares (bank
account, address, director, owner) and the other firms through them, its clearing agents, the parties it pays or is
paid by, its invoices, the parties abroad named on its own records, and a line for any firm in its group case that no
drawn line reaches. Every line carries the records behind it. Dots are released in steps of at most 25: the closest
first (firms in the same group case or with a fired check), then one source family at a time.
"""

import datetime as dt

from .records import iso

FAMILIES = (("register", "Company register"), ("bank", "Bank records"), ("customs", "Customs"),
            ("invoices", "Invoices"), ("returns", "Tax returns"), ("questions", "Possible links"))
FAMILY_POS = {f: i for i, (f, _) in enumerate(FAMILIES)}
STEP = 25           # dots per step
MAX_NODES = 200     # past this the answer says it was capped
HUB_AT = 10         # a shared thing that touches this many other taxpayers is one counted dot, never opened through
SAMPLE = 25         # other taxpayers shown per shared thing

THING = {"BankAccount": ("account", "bank"), "Address": ("address", "register"), "Person": ("person", "register"),
         "ForeignParty": ("foreign", "register")}
SHARE = {"HOLDS": ("Holds this bank account", "Same bank account"),
         "LOCATED_AT": ("At this address", "Same address"),
         "DIRECTS": ("Director", "Same director"),
         "OWNS": ("Owner", "Same owner")}
ABROAD = {"REPORTS_PAYEE": ("Paid abroad (withholding tax return)", "Same payee abroad", "returns"),
          "DISCLOSES_RELATED": ("Related party (company income tax return)", "Same related party", "returns"),
          "SUPPLIED_BY": ("Supplier on its imports (customs)", "Same foreign supplier", "customs")}
SYSTEM_FAMILY = {"customs": "customs", "bank": "bank", "register": "register", "invoice": "invoices",
                 "returns": "returns", "ledger": "returns", "parties": "register"}
KIND_ORDER = {"firm": 0, "person": 1, "foreign": 2, "account": 3, "address": 4, "agent": 5, "party": 6}

# ---------- the queries ----------
SEED = "MATCH (t:Taxpayer {id: $tin}) RETURN t.label AS label"

# Things the firm holds or is at (accounts, addresses) and those that direct or own it (people, foreign owners).
THINGS_OUT = """
MATCH (t:Taxpayer {id: $tin})-[r:HOLDS|LOCATED_AT]->(x)
RETURN x.id AS thing, labels(x) AS kinds, x.label AS label, x.country AS country, x.knownShared AS known,
       type(r) AS rel, r.sourcePk AS pk, r.validFrom AS since
"""
THINGS_IN = """
MATCH (x)-[r:DIRECTS|OWNS]->(t:Taxpayer {id: $tin})
RETURN x.id AS thing, labels(x) AS kinds, x.label AS label, x.country AS country, null AS known,
       type(r) AS rel, r.sourcePk AS pk, r.validFrom AS since
"""
# The other taxpayers touching one thing.
THROUGH_OUT = """
MATCH (o:Taxpayer)-[r:HOLDS|LOCATED_AT]->(x {id: $thing}) WHERE o.id <> $tin
RETURN o.id AS tin, o.label AS label, type(r) AS rel, r.sourcePk AS pk, r.validFrom AS since
"""
THROUGH_IN = """
MATCH (x {id: $thing})-[r:DIRECTS|OWNS]->(o:Taxpayer) WHERE o.id <> $tin
RETURN o.id AS tin, o.label AS label, type(r) AS rel, r.sourcePk AS pk, r.validFrom AS since
"""
AGENTS = """
MATCH (t:Taxpayer {id: $tin})<-[:IMPORTED_BY]-(d:Declaration)-[:DECLARED_BY]->(g:ClearingAgent)
RETURN g.id AS thing, g.label AS label, d.id AS decl, d.dateRegistered AS day
"""
AGENT_OTHERS = """
MATCH (g:ClearingAgent {id: $thing})<-[:DECLARED_BY]-(:Declaration)-[:IMPORTED_BY]->(o:Taxpayer) WHERE o.id <> $tin
RETURN count(DISTINCT o) AS n
"""
PAYMENTS = """
MATCH (t:Taxpayer {id: $tin})-[:HOLDS]->(a:BankAccount)<-[d:PAID_FROM|PAID_TO]-(p:Payment)-[:PAID_FROM|PAID_TO]->(b:BankAccount)
WHERE b <> a
OPTIONAL MATCH (o)-[:HOLDS]->(b)
RETURN type(d) = 'PAID_FROM' AS out, o.id AS other, o.label AS label, labels(o) AS kinds, b.id AS account,
       b.country AS country, p.id AS pay, p.amount AS amount, p.valueDate AS day
"""
INVOICES = """
MATCH (t:Taxpayer {id: $tin})<-[r:BILLED_TO|SUPPLIED_BY]-(i:Invoice)-[r2:BILLED_TO|SUPPLIED_BY]->(o)
WHERE o <> t AND type(r) <> type(r2)
RETURN type(r) = 'SUPPLIED_BY' AS out, o.id AS other, o.label AS label, labels(o) AS kinds, o.country AS country,
       i.id AS inv, i.amount AS amount, i.issueDate AS day
"""
FOREIGN = """
MATCH (t:Taxpayer {id: $tin})-[:FILED]->(rec:Return)-[l:DISCLOSES_RELATED|REPORTS_PAYEE]->(f)
RETURN f.id AS thing, labels(f) AS kinds, f.label AS label, f.country AS country, type(l) AS rel, rec.id AS rec
UNION ALL
MATCH (t:Taxpayer {id: $tin})<-[:IMPORTED_BY]-(rec:Declaration)-[l:SUPPLIED_BY]->(f:ForeignParty)
RETURN f.id AS thing, labels(f) AS kinds, f.label AS label, f.country AS country, type(l) AS rel, rec.id AS rec
"""
FOREIGN_OTHERS = """
MATCH (f {id: $thing})<-[l:DISCLOSES_RELATED|REPORTS_PAYEE]-(rec:Return)<-[:FILED]-(o:Taxpayer) WHERE o.id <> $tin
RETURN o.id AS tin, o.label AS label, type(l) AS rel, rec.id AS pk
UNION ALL
MATCH (f {id: $thing})<-[l:SUPPLIED_BY]-(rec:Declaration)-[:IMPORTED_BY]->(o:Taxpayer) WHERE o.id <> $tin
RETURN o.id AS tin, o.label AS label, type(l) AS rel, rec.id AS pk
"""

# "In the graph": records by kind, and the direct links to parties (not to records).
RECORDS = """
MATCH (t:Taxpayer {id: $tin})-[:FILED]->(r:Return) RETURN labels(r) AS labels, r.tax AS tax, r.period AS period, null AS day
UNION ALL
MATCH (t:Taxpayer {id: $tin})<-[:IMPORTED_BY]-(d:Declaration) RETURN labels(d) AS labels, null AS tax, null AS period, d.dateRegistered AS day
UNION ALL
MATCH (t:Taxpayer {id: $tin})<-[:BILLED_TO]-(i:Invoice) RETURN labels(i) AS labels, null AS tax, null AS period, i.issueDate AS day
UNION ALL
MATCH (t:Taxpayer {id: $tin})-[:HOLDS]->(:BankAccount)<-[:PAID_FROM|PAID_TO]-(p:Payment) RETURN labels(p) AS labels, null AS tax, null AS period, p.valueDate AS day
UNION ALL
MATCH (t:Taxpayer {id: $tin})<-[:CHARGED_TO]-(l:LedgerEntry) RETURN labels(l) AS labels, l.tax AS tax, l.period AS period, null AS day
"""
LINKS = """
MATCH (t:Taxpayer {id: $tin})-[l]-(o)
WHERE NOT o:Declaration AND NOT o:Invoice AND NOT o:Return AND NOT o:LedgerEntry AND NOT o:Payment
RETURN o.id AS id, labels(o) AS kinds, type(l) AS rel, coalesce(l.status, 'observed') AS status
"""
KIND_LABEL = {"VatReturn": "VAT returns", "CitReturn": "Company income tax returns", "WhtReturn": "Withholding tax returns",
              "Declaration": "Customs declarations", "Invoice": "Invoices", "Payment": "Bank payments",
              "LedgerEntry": "Taxpayer account entries"}
LINK_LABEL = {"HOLDS": "Holds this bank account", "LOCATED_AT": "At this address", "DIRECTS": "Director",
              "OWNS": "Owner", "SHARES_DIRECTOR": "Shares a director", "SHARES_ADDRESS": "Shares an address",
              "SHARES_ACCOUNT": "Shares a bank account", "SHARES_AGENT": "Shares a clearing agent"}
STATUS_ORDER = {"observed": 0, "derived": 1, "possible": 2}


def rows(db, q, **p):
    return [dict(r) for r in db.execute(q, p)]


def ym(day):
    """A date -> yyyymm."""
    if isinstance(day, (dt.date, dt.datetime)):
        return day.year * 100 + day.month
    return None


def graph_case(db, tin, fired_of, limit=25):
    """GET /api/case/<ref>: records by kind, the checks that fired on it, and its direct neighbours."""
    if not rows(db, SEED, tin=tin):
        return None
    acc = {}
    for r in rows(db, RECORDS, tin=tin):
        k = next((x for x in r["labels"] if x != "Return"), "Record")
        a = acc.setdefault(k, {"kind": k, "label": KIND_LABEL.get(k, k), "tax": r.get("tax"), "count": 0,
                               "first": None, "last": None})
        a["count"] += 1
        p = r["period"] if isinstance(r["period"], int) else ym(r["day"])
        if p is not None:
            a["first"] = p if a["first"] is None else min(a["first"], p)
            a["last"] = p if a["last"] is None else max(a["last"], p)
    records = sorted(acc.values(), key=lambda a: (-a["count"], a["kind"]))
    nodes = {}
    for r in rows(db, LINKS, tin=tin):
        firm = "Taxpayer" in r["kinds"]
        n = nodes.setdefault(r["id"], {"id": r["id"], "kind": "entity" if firm else "mention", "hub": False,
                                       "hubDegree": None, "fired": bool(firm and fired_of(r["id"])), "strength": 0.0,
                                       "links": {}, "best": 9})
        if not firm:
            n["kinds"] = r["kinds"]
        st = r["status"]
        link = n["links"].setdefault(r["rel"], {"rel": r["rel"], "label": LINK_LABEL.get(r["rel"], "Linked in the records"),
                                                "status": st, "count": 0})
        link["count"] += 1
        n["best"] = min(n["best"], STATUS_ORDER.get(st, 3))
    ordered = sorted(nodes.values(), key=lambda n: (not n["fired"], n["best"], n["kind"], n["id"]))
    shown = []
    for n in ordered[:limit]:
        n = dict(n)
        n["links"] = sorted(n.pop("links").values(), key=lambda x: (STATUS_ORDER.get(x["status"], 3), x["rel"]))
        del n["best"]
        shown.append(n)
    return {"ref": tin, "entity": tin, "personal": False, "records": records, "fired": fired_of(tin),
            "neighbours": {"total": len(ordered), "shown": len(shown), "more": max(0, len(ordered) - len(shown)),
                           "limit": limit, "nodes": shown, "capped": False}}


def drawing(db, tin, rel, fired_of):
    """GET /api/case/<ref>/drawing. `rel` is the case's relationships answer (its group cases with proofs);
    `fired_of(tin)` the checks that fired on a taxpayer."""
    seed_rows = rows(db, SEED, tin=tin)
    if not seed_rows:
        return None
    nodes, edges, units = {}, {}, []
    seed = f"firm:{tin}"
    nodes[seed] = {"key": seed, "kind": "firm", "label": seed_rows[0]["label"], "ref": tin, "seed": True,
                   "family": None, "hub": False, "count": None, "group": [], "fired": False}
    group_of = {}
    for g in rel.get("groups", []):
        for m in g["members"]:
            if m["id"] != tin:
                group_of.setdefault(m["id"], set()).update(c["id"] for c in g["checks"])

    def node(key, kind="party", label=None, ref=None, family=None, country=None):
        n = nodes.get(key)
        if n is None:
            n = nodes[key] = {"key": key, "kind": kind, "label": label, "ref": ref, "seed": False, "family": family,
                              "hub": False, "count": None, "group": [], "fired": False}
            if country and kind in ("account", "foreign"):
                n["country"] = country
        return n

    def party(pid, label, family, kinds=(), country=None):
        """A taxpayer is a firm dot keyed by its ref; a foreign party is a foreign dot; anything else a party dot."""
        kinds = kinds or ()
        if "ForeignParty" in kinds:
            return node(f"thing:{pid}", "foreign", label, family=family, country=country)
        if "Taxpayer" in kinds:
            n = node(f"firm:{pid}", "firm", label, ref=pid, family=family)
            if pid in group_of:
                n["group"] = sorted(group_of[pid], key=lambda i: int(i[1:]))
            if fired_of(pid):
                n["fired"] = True
            return n
        return node(f"thing:{pid}", "party", label, family=family, country=country)

    def edge(a, b, label, family, status="record", n=None, total=None, pks=(), phrase=None, days=(), when="none"):
        k = f"{a}|{b}|{label}"
        e = edges.get(k)
        if e is None:
            e = edges[k] = {"key": k, "from": a, "to": b, "label": label, "phrase": phrase or label, "status": status,
                            "family": family, "n": 0, "total": None, "records": [], "question": None,
                            "dateKind": when, "date": None, "dates": None, "validFrom": None, "validTo": None,
                            "period": None}
        ds = sorted(iso(d) for d in days if d)
        if when == "event" and ds:
            d = e["dates"] or {"first": ds[0], "last": ds[-1]}
            d = {"first": min(d["first"], ds[0]), "last": max(d["last"], ds[-1])}
            e["dates"], e["date"] = d, d["first"] if d["first"] == d["last"] else None
        elif when == "state" and ds and (e["validFrom"] is None or ds[0] < e["validFrom"]):
            e["validFrom"] = ds[0]
        e["n"] += n if n is not None else max(1, len([p for p in pks if p]))
        if total is not None:
            e["total"] = round((e["total"] or 0) + float(total), 2)
        e["records"] = sorted(set(e["records"]) | {p for p in pks if p})[:20]
        return e

    def unit(tier, strength, family, keys):
        units.append((tier, -float(strength or 0), FAMILY_POS[family], keys[-1], keys))

    def hot(n):
        return bool(n["group"] or n["fired"])

    def through(tkey, fam, others, words_of, inward):
        """The other taxpayers touching a shared thing; a hub is one counted dot, never opened through."""
        t = nodes[tkey]
        by = {}
        for x in others:
            by.setdefault(x["tin"], []).append(x)
        t["count"] = len(by)
        if len(by) >= HUB_AT or not by:
            t["hub"] = len(by) >= HUB_AT
            unit(1, 0, fam, [tkey])
            return
        for o_tin in sorted(by)[:SAMPLE]:
            xs = by[o_tin]
            o = party(o_tin, xs[0]["label"], fam, ("Taxpayer",))
            w, ph = words_of(xs[0]["rel"])
            a, b = (tkey, o["key"]) if inward(xs[0]["rel"]) else (o["key"], tkey)
            edge(a, b, w, fam, pks=[x["pk"] for x in xs], phrase=ph, days=[x.get("since") for x in xs], when="state")
            unit(0 if hot(o) else 1, 1, fam, [tkey, o["key"]])

    # shared things: account, address, director, owner
    for r in rows(db, THINGS_OUT, tin=tin) + rows(db, THINGS_IN, tin=tin):
        kind, fam = THING.get(next((k for k in r["kinds"] if k in THING), ""), ("party", "register"))
        words, phrase = SHARE[r["rel"]]
        tkey = f"thing:{r['thing']}"
        label = r["label"] if kind != "account" else None
        node(tkey, kind, label, family=fam, country=r["country"])
        inward = r["rel"] in ("DIRECTS", "OWNS")
        if inward:
            edge(tkey, seed, words, fam, pks=[r["pk"]], phrase=phrase, days=[r["since"]], when="state")
            others = rows(db, THROUGH_IN, tin=tin, thing=r["thing"])
        else:
            edge(seed, tkey, words, fam, pks=[r["pk"]], phrase=phrase, when="state")
            others = rows(db, THROUGH_OUT, tin=tin, thing=r["thing"])
        through(tkey, fam, others, lambda rel, w=words, p=phrase: SHARE.get(rel, (w, p)),
                lambda rel: rel in ("DIRECTS", "OWNS"))

    # clearing agents: one counted dot each, never opened through
    agents = {}
    for r in rows(db, AGENTS, tin=tin):
        agents.setdefault(r["thing"], {"label": r["label"], "decls": [], "days": []})
        agents[r["thing"]]["decls"].append(r["decl"])
        agents[r["thing"]]["days"].append(r["day"])
    for gid, a in sorted(agents.items()):
        akey = f"thing:{gid}"
        n = node(akey, "agent", a["label"], family="customs")
        n["hub"], n["count"] = True, rows(db, AGENT_OTHERS, tin=tin, thing=gid)[0]["n"]
        edge(seed, akey, "Clearing agent for its imports", "customs", n=len(a["decls"]), pks=a["decls"],
             phrase="Same clearing agent", days=a["days"], when="event")
        unit(1, 0, "customs", [akey])

    # payments, summed per counterparty and direction
    pays = {}
    for r in rows(db, PAYMENTS, tin=tin):
        k = (r["other"] or r["account"], r["out"])
        p = pays.setdefault(k, {"r": r, "pks": [], "days": [], "total": 0.0})
        p["pks"].append(r["pay"])
        p["days"].append(r["day"])
        p["total"] += float(r["amount"] or 0)
    for (other, out), p in sorted(pays.items(), key=lambda kv: (kv[0][0], kv[0][1])):
        r = p["r"]
        if r["other"]:
            o = party(r["other"], r["label"], "bank", r["kinds"], r["country"])
        else:
            o = node(f"thing:{r['account']}", "account", None, family="bank", country=r["country"])
        a, b = (seed, o["key"]) if out else (o["key"], seed)
        edge(a, b, "Pays", "bank", n=len(p["pks"]), total=p["total"], pks=p["pks"], days=p["days"], when="event")
        unit(0 if hot(o) else 1, p["total"], "bank", [o["key"]])

    # invoices, summed per counterparty and direction
    invs = {}
    for r in rows(db, INVOICES, tin=tin):
        p = invs.setdefault((r["other"], r["out"]), {"r": r, "pks": [], "days": [], "total": 0.0})
        p["pks"].append(r["inv"])
        p["days"].append(r["day"])
        p["total"] += float(r["amount"] or 0)
    for (other, out), p in sorted(invs.items(), key=lambda kv: (kv[0][0], kv[0][1])):
        r = p["r"]
        o = party(other, r["label"], "invoices", r["kinds"], r["country"])
        a, b = (seed, o["key"]) if out else (o["key"], seed)
        edge(a, b, "Invoices", "invoices", n=len(p["pks"]), total=p["total"], pks=p["pks"], days=p["days"],
             when="event")
        unit(0 if hot(o) else 1, p["total"], "invoices", [o["key"]])

    # parties named on its own returns and import declarations
    named = {}
    for r in rows(db, FOREIGN, tin=tin):
        x = named.setdefault((r["thing"], r["rel"]), {"r": r, "pks": []})
        x["pks"].append(r["rec"])
    for (thing, rel_type), x in sorted(named.items()):
        r = x["r"]
        words, phrase, fam = ABROAD[rel_type]
        if "Taxpayer" in r["kinds"]:      # a related party at home, on the income tax return
            o = party(thing, r["label"], fam, r["kinds"])
            edge(seed, o["key"], words, fam, pks=x["pks"], phrase=phrase)
            unit(0 if hot(o) else 1, 0, fam, [o["key"]])
            continue
        fkey = f"thing:{thing}"
        node(fkey, "foreign", r["label"], family=fam, country=r["country"])
        edge(seed, fkey, words, fam, pks=x["pks"], phrase=phrase)
        others = [o for o in rows(db, FOREIGN_OTHERS, tin=tin, thing=thing) if o["rel"] == rel_type]
        through(fkey, fam, others, lambda rel, w=words, p=phrase: (w, p), lambda rel: False)

    # a firm in this case's group case that no drawn line reaches: joined by the check's own line
    for g in rel.get("groups", []):
        for m in g["members"]:
            other = m["id"]
            if other == tin or f"firm:{other}" in nodes:
                continue
            o = node(f"firm:{other}", "firm", ref=other)
            o["group"] = sorted(group_of.get(other, ()), key=lambda i: int(i[1:]))
            for c in g["checks"]:
                srcs = (c.get("proof") or {}).get("sources") or []
                fam = next((SYSTEM_FAMILY[s["system"]] for s in srcs if s.get("system") in SYSTEM_FAMILY), "register")
                o["family"] = o["family"] or fam
                # a check between two firms has no direction: the line gets no arrowhead (4zx2)
                edge(seed, o["key"], c["name"], fam, n=len(srcs) or 1, pks=[s["recordId"] for s in srcs])["directed"] = False
            unit(0, 0, o["family"] or "register", [o["key"]])

    return release(seed, nodes, edges, units)


def release(seed, nodes, edges, units):
    """Step 0: the closest ≤ STEP dots by tier and strength; then one source family per step."""
    step_of = {seed: 0}
    units.sort(key=lambda u: (u[0], u[1], u[2], u[3]))
    placed, left = 0, []
    for u in units:
        new = [k for k in u[4] if k not in step_of]
        if placed + len(new) <= STEP:
            for k in new:
                step_of[k] = 0
            placed += len(new)
        else:
            left.append(u)
    steps = [{"step": 0, "family": None, "label": "Closest links", "nodes": placed}]
    capped = False
    for fam, flabel in FAMILIES:
        pending = [u for u in left if FAMILIES[u[2]][0] == fam]
        while pending:
            if len(step_of) - 1 >= MAX_NODES:
                capped = True
                break
            s, count, rest = len(steps), 0, []
            for u in pending:
                new = [k for k in u[4] if k not in step_of]
                if count + len(new) <= STEP or count == 0:
                    for k in new:
                        step_of[k] = s
                    count += len(new)
                else:
                    rest.append(u)
            if count:
                steps.append({"step": s, "family": fam, "label": flabel, "nodes": count})
            pending = rest
    out_nodes = [dict(n, step=step_of[k]) for k, n in nodes.items() if k in step_of]
    out_nodes.sort(key=lambda n: (not n["seed"], FAMILY_POS.get(n["family"], 9), KIND_ORDER.get(n["kind"], 9),
                                  str(n["ref"] or n["label"] or n["key"])))
    out_edges = [dict(e, step=max(step_of[e["from"]], step_of[e["to"]])) for e in edges.values()
                 if e["from"] in step_of and e["to"] in step_of]
    out_edges.sort(key=lambda e: (FAMILY_POS[e["family"]], e["status"] != "record", e["key"]))
    return {"seed": seed, "nodes": out_nodes, "edges": out_edges, "steps": steps, "total": len(nodes) - 1,
            "capped": capped or len(nodes) > len(step_of)}


def group_drawing(db, members, rels, fired_of, proof_ids=(), addressee=None):
    """GET /api/case/<group key>/drawing: one drawing seeded on every member firm at once.

    Each member's own drawing (`rels[tin]` its relationships answer), merged by dot key; every member is marked as this
    case (`seed`), the addressee as the one asked (`asked`). Step 0 holds the members, the dots that link two or more of
    them (a shared clearing agent, supplier, account, director; a member on another member's line) and the dots the
    finding's proof records name; the rest of each member's neighbourhood follows one source family a step."""
    parts = [(m, drawing(db, m, rels[m], fired_of)) for m in members]
    parts = [(m, d) for m, d in parts if d]
    if not parts:
        return None
    mkeys = {f"firm:{m}" for m, _ in parts}
    nodes, edges, pair_lines = {}, {}, set()
    for m, d in parts:
        for n in d["nodes"]:
            k = n["key"]
            if k == f"firm:{m}" or k not in nodes:
                nodes[k] = {x: v for x, v in n.items() if x != "step"}
        for e in d["edges"]:
            if e["key"] in edges:
                continue
            if e["from"] in mkeys and e["to"] in mkeys:     # a check's own line, drawn once per pair, not both ways
                pair = (frozenset((e["from"], e["to"])), e["label"])
                if pair in pair_lines:
                    continue
                pair_lines.add(pair)
            edges[e["key"]] = {x: v for x, v in e.items() if x != "step"}
    asked = f"firm:{addressee}" if f"firm:{addressee}" in mkeys else f"firm:{parts[0][0]}"
    for k in mkeys:
        nodes[k].update(seed=True, asked=k == asked, group=[], fired=False)

    touch = {}
    for e in edges.values():
        for a, b in ((e["from"], e["to"]), (e["to"], e["from"])):
            if a in mkeys:
                touch.setdefault(b, set()).add(a)
    proof = set(proof_ids)
    near = {k for k, ms in touch.items() if k not in mkeys and len(ms) >= 2}
    near |= {k for k in nodes if k.split(":", 1)[-1] in proof and k not in mkeys}
    for e in edges.values():
        if proof.intersection(e["records"]):
            near |= {e["from"], e["to"]} - mkeys
    # Proof records on the members' own lines (the declarations behind a shared clearing agent) come first in the list.
    units = [(-1, 0, FAMILY_POS.get(nodes[k]["family"], 0), k, [k]) for k in sorted(mkeys - {asked})]
    for k in sorted(near):
        units.append((0, 0, FAMILY_POS.get(nodes[k]["family"] or "register", 0), k, [k]))
    for k in sorted(set(nodes) - mkeys - near):
        strength = sum(e["total"] or 0 for e in edges.values() if k in (e["from"], e["to"]))
        units.append((1, -float(strength), FAMILY_POS.get(nodes[k]["family"] or "register", 0), k, [k]))
    out = release(asked, nodes, edges, units)
    out["members"] = sorted(mkeys, key=lambda k: (k != asked, k))
    out["linking"] = sorted(near)
    return out
