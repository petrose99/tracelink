"""Build a small, made-up tax world and write it into a Relate graph store.

Everything here is invented: the country (Norvale), the revenue office, every firm, person,
bank account and amount. Amounts are in XTS, the ISO 4217 code reserved for testing.
Foreign countries use the user-assigned ISO codes XA, XB and XC.

The world is a quiet background economy with nine planted patterns, one per relationship
check (R1-R9), and a lawful lookalike next to each that the checks must leave alone.
What was planted goes to `planted.json` for the tests; the app and the agent never read it.

    python world/generate.py --seed 7 --out data/demo.rl
    python world/generate.py --seed 7 --firms 2000 --out /tmp/big.rl     # the same nine cases among 2,000 firms
"""

import argparse
import datetime as dt
import json
import pathlib
import random
import shutil
import time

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
        self.seed = seed
        self.r = random.Random(seed)
        self.clean_names = {}           # register label -> the name before noisy() (tests only, never written)
        self.nodes = {k: [] for k in ("Taxpayer", "Person", "ForeignParty", "ClearingAgent", "Address",
                                      "BankAccount", "Declaration", "Invoice", "Payment", "Return", "LedgerEntry")}
        self.links = []                 # (type, from_label, from_id, to_label, to_id, props)
        self.planted = []
        self.linkage = []               # world/registers.py: what each added register record is (self-test labels)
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


def build(seed, firms=None, registers=False, linkage=False):
    """The world for a seed: 68 firms (36 ordinary, 32 in the planted cases and their lookalikes), or `firms` in
    all, the rest an ordinary economy added by grow(). `registers` adds the mess real registers have
    (world/registers.py: people entered twice, a re-registered firm, unkeyed payees abroad, namesakes) after
    everything else, changing none of the records already there. `linkage` (needs `registers`) then scores every
    register entry against the others of its kind with Splink (world/linkage.py, build-only) into `w.matches`."""
    if firms is not None and firms < BASE_FIRMS:
        raise ValueError(f"firms must be at least {BASE_FIRMS}")
    w = World(seed)
    w.firms_arg, w.registers = firms or BASE_FIRMS, registers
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

    if firms and firms > BASE_FIRMS:
        grow(w, firms - BASE_FIRMS)
    if registers:
        from world import registers as REG
        REG.add(w, seed)
    spellings(w, seed)
    if linkage:
        if not registers:
            raise ValueError("linkage needs registers=True")
        from world import linkage as LK
        w.matches = LK.link_or_stored(w, seed, w.firms_arg)
    return w


# ---------- a bigger, busier background (--firms N) ----------
# The 68-firm demo above stays exactly as it is for a seed. Asking for more firms adds an ordinary economy after it:
# sectors with their own seasons, firms of three sizes, noisy names (typos, suffixes, capitals, namesakes), regular
# domestic suppliers, importers, exporters, foreign-owned firms, groups under one owner, firms that went quiet.
# None of it is planted. Where it comes close to a check's pattern it does so lawfully, the way real records do:
# groups declare each other related, shared addresses are known shared ones (business park, agent's office),
# foreign owners are declared, big importers of the same goods from the same supplier use different agents.

BASE_FIRMS = 68
MORE_FIRST = ["Alder", "Bramble", "Coral", "Dune", "Egret", "Flint", "Glen", "Hazel", "Iris", "Kudu", "Lark",
              "Mesa", "Nectar", "Olive", "Pebble", "Reed", "Sorrel", "Thorn", "Vale", "Wild", "Ash", "Brook",
              "Crest", "Drift", "Eagle", "Fable", "Grove", "Hollow", "Inlet", "Jade", "Knoll", "Lagoon", "Moss",
              "North", "Oak", "Peak", "Ridge", "Stone", "Tide", "Union"]
MID = ["", "", "", "", "Blue ", "Golden ", "New ", "Royal ", "United ", "Prime ", "Green ", "First ", "Twin "]
MORE_LAST = {"Bakery": "food", "Transport": "transport", "Clinic": "health", "Farms": "agriculture",
             "Construction": "construction", "Engineering": "manufacturing", "Supplies": "retail",
             "Fisheries": "food", "Timber": "manufacturing", "Pharmacy": "health", "Hotels": "hospitality",
             "Lodge": "hospitality", "Couriers": "transport", "Quarries": "mining", "Dairy": "agriculture",
             "Furniture": "manufacturing", "Stores": "retail", "Plumbing": "construction"}
SUFFIX = ["", "", "", " Ltd", " Ltd", " (Pty) Ltd", " & Sons", " Holdings", " Co", " Enterprises"]
GIVEN = ["Abel", "Bongani", "Clara", "Dawit", "Esther", "Farid", "Gita", "Hana", "Isaac", "Joy", "Karim", "Lila",
         "Mateo", "Naledi", "Oscar", "Pema", "Rahel", "Simon", "Thandi", "Ugo", "Vera", "Wei", "Xenia", "Yara",
         "Zane", "Amir", "Bella", "Cyrus", "Delia", "Emeka", "Fatima", "Gabriel", "Hiro", "Ivy", "Jamal", "Kira",
         "Leo", "Mira", "Nadia", "Otto"]
FAMILY = ["Abara", "Becker", "Costa", "Dlamini", "Eze", "Fischer", "Gomez", "Horvat", "Ito", "Joshi", "Khan",
          "Larsen", "Mbeki", "Nakamura", "Olsen", "Perez", "Qureshi", "Rossi", "Silva", "Tanaka", "Ueda", "Varga",
          "Weber", "Xu", "Yilmaz", "Zulu", "Achebe", "Bianchi", "Chen", "Dubois", "Engel", "Frey", "Gupta",
          "Hall", "Ivanova", "Jovanovic", "Kowalski", "Lopez", "Moreau", "Ndlovu"]
TOWNS = ["Norvale", "Port Norvale", "Eastbrook", "Kelso", "Ridgeway", "Linden", "Ashford", "Millbrook"]
MORE_STREETS = ["Main Road", "High Street", "Park Avenue", "Forest Drive", "Lake Road", "Ocean View", "Quarry Road",
                "Factory Lane", "Depot Street", "Airport Road", "Mission Road", "Canal Street", "Union Avenue",
                "Victoria Road", "Cross Street", "Orchard Lane", "Valley Road", "Sunset Drive", "Commerce Way",
                "Industrial Road"]
F_FIRST = ["Aldren", "Baxter", "Calloway", "Dorrance", "Everly", "Fenwick", "Garrick", "Hollis", "Ingram", "Kerrigan",
           "Lockwood", "Marsden", "Norcross", "Ollerton", "Prescott", "Radley", "Stanmore", "Thorne", "Wexford",
           "Yardley"]
F_LAST = ["Trading", "Supply", "Industries", "Components", "Machinery", "Foods", "Chemicals", "Textiles",
          "Software", "Consulting"]
F_SUFFIX = [" Ltd", " Co", " GmbH", " SA", " Group", " Inc"]
MORE_AGENTS = ["Harbour Clearing Co", "Lakeside Customs Brokers", "Meridian Freight", "Quayside Agents",
               "Summit Logistics Clearing", "Border Link Services", "Overland Brokers", "Crossing Point Clearing"]
SERVICE = ["Software licence", "Management fee", "Royalty", "Technical services", "Consulting"]
SEASON = {   # relative activity by month, Jan..Dec
    "agriculture": [6, 7, 12, 14, 12, 8, 5, 4, 5, 7, 8, 8],
    "retail": [6, 6, 7, 7, 7, 7, 7, 7, 7, 8, 11, 16],
    "food": [7, 7, 7, 8, 8, 7, 7, 7, 8, 8, 10, 14],
    "construction": [5, 7, 9, 10, 10, 11, 11, 11, 10, 9, 8, 4],
    "hospitality": [14, 7, 6, 8, 5, 6, 12, 10, 6, 6, 8, 15],
    "mining": [8] * 12, "manufacturing": [7, 8, 9, 9, 9, 8, 8, 9, 9, 9, 9, 6], "transport": [7, 7, 8, 8, 8, 8, 8, 8, 8, 9, 10, 11],
    "health": [8] * 12,
}
SIZE = {"micro": (0.6, 1, (2_000, 9_000)), "small": (0.3, 2, (6_000, 25_000)), "medium": (0.1, 4, (15_000, 60_000))}


def typo(r, s):
    """One slip of the pen: a swapped, dropped or doubled letter."""
    i = r.randrange(1, max(2, len(s) - 2))
    if not (s[i].isalpha() and s[i - 1].isalpha()):
        return s
    k = r.randrange(3)
    return [s[:i - 1] + s[i] + s[i - 1] + s[i + 1:], s[:i] + s[i + 1:], s[:i] + s[i] + s[i:]][k]


def noisy(r, s):
    """How a name really arrives in a register: mostly clean, sometimes misspelt, shouted or abbreviated."""
    x = r.random()
    if x < 0.06:
        return typo(r, s)
    if x < 0.09:
        return s.upper()
    if x < 0.11:
        return s.replace("Trading", "Trdg").replace("Construction", "Constr.").replace("Engineering", "Eng.")
    return s


def as_written(r, name, source):
    """How another source system writes a firm's name: customs officers type it from the entry form, banks keep
    their own upper-case, cut-off copy. Most records match the register; some do not."""
    x = r.random()
    if source == "customs":
        if x < 0.12:
            return typo(r, name).upper()
        if x < 0.24:
            return f"{name.upper()} (PTY)"
        if x < 0.32:
            return typo(r, name)
        return name
    if x < 0.45:
        return name.upper()
    if x < 0.55:
        return name.upper()[:16].rstrip()
    if x < 0.65:
        return typo(r, name).upper()
    return name


def spellings(w, seed):
    """Give each customs entry the importer's name as customs wrote it (importerName) and each bank account its
    holder's name as the bank keeps it (holderName). Customs entries quote the importer's tax number (the
    IMPORTED_BY link); bank records carry no tax number and match only through the account the bank's register
    gives the holder. Shared accounts get no holder name (the bank's copy names one holder; we cannot say which).
    Own random streams per firm, so the world's main stream, ids and checks are unchanged."""
    names = {t["id"]: t["label"] for k in ("Taxpayer", "ForeignParty", "Person") for t in w.nodes[k]}
    importer = {l[2]: l[4] for l in w.links if l[0] == "IMPORTED_BY"}
    holders = {}
    for l in w.links:
        if l[0] == "HOLDS":
            holders.setdefault(l[4], []).append(l[2])
    usual = {}
    for d in w.nodes["Declaration"]:
        tin = importer[d["id"]]
        if tin not in usual:
            usual[tin] = as_written(random.Random(f"customs:{seed}:{tin}"), names[tin], "customs")
        rr = random.Random(f"customs:{seed}:{d['id']}")
        d["importerName"] = typo(rr, names[tin]).upper() if rr.random() < 0.08 else usual[tin]
    for b in w.nodes["BankAccount"]:
        hs = holders.get(b["id"], [])
        if len(hs) == 1:
            b["holderName"] = as_written(random.Random(f"bank:{seed}:{b['id']}"), names[hs[0]], "bank")


def grow(w, extra):
    """Add `extra` ordinary firms after the planted ones. Uses the world's own random stream, after everything else,
    so the first 68 firms (and the nine planted cases) are the same as in the small demo for the same seed."""
    r = w.r
    st = w.stats = {"firms added": 0, "names misspelt or abbreviated": 0, "directors sharing a name": 0}
    used = {t["label"] for t in w.nodes["Taxpayer"]}
    lasts = {**SECTOR, **MORE_LAST}

    def firm_name():
        while True:
            last = r.choice(list(lasts))
            clean = f"{r.choice(FIRST + MORE_FIRST)} {r.choice(MID)}{last}{r.choice(SUFFIX)}"
            label = noisy(r, clean)
            if label not in used:
                used.add(label)
                w.clean_names[label] = clean
                st["names misspelt or abbreviated"] += label != clean
                return label, lasts[last]

    pnames = []

    def person_name():
        # About 3 in 100 directors share a name with someone else on the register: namesakes, not the same person.
        if pnames and r.random() < 0.03:
            st["directors sharing a name"] += 1
            return r.choice(pnames)
        n = noisy(r, f"{r.choice(GIVEN + [p.split()[0] for p in PEOPLE])} {r.choice(FAMILY)}")
        pnames.append(n)
        return n

    def new_person():
        pid = w.nid("P", "NV-P")
        w.nodes["Person"].append({"id": pid, "label": person_name()})
        return pid

    addrs = set(w.addresses.values())

    def new_address():
        while True:
            a = f"{r.randint(1, 400)} {r.choice(STREETS + MORE_STREETS)}, {r.choice(TOWNS)}"
            if a not in addrs:
                addrs.add(a)
                return a

    def when(sector, lo=0, hi=364):
        """A day in the window, weighted by the sector's season."""
        while True:
            m = r.choices(range(12), weights=SEASON.get(sector, [8] * 12))[0]
            d = w.start + dt.timedelta(days=sum(_MONTH_DAYS[:m]) + r.randrange(_MONTH_DAYS[m]))
            if lo <= (d - w.start).days <= hi:
                return d

    # more clearing agents and foreign suppliers; the planted cases' foreign parties are never used here
    agents = [w.agent(n) for n in MORE_AGENTS] + [a["id"] for a in w.nodes["ClearingAgent"][:4]]
    fnames = r.sample([f"{a} {b}{c}" for a in F_FIRST for b in F_LAST for c in F_SUFFIX], 60)
    foreign = []
    for name in fnames:
        fid = "FP-" + "".join(c for c in name.lower() if c.isalnum())
        country = r.choice(["XA", "XB", "XC"])
        w.nodes["ForeignParty"].append({"id": fid, "label": name, "country": country})
        foreign.append({"id": fid, "acc": w.account("ForeignParty", fid, country=country), "label": name})
    suppliers, providers, buyers, owners = foreign[:30], foreign[30:40], foreign[40:50], foreign[50:]
    price = {}                                   # (supplier, hs) -> list price per unit
    big_agents = {}                              # (supplier, hs) -> agents already used by a big importer

    firms = []
    # 4 in 100 firms go quiet during the year: half owe tax; of the others, half have a director who opens a new
    # firm. Those new firms count towards `extra`, so the world has exactly the firms asked for.
    n_quiet = round(extra * 0.04)
    n_new = (n_quiet - n_quiet // 2) // 2
    for _ in range(extra - n_new):
        label, sector = firm_name()
        size = r.choices(list(SIZE), weights=[v[0] for v in SIZE.values()])[0]
        tin = w.nid("T", "NV-T")
        reg = dt.date(r.randint(1998, 2024), r.randint(1, 12), r.randint(1, 28))
        w.nodes["Taxpayer"].append({"id": tin, "label": label, "sector": sector, "status": "active",
                                    "regDate": reg.isoformat()})
        x = r.random()
        addr = OFFICE_PARK if x < 0.05 else AGENT_OFFICE if x < 0.07 else new_address()
        w.link("LOCATED_AT", "Taxpayer", tin, "Address", w.address(addr, w.known(addr)), sourcePk=f"taxpayer-register:{tin}")
        accs = [w.account("Taxpayer", tin) for _ in range(2 if size == "medium" else 1)]
        f = {"tin": tin, "name": label, "acc": accs[0], "accs": accs, "reg": reg, "sector": sector, "size": size,
             "related": [], "payees": {}, "last": 202512}
        for _ in range(r.choice([1, 1, 2]) if size != "micro" else 1):
            w.role("Person", new_person(), f)
        firms.append(f)

    # groups: one owner over two or three firms that trade a lot with each other and declare each other related
    pool = [f for f in firms if f["size"] != "micro"]
    r.shuffle(pool)
    groups = []
    for i in range(0, int(len(pool) * 0.25) // 3 * 3, 3):
        g = pool[i:i + r.choice([2, 3])]
        owner = new_person()
        for f in g:
            w.role("Person", owner, f, kind="OWNS", pct=r.choice([51, 60, 100]))
            f["related"] += [("Taxpayer", o["tin"]) for o in g if o is not f]
        groups.append(g)
        st["firms in declared groups (trade over the floor)"] = st.get("firms in declared groups (trade over the floor)", 0) + len(g)
        for _ in range(r.randint(6, 14)):            # intra-group trade, well over the floor in a year
            a, b = r.sample(g, 2)
            w.pay(r.choice(a["accs"]), r.choice(b["accs"]), r.uniform(15_000, 45_000), when(a["sector"]),
                  remit="Group recharge")

    # regular domestic suppliers, paid through the year in the buyer's season; each payment under the floor
    for f in firms:
        _, n_sup, (lo, hi) = SIZE[f["size"]]
        for s in r.sample(firms, n_sup + 1):
            if s is f:
                continue
            for _ in range(r.randint(2, 4 * n_sup + 2)):
                w.pay(r.choice(f["accs"]), r.choice(s["accs"]), r.uniform(lo, hi), when(f["sector"]),
                      remit=f"Invoice {r.randint(10000, 99999)}")

    # importers: declarations through an agent, paid at about the customs value quoting the invoice number
    hs_all = HS + ["0901.21", "2523.29", "8429.52", "9403.60", "3808.91", "8703.23"]
    for f in [x for x in firms if r.random() < 0.3]:
        big = f["size"] == "medium" and r.random() < 0.6
        for _ in range(r.randint(1, 2)):
            while True:
                sup, hs = r.choice(suppliers), r.choice(hs_all)
                free = [a for a in agents if a not in big_agents.get((sup["id"], hs), ())]
                if free:
                    break
            price.setdefault((sup["id"], hs), r.uniform(40, 400))
            if big:                              # one big buyer of these goods from this supplier per agent
                agent = r.choice(free)
                big_agents.setdefault((sup["id"], hs), set()).add(agent)
            else:
                agent = r.choice(agents)
            for _ in range(r.randint(2, 5) if big else r.randint(1, 3)):
                # a small importer's line stays under the floor for the year (at most 3 x 25,750)
                units = r.randint(400, 1200) if big else max(1, int(r.uniform(2_000, 25_000) / price[(sup["id"], hs)]))
                cv = units * price[(sup["id"], hs)] * r.uniform(0.97, 1.03)
                d0 = when(f["sector"], 10, 330)
                num = f"{sup['id'][3:6].upper()}-{r.randint(100000, 999999)}"
                w.declare(f, sup, agent, hs, units, cv, d0, invoice=num)
                w.pay(f["acc"], sup["acc"], cv * r.uniform(1.0, 1.06), d0 + dt.timedelta(days=r.randint(3, 30)),
                      remit=f"INV {num}")

    # foreign-owned firms: the owner is declared; some buy their goods from the owner, some pay it a fee
    for f in [x for x in firms if r.random() < 0.04]:
        st["foreign-owned firms, owner declared"] = st.get("foreign-owned firms, owner declared", 0) + 1
        o = r.choice(owners)
        w.role("ForeignParty", o["id"], f, kind="OWNS", pct=r.choice([40, 51, 75, 100]))
        f["related"].append(("ForeignParty", o["id"]))
        if r.random() < 0.5:
            for _ in range(3):
                units = r.randint(300, 900)
                d0 = when(f["sector"], 10, 330)
                w.declare(f, o, r.choice(agents), r.choice(hs_all), units, units * r.uniform(150, 300), d0)
        else:
            fee = 0
            for _ in range(4):
                a = r.uniform(30_000, 70_000)
                fee += a
                w.pay(f["acc"], o["acc"], a, when(f["sector"]), remit="Management fee")
            f["payees"][o["id"]] = fee

    # foreign services (software, royalties): reported as payees on the withholding return, under the floor each
    for f in [x for x in firms if r.random() < 0.12]:
        p = r.choice(providers)
        total = 0
        for _ in range(r.randint(1, 4)):
            a = r.uniform(3_000, 20_000)
            total += a
            w.pay(f["acc"], p["acc"], a, when(f["sector"]), remit=r.choice(SERVICE))
        f["payees"][p["id"]] = f["payees"].get(p["id"], 0) + total

    # exporters (not importers): paid from abroad, sometimes over the floor, money stays home
    importers = {l[4] for l in w.links if l[0] == "IMPORTED_BY"}
    for f in [x for x in firms if x["tin"] not in importers and r.random() < 0.08]:
        b = r.choice(buyers)
        for _ in range(r.randint(2, 6)):
            w.pay(b["acc"], f["acc"], r.uniform(20_000, 160_000), when(f["sector"]), remit="Export proceeds")

    # some firms went quiet during the year; some owe tax. A few owners start again, but only after settling up.
    quiet = r.sample([f for f in firms if not f["related"]], n_quiet)
    for f in quiet:
        f["last"] = 202500 + r.randint(3, 10)
    for f in firms:
        w.returns(f, last_period=f["last"], discloses=f["related"], payees=[(k, round(v, 2)) for k, v in f["payees"].items()])
    for i, f in enumerate(quiet):
        f_owes = i < n_quiet // 2
        w.ledger(f, "CIT", 202412, assessed=r.randint(60, 300) * 1000, unpaid=r.randint(100, 250) * 1000 if f_owes else 0)
        if not f_owes and i < n_quiet // 2 + n_new:   # paid up, closed, and the director opened a new firm
            label, sector = firm_name()
            tin = w.nid("T", "NV-T")
            reg = min(dt.date(2025, f["last"] % 100, 1) + dt.timedelta(days=r.randint(60, 120)), dt.date(2025, 11, 28))
            w.nodes["Taxpayer"].append({"id": tin, "label": label, "sector": sector, "status": "active",
                                        "regDate": reg.isoformat()})
            w.link("LOCATED_AT", "Taxpayer", tin, "Address", w.address(new_address()), sourcePk=f"taxpayer-register:{tin}")
            nf = {"tin": tin, "name": label, "acc": w.account("Taxpayer", tin), "reg": reg}
            director = next(l[2] for l in w.links if l[0] == "DIRECTS" and l[4] == f["tin"])
            w.role("Person", director, nf, since=reg)
            w.returns(nf, first_period=reg.year * 100 + reg.month)
    for f in quiet:
        for t in w.nodes["Taxpayer"]:
            if t["id"] == f["tin"]:
                t["status"] = "dormant"
    importers = {l[4] for l in w.links if l[0] == "IMPORTED_BY"}
    tins = {f["tin"] for f in firms}
    st["firms added"] = len(tins) + n_new
    st["importers"] = len(importers & tins)
    st["firms at a known shared address"] = sum(1 for l in w.links if l[0] == "LOCATED_AT" and l[2] in tins
                                                and w.known(w.addresses[l[4]]))
    st["firms gone quiet, tax unpaid"] = n_quiet // 2
    st["new firms by a director of a firm that closed paid up"] = n_new
    st["payments"] = len(w.nodes["Payment"])


_MONTH_DAYS = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]


def write(w, out, timings=None):
    """Write the world into a Relate store at `out`. `timings`, if given, gets the seconds spent loading the
    records ('load') and working out the derived links ('derive')."""
    out = pathlib.Path(out)
    if out.exists():
        shutil.rmtree(out) if out.is_dir() else out.unlink()
    db = relate.connect(str(out))
    write_into(db, w, timings)
    return db


def name_keys(name):
    """Keys that let the graph find two names one slip of the pen apart: a letter dropped, doubled or added, or two
    neighbouring letters swapped, inside a name part of five letters or more (case, dots and spaces ignored).
    'text|-1|' is the cleaned name, 'text|i|c' the name with letter c at place i dropped. Two names are one slip
    apart when they share a text and one of them is whole (a letter dropped or added), or they dropped neighbouring
    places holding the same letter (two letters swapped). A changed letter does not count, nor any slip in a short
    part: in short given names it makes another real name (Tara, Dara; Jon, Joy), a different person. The first key
    is the whole name: identical names on two register records are different people to the register, never linked."""
    s = " ".join("".join(c for c in name.lower() if c.isalpha() or c == " ").split())
    long_part = []
    for word in s.split(" "):
        long_part += [len(word) >= 5] * len(word) + [False]
    return [f"{s}|-1|"] + sorted({f"{s[:i] + s[i + 1:]}|{i}|{s[i]}" for i in range(len(s)) if long_part[i]})


def write_into(db, w, timings=None):
    """Load the world into an empty graph through `db.execute(query, params)`: a Relate store, or the office's
    graph server over Bolt (tracelink/office.py). The same Cypher runs on both."""
    t0 = time.perf_counter()
    for p in w.nodes["Person"]:
        p["nameKeys"] = name_keys(p["label"])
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
    t1 = time.perf_counter()
    for q in DERIVE.values():
        db.execute(q)
    if timings is not None:
        timings.update(load=t1 - t0, derive=time.perf_counter() - t1)
    if getattr(w, "matches", None):
        write_matches(db, w.matches)
    db.execute(NAME_INDEX)
    db.execute("CREATE (:GraphMeta {synthetic: true, country: 'Norvale', currency: $cur, windowFrom: date($f), "
               "windowTo: date($t), floor: $floor, seed: $seed, firms: $firms, registers: $reg})",
               {"cur": CUR, "f": w.start.isoformat(), "t": w.end.isoformat(), "floor": FLOOR, "seed": w.seed,
                "firms": getattr(w, "firms_arg", BASE_FIRMS), "reg": bool(getattr(w, "registers", False))})


def write_matches(db, m):
    """The linkage stage's scored pairs (world/linkage.py) as MAY_BE_SAME links between the two register records,
    each with its match weight, Splink's probability, the prior and what each field added or took away (three
    lists in the same order), and one LinkageRun node with the frozen settings. Records are never merged or
    changed; the cutoff is a suggestion line, not a decision."""
    db.execute("CREATE (:LinkageRun {settings: $s, cutoff: $c, floor: $f, seed: $seed, method: 'Splink 5 (EM, no labels)', "
               "personRecords: $np, taxpayerRecords: $nt, abroadRecords: $na, pairs: $n, entities: $ne, entitiesOfMany: $nm})",
               {"s": m["settings"], "c": m["cutoff"], "f": m["floor"], "seed": m["seed"], "n": len(m["pairs"]),
                "ne": len(m.get("entities") or []), "nm": sum(e["size"] > 1 for e in m.get("entities") or []),
                "np": m["records"]["Person"], "nt": m["records"]["Taxpayer"], "na": m["records"]["ForeignParty"]})
    rows = {}
    for x in m["pairs"]:
        la = x["kind"]
        lb = "BankAccount" if x["bSource"] == "bank" else la
        la = "BankAccount" if x["aSource"] == "bank" else la
        rows.setdefault((la, lb), []).append({
            "a": x["a"], "b": x["b"], "p": {
                "status": "suggested", "method": "record linkage", "settings": m["settings"],
                "weight": x["weight"], "probability": x["probability"], "prior": x["prior"],
                "aboveCutoff": x["weight"] >= m["cutoff"], "aWritten": x["aWritten"], "bWritten": x["bWritten"],
                "fields": [f["field"] for f in x["fields"]], "levels": [f["level"] for f in x["fields"]],
                "fieldWeights": [f["weight"] for f in x["fields"]], "evidenceIds": [x["a"], x["b"]]}})
    for (la, lb), rs in rows.items():
        db.execute(f"UNWIND $rows AS r MATCH (a:{la} {{id: r.a}}), (b:{lb} {{id: r.b}}) "
                   f"CREATE (a)-[x:MAY_BE_SAME]->(b) SET x = r.p", {"rows": rs})
    write_entities(db, m)


def write_entities(db, m):
    """The entity layer over the matches: one (:Entity) per group of register entries the matches join at or above
    the cutoff, and one per entry left alone, each with RESOLVES links to its entries. The entries stay as they
    are; the entity is a reading of them that the officer can overrule (a rejection cuts the match, NOT_SAME)."""
    ents = m.get("entities") or []
    db.execute("UNWIND $rows AS r CREATE (e:Entity) SET e = r",
               {"rows": [{"id": e["id"], "label": e.get("written") or e["id"], "kind": e["kind"], "size": e["size"],
                          "settings": m["settings"],
                          "cutoff": m["cutoff"], "recordIds": [x["id"] for x in e["records"]]} for e in ents]})
    by_label = {}
    for e in ents:
        for x in e["records"]:
            p = {"status": "resolved", "method": "record linkage", "settings": m["settings"]}
            if x["weight"] is not None:
                p["weight"] = x["weight"]
            by_label.setdefault(x["label"], []).append({"e": e["id"], "r": x["id"], "p": p})
    for label, rs in sorted(by_label.items()):
        db.execute(f"UNWIND $rows AS r MATCH (e:Entity {{id: r.e}}), (x:{label} {{id: r.r}}) "
                   f"CREATE (e)-[l:RESOLVES]->(x) SET l = r.p", {"rows": rs})


# One full-text index over every copy of a name: the register's, customs' and the banks' (tracelink/names.py).
NAME_INDEX = ("CREATE FULLTEXT INDEX names IF NOT EXISTS "
              "FOR (n:Taxpayer|Person|ForeignParty|ClearingAgent|Declaration|BankAccount) "
              "ON EACH [n.label, n.importerName, n.holderName]")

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
    # Two register entries for people whose names are one slip of the pen apart: the same person entered twice, or
    # namesakes. Never shown as 'same director'; R4 reads it and says 'perhaps'.
    "SAME_NAME": """
        MATCH (p:Person) UNWIND p.nameKeys AS k WITH p, split(k, '|') AS kk
        WITH kk[0] AS t, collect({p: p, i: toInteger(kk[1]), c: kk[2]}) AS ps WHERE size(ps) > 1
        UNWIND ps AS a UNWIND ps AS b
        WITH a, b WHERE a.p.id < b.p.id AND a.p.nameKeys[0] <> b.p.nameKeys[0]
                    AND (a.i = -1 OR b.i = -1 OR (abs(a.i - b.i) = 1 AND a.c = b.c))
        WITH DISTINCT a.p AS a, b.p AS b
        CREATE (a)-[:SAME_NAME {status: 'derived', evidenceIds: [a.id, b.id]}]->(b)""",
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
    ap.add_argument("--firms", type=int, default=BASE_FIRMS,
                    help=f"firms in all (default {BASE_FIRMS}, the demo); more adds an ordinary economy around the planted cases")
    ap.add_argument("--registers", action="store_true",
                    help="add the mess real registers have (world/registers.py): people entered twice, namesakes ...")
    ap.add_argument("--linkage", action="store_true",
                    help="with --registers: score every register entry with Splink (world/linkage.py; pip install -r requirements-build.txt)")
    ap.add_argument("--out", default="data/demo.rl")
    ap.add_argument("--planted", default=None, help="where to write planted.json (default: next to --out)")
    ap.add_argument("--no-model", action="store_true",
                    help="do not store Tracelink's model in the file (by default Relate's db.ontology carries it, "
                         "tracelink/ontology.py)")
    a = ap.parse_args(argv)
    w = build(a.seed, a.firms, registers=a.registers or a.linkage, linkage=a.linkage)
    tm = {}
    db = write(w, a.out, tm)
    planted = pathlib.Path(a.planted or pathlib.Path(a.out).with_name("planted.json"))
    planted.write_text(json.dumps({"seed": a.seed, "planted": w.planted, "linkage": w.linkage}, indent=1))
    if a.linkage:      # the matches as built, so tracelink/load_office.py can rebuild this world without Splink
        planted.with_name("linkage.json").write_text(json.dumps({**w.matches, "firms": a.firms}, indent=1) + "\n")
    n = list(db.execute("MATCH (n) RETURN count(n) AS n"))[0]["n"]
    m = list(db.execute("MATCH ()-[r]->() RETURN count(r) AS n"))[0]["n"]
    print(f"Norvale world, seed {a.seed}: {len(w.nodes['Taxpayer'])} firms, {n} nodes, {m} links, "
          f"{len(w.planted)} planted -> {a.out}  (load {tm['load']:.1f} s, derive {tm['derive']:.1f} s)")
    db.close()
    if not a.no_model:     # the model in the file: Relate refuses a write that breaks a type (a store that doesn't fit fails)
        import sys
        sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
        from tracelink import ontology
        row = ontology.apply(a.out)
        print(f"model {ontology.written()['version']} applied: {row.get('constraintsCreated')} constraints")


if __name__ == "__main__":
    main()
