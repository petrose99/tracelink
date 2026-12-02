"""Build a small, made-up tax world and write it into a Relate graph store.

Everything here is invented: the country (Norvale), the revenue office, every firm, person,
bank account and amount. Amounts are in XTS, the ISO 4217 code reserved for testing.
Foreign countries use the user-assigned ISO codes XA, XB and XC.

The world is a quiet background economy with nine planted patterns, one per relationship
check (R1-R9), and a lawful lookalike next to each that the checks must leave alone.
What was planted goes to `planted.json` for the tests; the app and the agent never read it.

    python world/generate.py --seed 7 --out data/demo.rl
"""

import argparse
import datetime as dt
import json
import pathlib
import random
import shutil

import relate

HOME = "XN"          # Norvale
CUR = "XTS"
FLOOR = 100_000      # the checks' money floor over 12 months

FIRST = ["Kestrel", "Marula", "Basalt", "Cobalt", "Juniper", "Harbor", "Saffron", "Granite", "Willow", "Ember",
         "Falcon", "Indigo", "Larch", "Meridian", "Nimbus", "Orchid", "Pioneer", "Quartz", "Rowan", "Summit",
         "Tamarind", "Umber", "Vista", "Wren", "Yarrow", "Zephyr", "Acacia", "Birch", "Cedar", "Delta",
         "Elm", "Fern", "Gale", "Heron", "Ivory", "Jasper", "Kite", "Lotus", "Maple", "Nova", "Onyx", "Pine",
         "Raven", "Sable", "Teak", "Upland", "Valley", "Wattle"]
LAST = ["Trading", "Logistics", "Builders", "Foods", "Textiles", "Motors", "Pharma", "Hardware", "Electrics",
        "Agri", "Minerals", "Packaging"]
SECTOR = {"Trading": "retail", "Logistics": "transport", "Builders": "construction", "Foods": "food",
          "Textiles": "manufacturing", "Motors": "retail", "Pharma": "health", "Hardware": "retail",
          "Electrics": "retail", "Agri": "agriculture", "Minerals": "mining", "Packaging": "manufacturing"}
PEOPLE = ["Ama Osei", "Ben Torres", "Chidi Nwosu", "Dina Patel", "Elif Kaya", "Femi Adeyemi", "Grace Lim",
          "Hugo Brandt", "Ines Duarte", "Jon Moller", "Kofi Mensah", "Lena Novak", "Malik Haddad", "Nora Berg",
          "Omar Farouk", "Priya Rao", "Quinn Hale", "Rosa Lima", "Sami Okafor", "Tara Quinn", "Uma Sethi",
          "Viktor Ilic", "Wanjiru Kamau", "Yusuf Demir", "Zara Hussain", "Alan Reyes", "Bea Santos",
          "Carl Jensen", "Dara Kim", "Eli Navarro"]
STREETS = ["Market Street", "Station Road", "River Lane", "Hill View", "Mill Road", "Church Street",
           "Harbour Way", "Kingsway", "Garden Row", "Bridge Street"]
FOREIGN = [("Atlas Holdings Ltd", "XA"), ("Bluewater Supply Co", "XB"), ("Corvid Industrial", "XC"),
           ("Dunmore Exports", "XA"), ("Eastline Components", "XB"), ("Fairhaven Textiles", "XC"),
           ("Goldcrest Machinery", "XA"), ("Highmark Foods", "XB"), ("Ironbridge Parts", "XC"),
           ("Juno Advisory", "XA"), ("Keystone Chemicals", "XB"), ("Lumen Electronics", "XC"),
           ("Mosaic Trade", "XA"), ("Northgate Metals", "XB"), ("Oakridge Group", "XC")]
OFFICE_PARK = "Unit 4, Norvale Business Park"
AGENT_OFFICE = "12 Customs Road, Port Norvale"
HS = ["8471.30", "6204.62", "8708.29", "3004.90", "1006.30", "7308.90", "8517.62", "3923.10"]


class World:
    def __init__(self, seed):
        self.r = random.Random(seed)
        self.nodes = {k: [] for k in ("Taxpayer", "Person", "ForeignParty", "ClearingAgent", "Address",
                                      "BankAccount", "Declaration", "Invoice", "Payment", "Return", "LedgerEntry")}
        self.links = []                 # (type, from_label, from_id, to_label, to_id, props)
        self.planted = []
        self.n = {"T": 0, "P": 0, "A": 0, "ACC": 0, "D": 0, "I": 0, "PAY": 0, "R": 0, "L": 0}
        self.names = iter(self.r.sample([f"{a} {b}" for a in FIRST for b in LAST], 400))
        given = [x.split()[0] for x in PEOPLE]
        family = [x.split()[1] for x in PEOPLE]
        self.people = iter(self.r.sample([f"{g} {f}" for g in given for f in family], 300))
        self.foreign = {}
        self.addresses = {}
        self.end = dt.date(2025, 12, 31)
        self.start = self.end - dt.timedelta(days=364)

    # ---------- ids and nodes ----------
    def nid(self, k, prefix, width=3):
        self.n[k] += 1
        return f"{prefix}-{self.n[k]:0{width}d}"

    def link(self, typ, fl, fid, tl, tid, **props):
        props.setdefault("status", "observed")
        self.links.append((typ, fl, fid, tl, tid, props))

    def day(self, lo=0, hi=364):
        return self.start + dt.timedelta(days=self.r.randint(lo, hi))

    def address(self, text, known=None):
        aid = "ADR-" + "".join(c for c in text.lower() if c.isalnum())[:32]
        if aid not in self.addresses:
            self.addresses[aid] = text
            self.nodes["Address"].append({"id": aid, "label": text, "knownShared": known})
        return aid

    def account(self, holder_label, holder_id, country=HOME, kind="current"):
        aid = self.nid("ACC", "ACC", 4)
        bic = f"NVBK{HOME}01" if country == HOME else f"OFBK{country}2X"
        self.nodes["BankAccount"].append({"id": aid, "bankBic": bic, "country": country, "accountKind": kind})
        self.link("HOLDS", holder_label, holder_id, "BankAccount", aid, sourcePk=f"bank-registry:{aid}")
        return aid

    def firm(self, reg=None, address=None, status="active", sector=None):
        tin = self.nid("T", "NV-T")
        name = next(self.names)
        reg = reg or dt.date(self.r.randint(2008, 2021), self.r.randint(1, 12), self.r.randint(1, 28))
        self.nodes["Taxpayer"].append({"id": tin, "label": name, "sector": sector or SECTOR[name.split()[-1]],
                                       "status": status, "regDate": reg.isoformat()})
        addr = address or f"{self.r.randint(1, 240)} {self.r.choice(STREETS)}, Norvale"
        self.link("LOCATED_AT", "Taxpayer", tin, "Address", self.address(addr, self.known(addr)),
                  sourcePk=f"taxpayer-register:{tin}")
        acc = self.account("Taxpayer", tin)
        return {"tin": tin, "name": name, "acc": acc, "reg": reg}

    def known(self, addr):
        return {OFFICE_PARK: "office_park", AGENT_OFFICE: "agent_office"}.get(addr)

    def person(self):
        pid = self.nid("P", "NV-P")
        self.nodes["Person"].append({"id": pid, "label": next(self.people)})
        return pid

    def fparty(self, i=None):
        name, country = FOREIGN[i] if i is not None else self.r.choice(FOREIGN)
        if name not in self.foreign:
            fid = "FP-" + "".join(c for c in name.lower() if c.isalnum())
            self.nodes["ForeignParty"].append({"id": fid, "label": name, "country": country})
            acc = self.account("ForeignParty", fid, country=country)
            self.foreign[name] = {"id": fid, "acc": acc, "label": name}
        return self.foreign[name]

    def agent(self, name):
        aid = self.nid("A", "NV-A")
        self.nodes["ClearingAgent"].append({"id": aid, "label": name})
        return aid

    # ---------- records ----------
    def role(self, holder_label, holder_id, firm, kind="DIRECTS", pct=None, since=None):
        since = since or firm["reg"]
        self.link(kind, holder_label, holder_id, "Taxpayer", firm["tin"], sourcePk=f"company-register:{firm['tin']}:{holder_id}",
                  sharePct=pct, validFrom=since.isoformat())

    def pay(self, frm_acc, to_acc, amount, when, remit=None):
        pid = self.nid("PAY", "PAY", 5)
        self.nodes["Payment"].append({"id": pid, "valueDate": when.isoformat(), "amount": round(float(amount), 2),
                                      "currency": CUR, "remittanceInfo": remit})
        self.link("PAID_FROM", "Payment", pid, "BankAccount", frm_acc, sourcePk=f"bank-feed:{pid}")
        self.link("PAID_TO", "Payment", pid, "BankAccount", to_acc, sourcePk=f"bank-feed:{pid}")
        return pid

    def declare(self, firm, supplier, agent_id, hs, units, value, when, invoice=None):
        did = self.nid("D", "CUS", 5)
        self.nodes["Declaration"].append({"id": did, "dateRegistered": when.isoformat(), "hsCode": hs,
                                          "units": units, "customsValue": round(float(value), 2),
                                          "unitValue": round(value / units, 4), "invoiceNumber": invoice})
        self.link("IMPORTED_BY", "Declaration", did, "Taxpayer", firm["tin"], sourcePk=f"customs:{did}")
        self.link("SUPPLIED_BY", "Declaration", did, "ForeignParty", supplier["id"], sourcePk=f"customs:{did}")
        self.link("DECLARED_BY", "Declaration", did, "ClearingAgent", agent_id, sourcePk=f"customs:{did}")
        return did

    def invoice(self, seller, buyer, amount, when, number):
        iid = self.nid("I", "INV", 5)
        self.nodes["Invoice"].append({"id": iid, "invoiceNumber": number, "issueDate": when.isoformat(),
                                      "amount": round(float(amount), 2)})
        sl = "ForeignParty" if seller["id"].startswith("FP-") else "Taxpayer"
        self.link("SUPPLIED_BY", "Invoice", iid, sl, seller["id"], sourcePk=f"e-invoice:{iid}")
        self.link("BILLED_TO", "Invoice", iid, "Taxpayer", buyer["tin"], sourcePk=f"e-invoice:{iid}")
        return iid

    def ret(self, firm, tax, period, filed=None, discloses=(), payees=()):
        rid = self.nid("R", "RET", 5)
        filed = filed or (dt.date(period // 100, period % 100, 1) + dt.timedelta(days=45))
        self.nodes["Return"].append({"id": rid, "tax": tax, "period": period, "filedAt": filed.isoformat(),
                                     "kind": {"CIT": "CitReturn", "VAT": "VatReturn", "WHT": "WhtReturn"}[tax]})
        self.link("FILED", "Taxpayer", firm["tin"], "Return", rid, sourcePk=f"tax-returns:{rid}")
        for lbl, oid in discloses:
            self.link("DISCLOSES_RELATED", "Return", rid, lbl, oid, sourcePk=f"tax-returns:{rid}:related")
        for fid, amt in payees:
            self.link("REPORTS_PAYEE", "Return", rid, "ForeignParty", fid, sourcePk=f"tax-returns:{rid}:payee", amount=amt)
        return rid

    def returns(self, firm, last_period=202512, discloses=(), payees=(), first_period=None):
        """Monthly VAT, a yearly CIT (with any related parties) and, if payees, a yearly WHT return."""
        y = last_period // 100
        for m in range(1, (last_period % 100) + 1):
            p = y * 100 + m
            if first_period and p < first_period:
                continue
            self.ret(firm, "VAT", p)
        if last_period % 100 == 12 or last_period // 100 < 2025:
            self.ret(firm, "CIT", last_period, discloses=discloses)
        if payees:
            self.ret(firm, "WHT", last_period, payees=payees)
        self.ledger(firm, "VAT", last_period, assessed=self.r.randint(20, 90) * 1000, unpaid=0)

    def ledger(self, firm, tax, period, assessed, unpaid):
        lid = self.nid("L", "LED", 5)
        self.nodes["LedgerEntry"].append({"id": lid, "tax": tax, "period": period, "assessed": float(assessed),
                                          "paid": float(assessed - unpaid)})
        self.link("CHARGED_TO", "LedgerEntry", lid, "Taxpayer", firm["tin"], sourcePk=f"ledger:{lid}")

    def plant(self, check, members, role, note):
        self.planted.append({"check": check, "members": sorted(members), "role": role, "note": note})

    def spread(self, total, n):
        """n amounts summing to total, not round."""
        w = [self.r.uniform(0.6, 1.4) for _ in range(n)]
        return [total * x / sum(w) for x in w]


def build(seed):
    w = World(seed)
    r = w.r
    agents = [w.agent(n) for n in ("Portside Clearing", "Swift Customs Services", "Northbridge Forwarding",
                                   "Delta Brokers")]

    # ---------- background economy: should stay quiet ----------
    bg = [w.firm(address=OFFICE_PARK if i % 9 == 0 else None) for i in range(36)]
    suppliers = list(range(10, 15))    # background imports only from these foreign parties
    for i, f in enumerate(bg):
        d = w.person()
        w.role("Person", d, f)
        if i % 3 == 0:
            sup = w.fparty(suppliers[(i // 3) % len(suppliers)])
            for k in range(r.randint(1, 3)):
                units = r.randint(20, 150)        # small: background imports stay under the floor
                val = units * r.uniform(80, 200)
                w.declare(f, sup, agents[i % 4], HS[(i + k) % len(HS)], units, val, w.day(), invoice=None)
        w.returns(f)
    for _ in range(60):                # ordinary domestic trade, small
        a, b = r.sample(bg, 2)
        w.pay(a["acc"], b["acc"], r.uniform(2_000, 25_000), w.day(), remit=f"Invoice {r.randint(1000, 9999)}")

    # ---------- R1: two firms pay the same foreign party, report it as a payee, never call it related ----------
    juno = w.fparty(9)                 # Juno Advisory
    for tag, discloses in (("hit", False), ("lookalike", True)):
        pair = [w.firm(), w.firm()]
        for f in pair:
            w.role("Person", w.person(), f)
            amts = w.spread(r.uniform(140_000, 220_000), 4)
            for a in amts:
                w.pay(f["acc"], juno["acc"], a, w.day(30, 330), remit="Advisory services")
            w.returns(f, discloses=[("ForeignParty", juno["id"])] if discloses else (),
                      payees=[(juno["id"], round(sum(amts), 2))])
        w.plant("R1", [f["tin"] for f in pair], tag,
                "both pay Juno Advisory and report it as a payee" + ("; both declare it related" if discloses else ""))
        juno = w.fparty(12)            # the lookalike pair pays Mosaic Trade

    # ---------- R2: foreign parent ships goods to its subsidiary; no related party declared ----------
    for tag, idx, discloses in (("hit", 0, False), ("lookalike", 6, True)):
        parent = w.fparty(idx)
        sub = w.firm()
        w.role("Person", w.person(), sub)
        w.role("ForeignParty", parent["id"], sub, kind="OWNS", pct=r.choice([60, 75, 100]))
        for k in range(3):
            units = r.randint(200, 500)
            w.declare(sub, parent, agents[k % 4], HS[k], units, units * r.uniform(200, 320), w.day())
        w.returns(sub, discloses=[("ForeignParty", parent["id"])] if discloses else ())
        w.plant("R2", [sub["tin"]], tag, f"{parent['label']} owns it and consigns goods to it"
                + ("; declared related" if discloses else ""))

    # ---------- R3: two importers, same agent, same supplier, same goods, same unit value ----------
    for tag, idx, gap in (("hit", 1, 0.02), ("lookalike", 4, 0.35)):
        sup = w.fparty(idx)
        pair = [w.firm(), w.firm()]
        unit = r.uniform(120, 180)
        for j, f in enumerate(pair):
            w.role("Person", w.person(), f)
            for k in range(2):
                units = r.randint(600, 900)
                w.declare(f, sup, agents[1], "6204.62", units, units * unit * (1 + gap * j), w.day(20, 340))
            w.returns(f)
        w.plant("R3", [f["tin"] for f in pair], tag,
                f"same agent and supplier ({sup['label']}), unit values {round(gap * 100)}% apart")

    # ---------- R4: one person directs both; they trade; neither discloses the other ----------
    for tag, discloses in (("hit", False), ("lookalike", True)):
        pair = [w.firm(), w.firm()]
        p = w.person()
        for f in pair:
            w.role("Person", p, f)
        for a in w.spread(r.uniform(260_000, 400_000), 6):
            x, y = r.sample(pair, 2)
            w.pay(x["acc"], y["acc"], a, w.day(), remit="Goods supplied")
        w.returns(pair[0], discloses=[("Taxpayer", pair[1]["tin"])] if discloses else ())
        w.returns(pair[1], discloses=[("Taxpayer", pair[0]["tin"])] if discloses else ())
        w.plant("R4", [f["tin"] for f in pair], tag, "a common director; they pay each other"
                + ("; both declare the other related" if discloses else ""))

    # ---------- R5: shared address (not a known shared one); they trade ----------
    for tag, addr in (("hit", "7 Quarry Lane, Norvale"), ("lookalike", AGENT_OFFICE)):
        pair = [w.firm(address=addr), w.firm(address=addr)]
        for f in pair:
            w.role("Person", w.person(), f)
            w.returns(f)
        for a in w.spread(r.uniform(180_000, 260_000), 5):
            x, y = r.sample(pair, 2)
            w.pay(x["acc"], y["acc"], a, w.day(), remit="Services")
        w.plant("R5", [f["tin"] for f in pair], tag, f"same address ({addr}); they pay each other")

    # ---------- R6: circular flow A -> B -> C -> A ----------
    for tag, spacing in (("hit", 12), ("lookalike", 70)):
        ring = [w.firm(), w.firm(), w.firm()]
        for f in ring:
            w.role("Person", w.person(), f)
            w.returns(f)
        amt = r.uniform(300_000, 450_000)
        d0 = w.day(20, 150)
        for k in range(3):
            w.pay(ring[k]["acc"], ring[(k + 1) % 3]["acc"], amt * (1 - 0.01 * k), d0 + dt.timedelta(days=spacing * k),
                  remit="Consulting")
        w.plant("R6", [f["tin"] for f in ring], tag, f"money goes round the three, legs {spacing} days apart")

    # ---------- R7: pass-through ----------
    for tag, keep in (("hit", 0.012), ("lookalike", 0.30)):
        f = w.firm()
        w.role("Person", w.person(), f)
        w.returns(f)
        src, dst = w.fparty(2), w.fparty(5)
        for k in range(2):
            amt = r.uniform(150_000, 260_000)
            d0 = w.day(30, 300)
            w.pay(src["acc"], f["acc"], amt, d0, remit="Trade finance")
            w.pay(f["acc"], dst["acc"], amt * (1 - keep), d0 + dt.timedelta(days=r.randint(2, 8)), remit="Settlement")
        w.plant("R7", [f["tin"]], tag, f"money in from abroad, {round((1 - keep) * 100, 1)}% sent abroad within days")

    # ---------- R8: old firm stops filing with tax unpaid; a new firm with the same director takes over ----------
    for tag, unpaid in (("hit", 240_000), ("lookalike", 0)):
        old = w.firm(reg=dt.date(2016, 3, 1), status="dormant")
        p = w.person()
        w.role("Person", p, old)
        w.returns(old, last_period=202503)
        w.ledger(old, "CIT", 202412, assessed=unpaid + 80_000, unpaid=unpaid)
        new = w.firm(reg=dt.date(2025, 6, 10))
        w.role("Person", p, new, since=dt.date(2025, 6, 10))
        w.returns(new, first_period=202506)
        w.plant("R8", [old["tin"], new["tin"]], tag,
                f"old firm's last return March 2025, {unpaid} XTS unpaid; new firm registered June 2025, same director")

    # ---------- R9: customs value far below what was paid for the same invoice ----------
    for tag, ratio in (("hit", 1.55), ("lookalike", 1.04)):
        f = w.firm()
        w.role("Person", w.person(), f)
        w.returns(f)
        sup = w.fparty(7 if tag == "hit" else 10)
        for k in range(3):
            num = f"{sup['id'][3:6].upper()}-{r.randint(10000, 99999)}"
            units = r.randint(300, 600)
            cv = units * r.uniform(250, 400)
            d0 = w.day(10, 320)
            w.declare(f, sup, agents[2], HS[k + 2], units, cv, d0, invoice=num)
            w.invoice(sup, f, cv * ratio, d0 - dt.timedelta(days=5), num)
            w.pay(f["acc"], sup["acc"], cv * ratio, d0 + dt.timedelta(days=r.randint(3, 20)), remit=f"INV {num}")
        w.plant("R9", [f["tin"]], tag, f"paid {round((ratio - 1) * 100)}% more than the customs value, same invoices")

    return w


def write(w, out):
    out = pathlib.Path(out)
    if out.exists():
        shutil.rmtree(out) if out.is_dir() else out.unlink()
    db = relate.connect(str(out))
    for label, rows in w.nodes.items():
        if not rows:
            continue
        if label == "Return":
            for kind in ("CitReturn", "VatReturn", "WhtReturn"):
                rs = [x for x in rows if x["kind"] == kind]
                db.execute(f"UNWIND $rows AS r CREATE (n:Return:{kind}) SET n = r", {"rows": rs})
        else:
            db.execute(f"UNWIND $rows AS r CREATE (n:{label}) SET n = r", {"rows": rows})
    groups = {}
    for typ, fl, fid, tl, tid, props in w.links:
        groups.setdefault((typ, fl, tl), []).append({"a": fid, "b": tid, "p": {k: v for k, v in props.items() if v is not None}})
    for (typ, fl, tl), rows in groups.items():
        db.execute(f"UNWIND $rows AS r MATCH (a:{fl} {{id: r.a}}), (b:{tl} {{id: r.b}}) "
                   f"CREATE (a)-[x:{typ}]->(b) SET x = r.p", {"rows": rows})
    for q in DATES:
        db.execute(q)
    for q in DERIVE.values():
        db.execute(q)
    db.execute("CREATE (:GraphMeta {synthetic: true, country: 'Norvale', currency: $cur, windowFrom: date($f), "
               "windowTo: date($t), floor: $floor})",
               {"cur": CUR, "f": w.start.isoformat(), "t": w.end.isoformat(), "floor": FLOOR})
    return db


# ISO strings in, proper dates in the graph.
DATES = [
    "MATCH (n:Taxpayer) SET n.regDate = date(n.regDate)",
    "MATCH (n:Declaration) SET n.dateRegistered = date(n.dateRegistered)",
    "MATCH (n:Invoice) SET n.issueDate = date(n.issueDate)",
    "MATCH (n:Payment) SET n.valueDate = date(n.valueDate)",
    "MATCH (n:Return) SET n.filedAt = date(n.filedAt)",
    "MATCH ()-[r:DIRECTS|OWNS]->() SET r.validFrom = date(r.validFrom)",
]

# Links worked out from the records: two taxpayers that share something. Each keeps what it went via
# and the source records, so a claim built on it can always be traced back.
DERIVE = {
    "SHARES_DIRECTOR": """
        MATCH (a:Taxpayer)<-[ra:DIRECTS|OWNS]-(p:Person)-[rb:DIRECTS|OWNS]->(b:Taxpayer) WHERE a.id < b.id
        CREATE (a)-[:SHARES_DIRECTOR {status: 'derived', via: p.id, evidenceIds: [ra.sourcePk, rb.sourcePk]}]->(b)""",
    "SHARES_ADDRESS": """
        MATCH (a:Taxpayer)-[la:LOCATED_AT]->(x:Address)<-[lb:LOCATED_AT]-(b:Taxpayer) WHERE a.id < b.id
        CREATE (a)-[:SHARES_ADDRESS {status: 'derived', via: x.id, knownShared: x.knownShared,
                evidenceIds: [la.sourcePk, lb.sourcePk]}]->(b)""",
    "SHARES_ACCOUNT": """
        MATCH (a:Taxpayer)-[ha:HOLDS]->(x:BankAccount)<-[hb:HOLDS]-(b:Taxpayer) WHERE a.id < b.id
        CREATE (a)-[:SHARES_ACCOUNT {status: 'derived', via: x.id, evidenceIds: [ha.sourcePk, hb.sourcePk]}]->(b)""",
    "SHARES_AGENT": """
        MATCH (a:Taxpayer)<-[:IMPORTED_BY]-(da:Declaration)-[:DECLARED_BY]->(g:ClearingAgent)
              <-[:DECLARED_BY]-(db:Declaration)-[:IMPORTED_BY]->(b:Taxpayer) WHERE a.id < b.id
        WITH a, b, g, collect(DISTINCT da.id) + collect(DISTINCT db.id) AS ev
        CREATE (a)-[:SHARES_AGENT {status: 'derived', via: g.id, evidenceIds: ev}]->(b)""",
}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--out", default="data/demo.rl")
    ap.add_argument("--planted", default=None, help="where to write planted.json (default: next to --out)")
    a = ap.parse_args(argv)
    w = build(a.seed)
    db = write(w, a.out)
    planted = pathlib.Path(a.planted or pathlib.Path(a.out).with_name("planted.json"))
    planted.write_text(json.dumps({"seed": a.seed, "planted": w.planted}, indent=1))
    n = list(db.execute("MATCH (n) RETURN count(n) AS n"))[0]["n"]
    m = list(db.execute("MATCH ()-[r]->() RETURN count(r) AS n"))[0]["n"]
    print(f"Norvale world, seed {a.seed}: {len(w.nodes['Taxpayer'])} firms, {n} nodes, {m} links, "
          f"{len(w.planted)} planted -> {a.out}")


if __name__ == "__main__":
    main()
