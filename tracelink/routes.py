"""How is this linked to the case? Routes between two records, asked of Relate (step 4zy).

One read (tracelink/routes.cypher) finds the shortest chains of up to 4 links joining a dot to the case firm on the
case copy, walking only links made from a record. This module folds those chains into routes an officer can read:

  - a step is a fact an officer would say aloud. Records in the middle of a chain (payments, customs entries,
    invoices, returns, the bank accounts at each end of a payment) are the step's evidence, never stops of their own;
    a person, a firm, a party abroad or a clearing agent is a stop;
  - chains with the same stops and the same kind of steps are one route (six payments are one step, not six routes);
  - a route through a hub (a clearing agent, a known shared address, or an address or account that 10 or more firms
    share) is counted, never shown;
  - at most 3 routes: those resting on records first, then fewer links, a possible link (record linkage) last;
  - "Why it matters" comes from the checks that fired on the case, never from the agent: a finding whose own
    records the route uses gives its why line, its question and the lawful explanations with the record that
    would show each (agent/request.py).

The browser's worker runs the same Cypher and a port of this code (web/src/relate/routes.ts) on its in-memory case
copy; tests/test_routes.py holds the two to the same answer. Plain Cypher only, so the same read runs on the office
store over Bolt.
"""

import pathlib

from agent.request import ASK, MAY_SAY
from tracelink.drawing import HUB_AT

QUERY = (pathlib.Path(__file__).resolve().parent / "routes.cypher").read_text()
HUBS = """UNWIND $ids AS i MATCH (h {id: i})
OPTIONAL MATCH (h)-[:HOLDS|LOCATED_AT|LIVES_AT]-(t:Taxpayer)
RETURN h.id AS id, labels(h) AS kinds, h.label AS name, h.knownShared AS shared, count(DISTINCT t) AS firms"""
NAMES = "UNWIND $ids AS i MATCH (t {id: i}) RETURN t.id AS id, t.label AS name, labels(t) AS kinds"
MAX_ROUTES = 3
MAX_TIES = 3       # routes of the shortest length past the 3 shown, named in a note to swap in (i2-borrow-ux.md 3.3)
MAX_LINKS = 4
PARTIES = ("Taxpayer", "Person", "ForeignParty", "ClearingAgent")
FILED_BY_FIRM = ("company-register", "taxpayer-register", "tax-returns")
WHO_WROTE = {      # who wrote a record, by its source; never a grade (i2-borrow-ux.md 3.1)
    "company-register": "Filed by the firm with the registrar",
    "taxpayer-register": "Filed by the firm with the registrar",
    "tax-returns": "Filed by the firm: its own account",
    "bank-registry": "From the bank",
    "bank-feed": "From the bank",
    "customs": "From customs, as declared for the importer",
    "e-invoice": "From the e-invoicing system, issued by the seller",
    "ledger": "The tax office's own ledger",
    "record-linkage": "Worked out by record linkage: no record says it",
}
MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
POSSIBLE = "No record shows it: a question to ask, not a finding."


def conf():
    """What the browser's port needs besides the code: the query, the words and the limits (tracelink/site.py)."""
    return {"query": QUERY, "hubs": HUBS, "names": NAMES, "hubAt": HUB_AT, "maxRoutes": MAX_ROUTES, "maxTies": MAX_TIES,
            "whoWrote": WHO_WROTE, "filedByFirm": list(FILED_BY_FIRM),
            "ask": {k: v[0][0] for k, v in ASK.items()},
            "maySay": {k: [[t, s] for t, s, _ in v] for k, v in MAY_SAY.items()}}


# ---------- words ----------

def day(iso):
    """'2012-02-17' -> '17 Feb 2012'."""
    if not iso:
        return ""
    y, m, d = str(iso)[:10].split("-")
    return f"{int(d)} {MONTHS[int(m) - 1]} {y}"


def period(p):
    """'202512' -> 'Dec 2025'; a year stays a year."""
    p = str(p)
    return f"{MONTHS[int(p[4:6]) - 1]} {p[:4]}" if len(p) == 6 and p.isdigit() and 1 <= int(p[4:6]) <= 12 else p


def owner_s(n):
    """Willow Foods -> Willow Foods'; Elm Minerals -> Elm Minerals'; Kite Motor -> Kite Motor's."""
    return n + ("'" if n.endswith("s") else "'s")


def money(x):
    """278721.75 -> '278,721.75 XTS'."""
    return f"{x:,.2f} XTS"


def kind(n):
    for k in PARTIES + ("BankAccount", "Address", "Payment", "Declaration", "Invoice", "Return"):
        if k in n["kinds"]:
            return k
    return n["kinds"][0] if n["kinds"] else "Record"


def name(n):
    return n.get("name") or n["id"]


def times(n):
    return "once" if n == 1 else "twice" if n == 2 else f"{n} times"


def plural(n, one, many):
    return f"{n} {one if n == 1 else many}"


def source(prefix, label, ids):
    return {"label": label, "who": WHO_WROTE.get(prefix, ""), "ids": ids, "prefix": prefix}


def span(dates):
    ds = sorted(d for d in dates if d)
    if not ds:
        return ""
    if ds[0][:4] == ds[-1][:4] and len(ds) > 1:
        return f"in {ds[0][:4]}"
    return f"on {day(ds[0])}" if ds[0] == ds[-1] else f"{day(ds[0])} to {day(ds[-1])}"


# ---------- chains into steps ----------

def segments(nodes, links):
    """Cut one chain at its stops: [(stop_a, middle nodes, links, stop_b)]. The chain's two ends are stops too."""
    out, start, mid, ls = [], nodes[0], [], []
    for i, ln in enumerate(links):
        nxt = nodes[i + 1]
        ls.append(ln)
        if i + 1 == len(links) or kind(nxt) in PARTIES:
            out.append((start, mid, ls, nxt))
            start, mid, ls = nxt, [], []
        else:
            mid.append(nxt)
    return out


def shape(a, mid, ls, b):
    """What kind of step a segment is, and the key that merges like segments of different chains."""
    types = [x["type"] for x in ls]
    mids = [kind(m) for m in mid]
    if types == ["MAY_BE_SAME"] or "MAY_BE_SAME" in types:
        return "possible", tuple(m["id"] for m in mid)
    if types in (["DIRECTS"], ["OWNS"]):
        return types[0].lower(), ()
    if mids == ["BankAccount"] and types == ["HOLDS", "HOLDS"]:
        return "account", (mid[0]["id"],)
    if mids == ["Address"] and set(types) <= {"LOCATED_AT", "LIVES_AT"}:
        return "address", (mid[0]["id"],)
    if "Payment" in mids:
        return "payments", ()
    if mids == ["Declaration"] and set(types) == {"IMPORTED_BY", "SUPPLIED_BY"}:
        return "imports", ()
    if mids == ["Declaration"] and set(types) == {"IMPORTED_BY", "DECLARED_BY"}:
        return "agent", ()
    if mids == ["Invoice"]:
        return "invoices", ()
    if mids == ["Return"] and "DISCLOSES_RELATED" in types:
        return "discloses", ()
    if mids == ["Return"] and "REPORTS_PAYEE" in types:
        return "payee", ()
    return "other", tuple(types) + tuple(m["id"] for m in mid)


def gather(group):
    """The records of one step merged over every chain that has it: {id: node} and the links in first-seen order."""
    nodes, links, seen = {}, [], set()
    for a, mid, ls, b in group:
        for m in mid:
            nodes.setdefault(m["id"], m)
        for x in ls:
            k = (x["type"], x["from"], x.get("row"))
            if k not in seen:
                seen.add(k)
                links.append(x)
    return nodes, links


def step(kind_, group, prev_subject):
    """One step from the segments of every chain that has it: sentence, sources, records, and what it draws."""
    a, _, ls0, b = group[0]
    mids, links = gather(group)
    stops = [a["id"], b["id"]]
    s = {"kind": kind_, "possible": kind_ == "possible", "stops": stops, "subject": None}
    rows = [x["row"] for x in links if x.get("row")]
    if kind_ in ("directs", "owns"):
        x = ls0[0]
        owner, firm = (a, b) if x["from"] == a["id"] else (b, a)
        s["subject"] = owner["id"]
        also = " also" if prev_subject == owner["id"] else ""
        since = f" since {day(x.get('since'))}" if x.get("since") else ""
        if kind_ == "directs":
            s["text"] = f"{name(owner)} has{also} been a director of {name(firm)}{since}."
        else:
            share = f" ({x['share']}%)" if x.get("share") is not None else ""
            s["text"] = f"{name(owner)}{' also' if also else ''} owns part of {name(firm)}{share}{since}."
        s["sources"] = [source("company-register", "Company register entry", rows)]
    elif kind_ == "account":
        acct = next(iter(mids.values()))
        s["text"] = f"{name(a)} and {name(b)} both hold bank account {acct['id']}."
        s["sources"] = [source("bank-registry", "Bank account register · 2 entries", rows)]
    elif kind_ == "address":
        addr = next(iter(mids.values()))
        s["text"] = f"{name(a)} and {name(b)} are both registered at {name(addr)}."
        pre = sorted({r.split(":")[0] for r in rows}) or ["taxpayer-register"]
        label = "Taxpayer register" if pre == ["taxpayer-register"] else "Company register"
        s["sources"] = [source(pre[0], f"{label} · {plural(len(rows), 'entry', 'entries')}", rows)]
    elif kind_ == "payments":
        holders = {}
        for x in links:
            if x["type"] == "HOLDS":
                acct = x["to"] if x.get("to") else None
                holders[acct] = x["from"]
        pays = []
        for pid, p in mids.items():
            if kind(p) != "Payment":
                continue
            frm = to = None
            for x in links:
                if x.get("pay") == pid and x["type"] == "PAID_FROM":
                    frm = holders.get(x["acct"])
                if x.get("pay") == pid and x["type"] == "PAID_TO":
                    to = holders.get(x["acct"])
            pays.append({"id": pid, "date": p.get("date"), "amount": p.get("amount") or 0, "from": frm, "to": to,
                         "note": p.get("note")})
        pays.sort(key=lambda p: (p["date"] or "", p["id"]))
        names = {a["id"]: name(a), b["id"]: name(b)}
        for p in pays:
            p["fromName"], p["toName"] = names.get(p["from"], p["from"]), names.get(p["to"], p["to"])
        total = round(sum(p["amount"] for p in pays), 2)
        dirs = {(p["from"], p["to"]) for p in pays}
        when = span([p["date"] for p in pays])
        if len(dirs) > 1:
            s["text"] = f"{name(a)} and {name(b)} paid each other {times(len(pays))} {when}: {money(total)}."
        else:
            f, t = next(iter(dirs))
            s["text"] = f"{names.get(f, f)} paid {names.get(t, t)} {times(len(pays))} {when}: {money(total)}."
        notes = {p["note"] for p in pays}
        if len(notes) == 1 and None not in notes:
            s["text"] += f' Each payment says "{next(iter(notes))}".' if len(pays) > 1 else \
                f' The payment says "{next(iter(notes))}".'
        s["payments"] = pays
        s["totals"] = [{"from": f, "fromName": names.get(f, f), "to": t, "toName": names.get(t, t),
                        "amount": round(sum(p["amount"] for p in pays if (p["from"], p["to"]) == (f, t)), 2)}
                       for f, t in sorted(dirs, key=lambda d: (str(d[0]), str(d[1])))]
        held = sorted({x["row"] for x in links if x["type"] == "HOLDS" and x.get("row")})
        s["sources"] = [source("bank-feed", f"Bank payments · {plural(len(pays), 'record', 'records')}",
                               [p["id"] for p in pays]),
                        source("bank-registry", f"Bank account register · {plural(len(held), 'entry', 'entries')}",
                               held)]
    elif kind_ in ("imports", "agent"):
        decs = sorted((m for m in mids.values() if kind(m) == "Declaration"), key=lambda m: (m.get("date") or "", m["id"]))
        firm, other = (a, b) if kind(a) == "Taxpayer" else (b, a)
        when = span([d.get("date") for d in decs])
        n = plural(len(decs), "customs entry", "customs entries")
        if kind_ == "imports":
            s["text"] = f"{name(firm)} imported goods from {name(other)}: {n} {when}."
        else:
            s["text"] = f"{name(other)} lodged {n} for {name(firm)} {when}."
        s["sources"] = [source("customs", f"Customs entries · {plural(len(decs), 'record', 'records')}",
                               [d["id"] for d in decs])]
    elif kind_ == "invoices":
        inv = sorted(mids.values(), key=lambda m: (m.get("date") or "", m["id"]))
        firm, other = (a, b) if kind(a) == "Taxpayer" else (b, a)
        total = round(sum(m.get("amount") or 0 for m in inv), 2)
        s["text"] = f"{name(other)} invoiced {name(firm)} {times(len(inv))}: {money(total)}."
        s["sources"] = [source("e-invoice", f"Invoices · {plural(len(inv), 'record', 'records')}",
                               [m["id"] for m in inv])]
    elif kind_ in ("discloses", "payee"):
        rets = sorted(mids.values(), key=lambda m: (m.get("period") or "", m["id"]))
        filer_id = next((x["from"] for x in links if x["type"] == "FILED"), a["id"])
        filer, other = (a, b) if filer_id == a["id"] else (b, a)
        periods = ", ".join(period(x) for x in sorted({str(m.get("period")) for m in rets if m.get("period")}))
        of = f" for {periods}" if periods else ""
        if kind_ == "discloses":
            s["text"] = f"{owner_s(name(filer))} tax return{of} names {name(other)} as a related party."
        else:
            s["text"] = f"{owner_s(name(filer))} withholding tax return{of} lists {name(other)} as a payee."
        s["sources"] = [source("tax-returns", f"Tax returns · {plural(len(rets), 'record', 'records')}",
                               [m["id"] for m in rets])]
    elif kind_ == "possible":
        x = next(x for x in links if x["type"] == "MAY_BE_SAME")
        why = "; ".join(x.get("levels") or []) or "record linkage"
        if mids:
            acct = next(iter(mids.values()))
            s["text"] = (f"Bank account {acct['id']} may belong to {name(b if kind(b) != 'Taxpayer' else a)} "
                         f"({why}). {POSSIBLE}")
        else:
            s["text"] = f"{name(a)} and {name(b)} may be the same party ({why}). {POSSIBLE}"
        s["sources"] = [source("record-linkage", "Record linkage · no record", [])]
    else:
        s["text"] = f"{name(a)} and {name(b)} are linked through {plural(len(mids), 'record', 'records')}."
        pre = sorted({r.split(":")[0] for r in rows})
        s["sources"] = [source(p, "Records", sorted({r for r in rows if r.startswith(p + ":")})) for p in pre]
    s["records"] = sorted(set(mids) | set(rows))
    s["nodes"] = [a["id"]] + sorted(mids) + [b["id"]]
    s["links"] = [{"type": x["type"], "from": x["from"], "to": x["to"]} for x in links]
    return s


def chains(rows):
    """Query rows -> chains with each link's far end; chains that visit a record twice are dropped."""
    out = []
    for r in rows:
        nodes, links = r["nodes"], r["links"]
        ids = [n["id"] for n in nodes]
        if len(set(ids)) != len(ids):
            continue
        ls = []
        for i, x in enumerate(links):
            a, b = ids[i], ids[i + 1]
            y = dict(x)
            y["to"] = b if x["from"] == a else a
            if y["type"] in ("PAID_FROM", "PAID_TO"):
                pay = a if kind(nodes[i]) == "Payment" else b
                y["pay"], y["acct"] = pay, b if pay == a else a
            ls.append(y)
        out.append((nodes, ls))
    return out


def fold(rows, case):
    """Chains -> routes (all of them, ordered), each read from the case firm outwards."""
    routes, order = {}, []
    for nodes, links in chains(rows):
        if nodes[0]["id"] != case:              # read from the case firm outwards
            nodes, links = nodes[::-1], links[::-1]
        segs = segments(nodes, links)
        key, kinds = [], []
        for a, mid, ls, b in segs:
            k, extra = shape(a, mid, ls, b)
            key.append((a["id"], k, extra, b["id"]))
            kinds.append(k)
        key = tuple(key)
        if key not in routes:
            routes[key] = {"segs": [[] for _ in segs], "kinds": kinds, "links": len(links), "first": len(order)}
            order.append(key)
        for i, sg in enumerate(segs):
            routes[key]["segs"][i].append(sg)
    out = []
    for key in order:
        r = routes[key]
        steps, prev = [], None
        for k, group in zip(r["kinds"], r["segs"]):
            s = step(k, group, prev)
            prev = s.pop("subject")
            steps.append(s)
        for i, s in enumerate(steps):
            s["n"] = i + 1
        stops = [s["stops"][0] for s in steps] + [steps[-1]["stops"][1]]
        out.append({"steps": steps, "stops": stops, "links": r["links"], "first": r["first"],
                    "possible": any(s["possible"] for s in steps)})
    out.sort(key=lambda r: (r["possible"], r["links"], r["first"]))
    return out


def route_name(r, names):
    """Named by what joins them: the stops in between, or the kind of record the one step rests on."""
    mid = r["stops"][1:-1]
    if mid:
        return "Through " + " and ".join(names.get(m, m) for m in mid)
    s = r["steps"][0]
    if s["kind"] == "account":
        return f"Through account {s['nodes'][1]}"
    if s["kind"] == "address":
        return f"Through {names.get(s['nodes'][1], s['nodes'][1])}"
    return {"payments": "Through bank payments", "imports": "Through customs entries", "agent": "Through customs entries",
            "invoices": "Through invoices", "discloses": "Through a tax return", "payee": "Through a tax return",
            "directs": "Directly: the company register", "owns": "Directly: the company register",
            "possible": "Through a possible match"}.get(s["kind"], "Through other records")


def hub_why(h):
    if "ClearingAgent" in h["kinds"]:
        return f"{name(h)}, a clearing agent that lodges customs entries for many firms. Sharing a clearing agent says little on its own"
    if h.get("shared"):
        return f"{name(h)}, a known shared address ({str(h['shared']).replace('_', ' ')}). Sharing it says little on its own"
    what = "bank account" if "BankAccount" in h["kinds"] else "address"
    return f"{name(h)}, a {what} shared by {h['firms']} firms. Sharing it says little on its own"


def is_hub(h):
    return "ClearingAgent" in h["kinds"] or bool(h.get("shared")) or (h["firms"] or 0) >= HUB_AT


# ---------- why it matters ----------

def closing(r, case, names, hits, others, check_names=None):
    """The closing block from the case's findings, never from the agent."""
    used = {x for s in r["steps"] for x in s["records"]}
    found = []
    for h in hits:
        if case not in h["members"] or not used & set(h["refs"]):
            continue
        who = " and ".join(f"{names.get(m, m)} ({m})" for m in h["members"] if m != case) or "the other firm"
        found.append({"check": h["check"], "name": (check_names or {}).get(h["check"], h["check"]), "why": h["why"],
                      "ask": ASK[h["check"]][0][0].format(others=who) if h["check"] in ASK else None,
                      "lawful": [f"{t.format(others=who)} {s[0].upper()}{s[1:].format(others=who)}."
                                 for t, s, _ in MAY_SAY.get(h["check"], [])]})
    lines = []
    if not found:
        lines.append(f"No check fired on this route. It shows how {names.get(r['stops'][-1])} is linked to "
                     f"{names.get(case)}; nothing more is claimed.")
    pre = {src["prefix"] for s in r["steps"] for src in s["sources"]}
    if pre and pre <= set(FILED_BY_FIRM):
        backed = [o["name"] for o in others if o is not r and o.get("outside")]
        lines.append("Every step rests on what the firms filed themselves. "
                     + (f"{backed[0]} backs it from outside." if backed
                        else "A bank or customs record would back it from outside."))
    for s in r["steps"]:
        if s["possible"]:
            lines.append(f"Step {s['n']} is a possible link that no record shows. It is a question to ask, not a "
                         "finding.")
    return {"findings": found, "lines": lines}


def routes(db, a, b, case, hits, check_names=None):
    """Routes from record a to record b on the store `db` (a case copy), read from the case firm. hits: the checks'
    hits on the case ({check, members, refs, why}). Returns the answer GET /api/case/<ref>/routes gives."""
    rows = list(db.execute(QUERY, {"a": a, "b": b}))
    ends = {r["id"]: r for r in db.execute(HUBS, {"ids": [a, b]})}
    out = {"from": a, "to": b, "case": case, "cypher": QUERY, "maxLinks": MAX_LINKS, "routes": [], "hubs": []}
    for e in (a, b):
        if e in ends and is_hub(ends[e]):
            out.update(state="hub", hub={"id": e, "name": name(ends[e]), "why": hub_why(ends[e])})
            return names_of(db, out, [a, b])
    if a == b or not ends.get(a) or not ends.get(b):
        out["state"] = "none"
        return names_of(db, out, [a, b])
    all_routes = fold(rows, case)
    inner = sorted({n for r in all_routes for s in r["steps"] for n in s["nodes"][1:-1]}
                   | {n for r in all_routes for n in r["stops"][1:-1]})
    hubs = {h["id"]: h for h in db.execute(HUBS, {"ids": inner}) if is_hub(h)} if inner else {}
    shown, ties, counted = [], [], {}
    for r in all_routes:
        via = [n for s in r["steps"] for n in s["nodes"][1:-1] if n in hubs] + [n for n in r["stops"][1:-1] if n in hubs]
        if via:
            counted[via[0]] = counted.get(via[0], 0) + 1
        elif len(shown) < MAX_ROUTES:
            shown.append(r)
        elif len(ties) < MAX_TIES and not r["possible"] and r["links"] == shown[0]["links"]:
            ties.append(r)
    out["checks"] = sorted({h["check"] for h in hits if case in h["members"]})
    both = shown + ties
    members = {m for h in hits if case in h["members"] for m in h["members"]}   # named in "Why it matters"
    ids = sorted({n for r in both for s in r["steps"] for n in s["nodes"]} | {a, b, case} | members)
    found = list(db.execute(NAMES, {"ids": ids}))
    names = {x["id"]: x["name"] or x["id"] for x in found}
    out["kinds"] = {x["id"]: kind(x) for x in found}
    for r in both:
        r["name"] = route_name(r, names) + (" (possible link)" if r["possible"] else "")
        r["outside"] = any(src["prefix"] not in FILED_BY_FIRM and src["prefix"] != "record-linkage"
                           for s in r["steps"] for src in s["sources"])
    for r in both:
        r["closing"] = closing(r, case, names, hits, both, check_names)
        r["nodes"] = sorted({n for s in r["steps"] for n in s["nodes"]})
        r["records"] = sorted({x for s in r["steps"] for x in s["records"]})
        del r["first"]
    out["routes"] = shown
    out["ties"] = ties
    out["hubs"] = [{"id": h, "name": name(hubs[h]), "why": hub_why(hubs[h]), "routes": n} for h, n in counted.items()]
    out["state"] = "found" if shown else ("hubs" if counted else "none")
    out["names"] = names
    return out


def names_of(db, out, ids):
    out["names"] = {x["id"]: x["name"] or x["id"] for x in db.execute(NAMES, {"ids": ids})}
    return out
