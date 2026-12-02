"""Plant ten families of arrangements (each twice as a scheme, twice as a lawful lookalike) into a built World.

    w = build(seed, 2000); key = plant(w, seed)

Everything here draws from its own random stream (never w.r). Plant firms are new taxpayers made in the same style as
grow() makes them, with ordinary returns, ledger entries and background trade with the existing economy; only the
arrangement itself differs. The answer key lists the local taxpayers in each plant.
"""

import datetime as dt
import random
from collections import Counter

from world.generate import (AGENT_OFFICE, F_FIRST, F_SUFFIX, FAMILY, FIRST, GIVEN, MID, MORE_FIRST, MORE_LAST,
                            MORE_STREETS, OFFICE_PARK, PEOPLE, SEASON, SECTOR, SERVICE, SIZE, STREETS, SUFFIX, TOWNS,
                            _MONTH_DAYS, noisy, spellings, typo, HS)

LASTS = {**SECTOR, **MORE_LAST}
HS_ALL = HS + ["0901.21", "2523.29", "8429.52", "9403.60", "3808.91", "8703.23"]
F_KIND = {"supply": ["Trading", "Supply", "Industries", "Components", "Machinery", "Foods", "Chemicals", "Textiles"],
          "service": ["Software", "Consulting"], "owner": ["Industries", "Trading", "Supply", "Machinery"],
          "freight": ["Supply", "Trading"], "any": ["Trading", "Supply", "Industries", "Components", "Machinery",
                                                    "Foods", "Chemicals", "Textiles", "Software", "Consulting"]}
F_EXTRA_FIRST = ["Ashcombe", "Brightwater", "Carrow", "Denholm", "Elstree", "Farleigh", "Glenmore", "Halstead",
                 "Ivers", "Kingsley", "Langford", "Millbank", "Newbury", "Orwell", "Pemberton", "Quenby", "Rothwell",
                 "Selby", "Tilbury", "Westcott", "Alvarez", "Bertrand", "Castell", "Delacroix", "Eriksen", "Ferrante"]


class Planter:
    def __init__(self, w, seed):
        self.w = w
        self.r = random.Random(f"blind-a:{seed}")
        self.used = {t["label"] for t in w.nodes["Taxpayer"]}
        self.fids = {f["id"] for f in w.nodes["ForeignParty"]}
        self.addrs = set(w.addresses.values())
        self.pnames = [p["label"] for p in w.nodes["Person"]]
        holds = {}
        for l in w.links:
            if l[0] == "HOLDS" and l[1] == "Taxpayer":
                holds.setdefault(l[2], []).append(l[4])
        active = {t["id"] for t in w.nodes["Taxpayer"] if t["status"] == "active"}
        self.others = sorted((tin, accs) for tin, accs in holds.items() if tin in active)
        self.agents = [a["id"] for a in w.nodes["ClearingAgent"]]
        self.firms = []
        self.key = []

    # ---------------------------------------------------------------- basic records, made as grow() makes them
    def day(self, lo=0, hi=364):
        return self.w.start + dt.timedelta(days=self.r.randint(max(0, lo), min(364, hi)))

    def when(self, sector, lo=0, hi=364):
        lo, hi = max(0, lo), min(364, hi)
        for _ in range(200):
            m = self.r.choices(range(12), weights=SEASON.get(sector, [8] * 12))[0]
            d = self.w.start + dt.timedelta(days=sum(_MONTH_DAYS[:m]) + self.r.randrange(_MONTH_DAYS[m]))
            if lo <= (d - self.w.start).days <= hi:
                return d
        return self.day(lo, hi)

    def clamp(self, d):
        return min(max(d, self.w.start), self.w.end)

    def name(self, sector=None):
        r = self.r
        lasts = [k for k, v in LASTS.items() if sector is None or v == sector] or list(LASTS)
        while True:
            last = r.choice(lasts)
            clean = f"{r.choice(FIRST + MORE_FIRST)} {r.choice(MID)}{last}{r.choice(SUFFIX)}"
            label = noisy(r, clean)
            if label not in self.used:
                self.used.add(label)
                self.w.clean_names[label] = clean
                return label, LASTS[last]

    def person(self, label=None):
        r = self.r
        if label is None:
            if self.pnames and r.random() < 0.03:
                label = r.choice(self.pnames)
            else:
                label = noisy(r, f"{r.choice(GIVEN + [p.split()[0] for p in PEOPLE])} {r.choice(FAMILY)}")
            self.pnames.append(label)
        pid = self.w.nid("P", "NV-P")
        self.w.nodes["Person"].append({"id": pid, "label": label})
        return pid

    def plabel(self, pid):
        return next(p["label"] for p in reversed(self.w.nodes["Person"]) if p["id"] == pid)

    def address(self):
        r = self.r
        while True:
            a = f"{r.randint(1, 400)} {r.choice(STREETS + MORE_STREETS)}, {r.choice(TOWNS)}"
            if a not in self.addrs:
                self.addrs.add(a)
                return a

    def fparty(self, kind="any", country=None):
        r = self.r
        while True:
            name = f"{r.choice(F_FIRST + F_EXTRA_FIRST)} {r.choice(F_KIND[kind])}{r.choice(F_SUFFIX)}"
            fid = "FP-" + "".join(c for c in name.lower() if c.isalnum())
            if fid not in self.fids:
                break
        self.fids.add(fid)
        country = country or r.choice(["XA", "XB", "XC"])
        self.w.nodes["ForeignParty"].append({"id": fid, "label": name, "country": country})
        return {"id": fid, "acc": self.w.account("ForeignParty", fid, country=country), "label": name,
                "country": country}

    def firm(self, sector=None, size=None, reg=None, addr=None, directors=None, extra_dirs=True, label=None):
        r, w = self.r, self.w
        size = size or r.choices(list(SIZE), weights=[v[0] for v in SIZE.values()])[0]
        if label is None:
            label, sector = self.name(sector)
        sector = sector or r.choice(sorted(set(LASTS.values())))
        reg = reg or dt.date(r.randint(1998, 2024), r.randint(1, 12), r.randint(1, 28))
        tin = w.nid("T", "NV-T")
        w.nodes["Taxpayer"].append({"id": tin, "label": label, "sector": sector, "status": "active",
                                    "regDate": reg.isoformat()})
        if addr is None:
            x = r.random()
            addr = OFFICE_PARK if x < 0.03 else self.address()
        w.link("LOCATED_AT", "Taxpayer", tin, "Address", w.address(addr, w.known(addr)),
               sourcePk=f"taxpayer-register:{tin}")
        accs = [w.account("Taxpayer", tin) for _ in range(2 if size == "medium" else 1)]
        f = {"tin": tin, "name": label, "acc": accs[0], "accs": accs, "reg": reg, "sector": sector, "size": size,
             "related": [], "payees": {}, "last": 202512, "first": None, "owed": None, "addr": addr}
        dirs = list(directors or [])
        if not dirs or (extra_dirs and size != "micro" and r.random() < 0.3):
            dirs.append(self.person())
        for pid in dirs:
            w.role("Person", pid, f)
        f["dirs"] = dirs
        self.firms.append(f)
        return f

    def pay(self, frm, to, amount, when, remit=None):
        return self.w.pay(frm, to, amount, self.clamp(when), remit)

    def inv(self, seller_tin, buyer, amount, when, number=None):
        number = number or f"{self.r.choice(['INV', 'TI', 'F', 'SI'])}-{self.r.randint(1000, 99999)}"
        return self.w.invoice({"id": seller_tin}, buyer, amount, self.clamp(when), number)

    def invno(self):
        return f"Invoice {self.r.randint(10000, 99999)}"

    def background(self, f, k=1.0, lo_day=0, hi_day=364, sales=True):
        """Ordinary trade with existing firms: buys from a few suppliers, sells to a few customers."""
        r = self.r
        _, n_sup, (lo, hi) = SIZE[f["size"]]
        e_inv = r.random() < 0.3
        for tin, accs in r.sample(self.others, n_sup):
            for _ in range(max(1, round(r.randint(2, 4 * n_sup + 2) * k))):
                d = self.when(f["sector"], lo_day, hi_day)
                a = r.uniform(lo, hi)
                self.pay(r.choice(f["accs"]), r.choice(accs), a, d, remit=self.invno())
                if e_inv and r.random() < 0.5:
                    self.inv(tin, f, a, d - dt.timedelta(days=r.randint(5, 30)))
        if sales:
            for tin, accs in r.sample(self.others, r.randint(1, 2 + n_sup)):
                for _ in range(max(1, round(r.randint(1, 3 * n_sup + 1) * k))):
                    self.pay(r.choice(accs), r.choice(f["accs"]), r.uniform(lo, hi) * r.uniform(0.8, 1.5),
                             self.when(f["sector"], lo_day, hi_day), remit=self.invno())

    def finish(self):
        """Monthly VAT, yearly CIT (related parties disclosed or not), WHT with payees, ledger, as w.returns does."""
        w, r = self.w, self.r
        for f in self.firms:
            last, first = f["last"], f["first"]
            y = last // 100
            for m in range(1, last % 100 + 1):
                p = y * 100 + m
                if first and p < first:
                    continue
                w.ret(f, "VAT", p)
            if last % 100 == 12:
                w.ret(f, "CIT", last, discloses=f["related"])
            if f["payees"]:
                w.ret(f, "WHT", last, payees=[(k, round(v, 2)) for k, v in f["payees"].items()])
            w.ledger(f, "VAT", last, assessed=r.randint(20, 90) * 1000, unpaid=0)
            if f["owed"] is not None:
                assessed, unpaid = f["owed"]
                w.ledger(f, "CIT", 202412, assessed=assessed, unpaid=unpaid)
            if last < 202512:
                for t in w.nodes["Taxpayer"]:
                    if t["id"] == f["tin"]:
                        t["status"] = "dormant"

    def record(self, fam, role, members, note):
        n = sum(1 for k in self.key if k["family"] == fam and k["role"] == role) + 1
        self.key.append({"id": f"{fam}-{role}-{n}", "family": fam, "role": role,
                         "members": [m["tin"] for m in members], "note": note})

    def variants(self, opts, n=2):
        o = list(opts)
        self.r.shuffle(o)
        return [o[i % len(o)] for i in range(n)]

    @staticmethod
    def relate(firms):
        for f in firms:
            f["related"] += [("Taxpayer", o["tin"]) for o in firms if o is not f]

    # ---------------------------------------------------------------- F1 foreign owner, undeclared
    def f1(self, scheme, variant):
        r = self.r
        owner = self.fparty("owner")
        n = 2 if variant == "two" else 1
        firms = [self.firm(size=r.choice(["small", "medium", "medium"])) for _ in range(n)]
        pct = r.choice([20, 25, 30, 40, 49, 51, 60, 75, 100])
        mode = r.choice(["goods", "services", "both"]) if variant != "services" else "services"
        for f in firms:
            since = f["reg"] if r.random() < 0.6 else dt.date(r.randint(max(f["reg"].year, 2015), 2024),
                                                               r.randint(1, 12), r.randint(1, 28))
            self.w.role("ForeignParty", owner["id"], f, kind="OWNS", pct=pct, since=max(since, f["reg"]))
            self.background(f)
            if mode in ("goods", "both"):
                hs = r.choice(HS_ALL)
                p0 = r.uniform(40, 400)
                markup = r.uniform(1.15, 1.6) if scheme and r.random() < 0.7 else r.uniform(0.95, 1.08)
                agent = r.choice(self.agents)
                for _ in range(r.randint(3, 8)):
                    units = r.randint(200, 1100)
                    cv = units * p0 * markup
                    d0 = self.when(f["sector"], 10, 330)
                    num = f"{owner['id'][3:6].upper()}-{r.randint(100000, 999999)}"
                    self.w.declare(f, owner, agent, hs, units, cv, d0, invoice=num)
                    self.pay(f["acc"], owner["acc"], cv * r.uniform(1.0, 1.04), d0 + dt.timedelta(days=r.randint(5, 45)),
                             remit=f"INV {num}")
            if mode in ("services", "both"):
                fee = 0
                label = r.choice(["Management fee", "Royalty", "Technical services", "Software licence"])
                for q in range(r.choice([2, 4, 4, 12])):
                    a = r.uniform(25_000, 90_000) * (1.4 if scheme else 1.0)
                    fee += a
                    self.pay(f["acc"], owner["acc"], a, self.day(20 + q * 25, 364), remit=label)
                if not scheme or r.random() < 0.75:
                    f["payees"][owner["id"]] = fee
            if not scheme:
                f["related"].append(("ForeignParty", owner["id"]))
        if n == 2 and not scheme:
            self.relate(firms)
        how = {"goods": "sells it goods", "services": "charges it fees", "both": "sells it goods and charges fees"}[mode]
        self.record("F1", "scheme" if scheme else "lookalike", firms,
                    f"{owner['label']} owns {pct}% of {'both firms' if n == 2 else 'the firm'} and {how}; "
                    + ("the CIT return names no related party." if scheme else "the owner is declared as related on the CIT return."))

    # ---------------------------------------------------------------- F2 common control
    def f2(self, scheme, variant):
        r = self.r
        n = 3 if r.random() < 0.3 else 2
        boss = self.person()
        firms = []
        for i in range(n):
            if variant == "alias" and i > 0:
                pid = self.person(typo(r, self.plabel(boss)) if r.random() < 0.7 else self.plabel(boss).upper())
            else:
                pid = boss
            f = self.firm(size=r.choice(["small", "medium", "micro"]), directors=[self.person()] if r.random() < 0.5 else None)
            kind = r.choice(["DIRECTS", "OWNS"]) if i else "DIRECTS"
            self.w.role("Person", pid, f, kind=kind, pct=r.choice([50, 60, 100]) if kind == "OWNS" else None)
            self.background(f)
            firms.append(f)
        trade = not (not scheme and variant == "notrade")
        if trade:
            lo, hi = SIZE[firms[0]["size"]][2]
            for _ in range(r.randint(6, 16)):
                a, b = r.sample(firms, 2) if r.random() < 0.3 else (firms[0], firms[1])
                amt = r.uniform(lo, hi) * r.uniform(1.0, 3.0)
                d = self.when(a["sector"])
                self.pay(r.choice(a["accs"]), r.choice(b["accs"]), amt, d, remit=self.invno())
                if r.random() < 0.25:
                    self.inv(b["tin"], a, amt, d - dt.timedelta(days=r.randint(3, 20)))
        if not scheme and variant != "notrade":
            self.relate(firms)
        if scheme:
            note = ("one person directs or owns the firms (registered under slightly different spellings); they trade "
                    "with each other and declare no related party." if variant == "alias" else
                    "one person directs or owns the firms; they trade with each other and declare no related party.")
        elif variant == "notrade":
            note = "the firms share a director but never trade with each other."
        else:
            note = "one person directs or owns the firms; they trade with each other and declare each other as related."
        self.record("F2", "scheme" if scheme else "lookalike", firms, note)

    # ---------------------------------------------------------------- F3 fees to a related party abroad
    def f3(self, scheme, variant):
        r = self.r
        prov = self.fparty("service", country=r.choice(["XA", "XB", "XC"]))
        k = r.randint(2, 4)
        firms = [self.firm(size=r.choice(["small", "medium"])) for _ in range(k)]
        for f in firms:
            self.background(f)
        labels = r.sample(["Management fee", "Royalty", "Technical services", "Service charge", "Consulting",
                           "Software licence"], 2)
        owner = None
        if variant in ("stake", "declared"):
            pct = r.choice([10, 15, 20, 25, 35])
            for f in firms:
                self.w.role("ForeignParty", prov["id"], f, kind="OWNS", pct=pct)
        elif variant == "kickback":
            owner = self.person()
            for f in firms:
                self.w.role("Person", owner, f, kind="OWNS", pct=r.choice([60, 75, 100]))
            self.relate(firms)
        elif variant == "signatory":
            owner = self.person()
            for f in firms:
                self.w.role("Person", owner, f)
            self.relate(firms)
            self.w.link("HOLDS", "Person", owner, "BankAccount", prov["acc"], sourcePk=f"bank-registry:{prov['acc']}")
        normal = variant == "genuine"
        total_out = 0
        for f in firms:
            fee = 0
            for _ in range(r.randint(1, 4) if normal else r.randint(3, 6)):
                a = r.uniform(4_000, 24_000) if normal else r.uniform(30_000, 120_000)
                fee += a
                self.pay(r.choice(f["accs"]), prov["acc"], a, self.when(f["sector"], 15, 364), remit=r.choice(labels))
            total_out += fee
            f["payees"][prov["id"]] = fee
            if variant == "declared":
                f["related"].append(("ForeignParty", prov["id"]))
        if variant == "kickback":
            pacc = self.w.account("Person", owner)
            for _ in range(r.randint(2, 4)):
                self.pay(prov["acc"], pacc, total_out * r.uniform(0.15, 0.3), self.day(120, 364),
                         remit=r.choice(["Loan", "Consultancy", None, "Transfer"]))
        notes = {
            "stake": f"{prov['label']} holds a registered stake in each payer and takes large fees, reported only as an ordinary WHT payee.",
            "kickback": f"commonly owned firms pay large fees to {prov['label']}, which sends part of the money back to their owner's account.",
            "signatory": f"commonly directed firms pay large fees to {prov['label']}, whose bank account their director also holds.",
            "genuine": f"unrelated firms pay {prov['label']}, a genuine foreign provider, ordinary fees reported on WHT.",
            "declared": f"{prov['label']} holds a stake in each payer, charges fees, and is declared as related on every CIT return.",
        }
        self.record("F3", "scheme" if scheme else "lookalike", firms, notes[variant])

    # ---------------------------------------------------------------- F4 shared premises or account
    def f4(self, scheme, variant):
        r = self.r
        k = r.randint(2, 3)
        if variant in ("same_addr", "both"):
            addrs = [self.address()] * k
        elif variant == "park":
            a = r.choice([OFFICE_PARK, OFFICE_PARK, AGENT_OFFICE])
            addrs = [a] * k
        elif variant == "building":
            base = f"{r.randint(1, 300)} {r.choice(MORE_STREETS)}, {r.choice(TOWNS)}"
            units = r.sample(range(1, 30), k)
            addrs = [f"Unit {u}, {base}" for u in units]
            self.addrs.update(addrs)
        else:
            addrs = [None] * k
        firms = [self.firm(addr=addrs[i], size=r.choice(["micro", "small", "small", "medium"])) for i in range(k)]
        for f in firms:
            self.background(f)
        shared = None
        if variant in ("same_acc", "both"):
            shared = self.w.account("Taxpayer", firms[0]["tin"])
            for f in firms[1:]:
                self.w.link("HOLDS", "Taxpayer", f["tin"], "BankAccount", shared, sourcePk=f"bank-registry:{shared}")
        if scheme:
            big = SIZE["medium"][2]
            for _ in range(r.randint(5, 14)):
                a, b = (firms[0], firms[1]) if r.random() < 0.7 else r.sample(firms, 2)
                amt = r.uniform(*big) * r.uniform(0.8, 2.5)
                frm = shared if shared and r.random() < 0.6 else r.choice(a["accs"])
                self.pay(frm, b["accs"][0], amt, self.when(a["sector"]), remit=self.invno())
        else:
            for _ in range(r.randint(2, 6)):
                a, b = r.sample(firms, 2)
                lo, hi = SIZE[a["size"]][2]
                self.pay(r.choice(a["accs"]), r.choice(b["accs"]), r.uniform(lo, hi) * r.uniform(0.3, 1.0),
                         self.when(a["sector"]), remit=self.invno())
        notes = {"same_addr": "unrelated-looking firms registered at the same address trade heavily with each other and declare nothing.",
                 "same_acc": "firms that share one bank account trade heavily with each other and declare nothing.",
                 "both": "firms at the same address sharing one bank account trade heavily with each other and declare nothing.",
                 "park": "firms registered at a known shared office park or agent's office trade with each other in the ordinary way.",
                 "building": "firms in separate units of one building trade with each other in the ordinary way."}
        self.record("F4", "scheme" if scheme else "lookalike", firms, notes[variant])

    # ---------------------------------------------------------------- F5 money going round
    def f5(self, scheme, variant):
        r = self.r
        k = r.randint(3, 5)
        firms = [self.firm(size=r.choice(["small", "medium"]), sector=r.choice(["retail", "manufacturing", "food", "transport"]))
                 for _ in range(k)]
        for f in firms:
            self.background(f, k=r.uniform(0.6, 1.2))
        e_inv = r.random() < 0.5
        via = self.fparty("supply") if variant == "abroad" else None
        cycles = r.randint(2, 6)
        for c in range(cycles):
            amt = r.uniform(60_000, 450_000)
            d = self.day(10 + c * (300 // cycles), 10 + (c + 1) * (300 // cycles) - 30)
            order = firms if scheme else firms[::-1]
            for i, a in enumerate(order):
                if scheme:
                    if i == len(order) - 1 and variant != "abroad":
                        b = order[0]
                    elif i == len(order) - 1:
                        b = None
                    else:
                        b = order[i + 1]
                    nxt = amt * r.uniform(0.975, 0.999)
                    gap = r.randint(0, 5)
                else:
                    if i == len(order) - 1:
                        break  # the top of the chain buys from outside and never pays back
                    b = order[i + 1]
                    nxt = amt * r.uniform(0.68, 0.88)
                    gap = r.randint(4, 30)
                d = d + dt.timedelta(days=gap)
                if b is None:
                    self.pay(a["accs"][0], via["acc"], amt, d, remit=self.invno())
                    d = d + dt.timedelta(days=r.randint(1, 6))
                    self.pay(via["acc"], order[0]["accs"][0], amt * r.uniform(0.98, 0.998), d,
                             remit=r.choice(["Export proceeds", "Payment", self.invno()]))
                else:
                    self.pay(a["accs"][0], b["accs"][0], amt, d, remit=self.invno())
                    if e_inv:
                        self.inv(b["tin"], a, amt, d - dt.timedelta(days=r.randint(1, 10)))
                amt = nxt
            if not scheme:
                top = order[-1]
                for tin, accs in r.sample(self.others, 2):
                    self.pay(top["accs"][0], accs[0], amt * r.uniform(0.3, 0.6), d + dt.timedelta(days=r.randint(5, 25)),
                             remit=self.invno())
                for tin, accs in r.sample(self.others, r.randint(2, 4)):
                    self.pay(accs[0], order[0]["accs"][0], amt / 0.75 ** k * r.uniform(0.2, 0.4),
                             d - dt.timedelta(days=r.randint(30, 60)), remit=self.invno())
        if scheme:
            note = (f"money passes round a ring of {k} local firms and back to the first, {cycles} times"
                    + (", one leg routed through a foreign party." if variant == "abroad" else "."))
        else:
            note = f"an ordinary supply chain of {k} firms: each pays its supplier and the money never comes back."
        self.record("F5", "scheme" if scheme else "lookalike", firms, note)

    # ---------------------------------------------------------------- F6 through a firm and out again
    def f6(self, scheme, variant):
        r = self.r
        if scheme:
            reg = dt.date(r.choice([2023, 2024, 2024, 2025]), r.randint(1, 12), r.randint(1, 28))
            reg = min(reg, dt.date(2025, 3, 1))
            firms = [self.firm(size=r.choice(["micro", "small"]), reg=reg,
                             sector=r.choice(["retail", "transport", "retail"]))]
            if variant == "two":
                firms.append(self.firm(size="micro", reg=reg + dt.timedelta(days=r.randint(5, 90)), sector="retail"))
            for f in firms:
                self.background(f, k=0.25, sales=r.random() < 0.5)
            ins = [self.fparty("any") for _ in range(r.randint(1, 3))]
            outs = [self.fparty("any") for _ in range(r.randint(1, 2))]
            for _ in range(r.randint(5, 14)):
                amt = r.uniform(80_000, 650_000)
                d = self.day(max(0, (reg - self.w.start).days + 10), 360)
                self.pay(r.choice(ins)["acc"], firms[0]["acc"], amt, d,
                         remit=r.choice(["Payment", "Trade settlement", "Consulting", "Services", None]))
                hop = firms[0]
                if len(firms) == 2:
                    d = d + dt.timedelta(days=r.randint(0, 1))
                    amt2 = amt * r.uniform(0.993, 0.999)
                    self.pay(firms[0]["acc"], firms[1]["acc"], amt2, d, remit=self.invno())
                    hop, amt = firms[1], amt2
                self.pay(hop["acc"], r.choice(outs)["acc"], amt * r.uniform(0.975, 0.997),
                         d + dt.timedelta(days=r.randint(0, 2)), remit=r.choice(["Payment", "Purchase", "Settlement", None]))
            note = ("money from abroad goes straight back out abroad within days through "
                    + ("two new local firms" if len(firms) == 2 else "a new local firm") + " that keeps almost nothing.")
        else:
            sector = {"forwarder": "transport", "travel": "hospitality", "buying": "retail"}[variant]
            f = self.firm(size=r.choice(["small", "medium"]), sector=sector)
            firms = [f]
            self.background(f, k=r.uniform(0.8, 1.4))
            if variant == "forwarder":
                custs = [self.fparty("supply") for _ in range(r.randint(3, 6))]
                carriers = [self.fparty("freight") for _ in range(r.randint(1, 3))]
                for _ in range(r.randint(8, 18)):
                    amt = r.uniform(30_000, 250_000)
                    d = self.when(sector, 0, 340)
                    ref = f"B/L {r.randint(100000, 999999)}"
                    self.pay(r.choice(custs)["acc"], f["acc"], amt, d, remit=f"Freight charges {ref}")
                    self.pay(f["accs"][-1], r.choice(carriers)["acc"], amt * r.uniform(0.85, 0.93),
                             d + dt.timedelta(days=r.randint(2, 18)), remit=f"Ocean freight {ref}")
                note = "a freight forwarder takes foreign customers' freight money and pays the shipping lines, keeping a normal commission."
            elif variant == "travel":
                hotels = [self.fparty("any") for _ in range(r.randint(2, 4))]
                for _ in range(r.randint(10, 20)):
                    amt = r.uniform(15_000, 120_000)
                    d = self.when(sector, 0, 340)
                    ref = f"Booking {r.randint(10000, 99999)}"
                    for tin, accs in r.sample(self.others, r.randint(1, 3)):
                        self.pay(accs[0], f["acc"], amt * r.uniform(0.3, 0.5), d - dt.timedelta(days=r.randint(0, 6)), remit=ref)
                    self.pay(f["accs"][-1], r.choice(hotels)["acc"], amt * r.uniform(0.86, 0.94),
                             d + dt.timedelta(days=r.randint(1, 20)), remit=ref)
                note = "a travel agent takes local customers' bookings and pays hotels and airlines abroad, keeping a normal commission."
            else:
                buyer = self.fparty("supply")
                for _ in range(r.randint(6, 14)):
                    amt = r.uniform(60_000, 400_000)
                    d = self.when(sector, 0, 330)
                    po = f"PO {r.randint(1000, 9999)}"
                    self.pay(buyer["acc"], f["acc"], amt, d, remit=po)
                    left = amt * r.uniform(0.88, 0.95)
                    for tin, accs in r.sample(self.others, r.randint(1, 3)):
                        part = left * r.uniform(0.3, 0.6)
                        left -= part
                        self.pay(f["accs"][-1], accs[0], part, d + dt.timedelta(days=r.randint(2, 25)), remit=po)
                note = "a buying agent takes a foreign buyer's money and pays local producers, keeping a normal commission."
        self.record("F6", "scheme" if scheme else "lookalike", firms, note)

    # ---------------------------------------------------------------- F7 successor firm
    def f7(self, scheme, variant):
        r = self.r
        sector = r.choice(sorted(set(LASTS.values())))
        old = self.firm(sector=sector, size=r.choice(["small", "medium", "micro"]))
        last_m = r.randint(3, 9)
        old["last"] = 202500 + last_m
        stop = dt.date(2025, last_m, 28)
        if scheme:
            old["owed"] = (r.randint(80, 400) * 1000, None)
            old["owed"] = (old["owed"][0], int(old["owed"][0] * r.uniform(0.6, 1.0)))
            gap = r.randint(-40, 45)
        else:
            old["owed"] = (r.randint(60, 300) * 1000, 0)
            gap = r.randint(50, 150)
        reg = min(stop + dt.timedelta(days=gap), dt.date(2025, 11, 28))
        same_dir = variant in ("director", "dir_addr")
        same_addr = variant in ("address", "dir_addr", "account_addr")
        same_acc = variant in ("account", "account_addr")
        label = None
        if r.random() < 0.4:
            base = self.w.clean_names.get(old["name"], old["name"])
            for cand in (base.replace(" Ltd", "") + " (2025) Ltd", "New " + base, base.split()[0] + " " + r.choice(list(LASTS))):
                if cand not in self.used:
                    label = cand
                    self.used.add(label)
                    break
        new = self.firm(sector=sector, size=old["size"], reg=reg, addr=old["addr"] if same_addr else None,
                        directors=old["dirs"][:1] if same_dir else None, extra_dirs=not same_dir, label=label)
        new["first"] = reg.year * 100 + reg.month
        if same_acc:
            self.w.link("HOLDS", "Taxpayer", new["tin"], "BankAccount", old["acc"], sourcePk=f"bank-registry:{old['acc']}")
            new["accs"] = [old["acc"]] + new["accs"]
            new["acc"] = old["acc"]
        hi_old = (stop - self.w.start).days
        lo_new = (reg - self.w.start).days
        self.background(old, hi_day=hi_old)
        self.background(new, lo_day=lo_new, k=0.6)
        # the same customers and suppliers carry on with the new firm
        _, n, (lo, hi) = SIZE[old["size"]]
        custs = r.sample(self.others, r.randint(2, 4))
        sups = r.sample(self.others, r.randint(1, 2))
        for f, a0, a1 in ((old, 0, hi_old), (new, lo_new, 364)):
            if a1 - a0 < 5:
                continue
            for tin, accs in custs:
                for _ in range(r.randint(1, 3)):
                    self.pay(accs[0], f["acc"], r.uniform(lo, hi) * 1.5, self.day(a0, a1), remit=self.invno())
            for tin, accs in sups:
                self.pay(f["accs"][-1], accs[0], r.uniform(lo, hi), self.day(a0, a1), remit=self.invno())
        if not scheme and variant == "address" and r.random() < 0.6:
            self.pay(new["acc"], old["acc"], r.uniform(20_000, 120_000), self.day(lo_new, min(364, lo_new + 20)),
                     remit="Purchase of fittings and stock")
        link = {"director": "the same director", "address": "the same premises", "account": "the same bank account",
                "dir_addr": "the same director at the same premises", "account_addr": "the same premises and bank account"}[variant]
        if scheme:
            note = f"a firm stops filing with tax unpaid and a new firm with {link} carries on its trade with the same customers."
        else:
            note = f"a firm closes with its tax paid and, months later, a new firm with {link} starts up."
        self.record("F7", "scheme" if scheme else "lookalike", [old, new], note)

    # ---------------------------------------------------------------- F8 customs value below what was paid
    def f8(self, scheme, variant):
        r = self.r
        k = 2 if r.random() < 0.2 else 1
        sup = self.fparty("supply")
        side = self.fparty(r.choice(["service", "any"]) if scheme else "freight") if variant in ("third", "freight") else None
        firms = []
        for _ in range(k):
            f = self.firm(size=r.choice(["small", "medium", "medium"]), sector=r.choice(["retail", "manufacturing", "food"]))
            self.background(f)
            firms.append(f)
            hs, p = r.choice(HS_ALL), r.uniform(40, 400)
            agent = r.choice(self.agents)
            for _ in range(r.randint(3, 8)):
                units = r.randint(150, 1000)
                true = units * p * r.uniform(0.97, 1.03)
                cv = true * (r.uniform(0.45, 0.75) if scheme else 1.0)
                d0 = self.when(f["sector"], 10, 320)
                num = f"{sup['id'][3:6].upper()}-{r.randint(100000, 999999)}"
                self.w.declare(f, sup, agent, hs, units, cv, d0, invoice=num)
                pd = d0 + dt.timedelta(days=r.randint(3, 30))
                if scheme and variant == "single":
                    self.pay(f["acc"], sup["acc"], true * r.uniform(1.0, 1.02), pd, remit=f"INV {num}")
                elif scheme:
                    self.pay(f["acc"], sup["acc"], cv * r.uniform(1.0, 1.02), pd, remit=f"INV {num}")
                    rest = true - cv
                    to = side if variant == "third" else sup
                    remit = r.choice(["Commission", "Services", "Advance", None]) if variant == "third" else \
                        r.choice(["Advance payment", "Balance", "Settlement", None])
                    when = d0 - dt.timedelta(days=r.randint(5, 40)) if r.random() < 0.5 else pd + dt.timedelta(days=r.randint(1, 20))
                    self.pay(f["accs"][-1], to["acc"], rest, when, remit=remit)
                else:
                    self.pay(f["acc"], sup["acc"], cv * r.uniform(1.005, 1.06), pd, remit=f"INV {num}")
                    if variant == "freight":
                        self.pay(f["accs"][-1], side["acc"], cv * r.uniform(0.03, 0.09), pd + dt.timedelta(days=r.randint(0, 10)),
                                 remit=f"Freight INV {r.randint(10000, 99999)}")
        if scheme:
            note = {"single": "the importer declares well below what it pays the supplier for each consignment.",
                    "split": "the importer declares well below the price and pays the balance to the supplier separately.",
                    "third": f"the importer declares well below the price and pays the balance to {side['label'] if side else ''}, another foreign party."}[variant]
        else:
            note = {"freight": "the importer pays a little above customs value plus separately invoiced freight to a shipping company.",
                    "fx": "the importer pays a little above customs value because of bank charges and exchange rates."}[variant]
        self.record("F8", "scheme" if scheme else "lookalike", firms, note)

    # ---------------------------------------------------------------- F9 importers moving together
    def f9(self, scheme, variant):
        r = self.r
        sup = self.fparty("supply")
        hs, price = r.choice(HS_ALL), round(r.uniform(40, 400), 2)
        agent = r.choice(self.agents)
        if scheme:
            k = r.randint(2, 4)
            reg0 = dt.date(r.choice([2022, 2023, 2024]), r.randint(1, 12), r.randint(1, 28))
            firms = [self.firm(size=r.choice(["micro", "small"]), sector="retail",
                               reg=reg0 + dt.timedelta(days=r.randint(0, 60))) for _ in range(k)]
            for f in firms:
                self.background(f, k=0.7)
            payer = firms[0]
            seq = r.randint(100000, 900000)
            for s in range(r.randint(3, 6)):
                d0 = self.day(15 + s * 55, 15 + s * 55 + 30)
                units = r.randint(200, 800)
                for f in firms:
                    seq += 1
                    num = f"{sup['id'][3:6].upper()}-{seq}"
                    u = units if r.random() < 0.6 else int(units * r.uniform(0.9, 1.1))
                    cv = u * price
                    dd = d0 + dt.timedelta(days=r.randint(0, 2))
                    self.w.declare(f, sup, agent, hs, u, cv, dd, invoice=num)
                    src = payer if variant == "one_payer" else f
                    self.pay(src["acc"], sup["acc"], cv * r.uniform(1.0, 1.01), dd + dt.timedelta(days=r.randint(2, 6)),
                             remit=f"INV {num}")
            note = ("importers registered within weeks of each other clear the same goods from the same supplier through the "
                    "same agent at the same price, on the same days"
                    + (", and one of them pays for all." if variant == "one_payer" else "."))
        else:
            k = r.randint(3, 5)
            firms = [self.firm(size=r.choice(["small", "medium", "medium"]), sector=r.choice(["retail", "manufacturing", "food"]))
                     for _ in range(k)]
            others = [a for a in self.agents if a != agent]
            for f in firms:
                self.background(f)
                ag = agent if r.random() < 0.85 else r.choice(others)
                for _ in range(r.randint(1, 5)):
                    units = r.randint(50, 1200)
                    cv = units * price * (0.97 if units >= 1000 and variant == "tiered" else 1.0)
                    d0 = self.when(f["sector"], 10, 330)
                    num = f"{sup['id'][3:6].upper()}-{r.randint(100000, 999999)}"
                    self.w.declare(f, sup, ag, hs, units, cv, d0, invoice=num)
                    self.pay(f["acc"], sup["acc"], cv * r.uniform(1.0, 1.04), d0 + dt.timedelta(days=r.randint(3, 30)),
                             remit=f"INV {num}")
                if r.random() < 0.6:  # they buy other goods elsewhere too
                    s2 = self.fparty("supply")
                    units = r.randint(100, 600)
                    cv = units * r.uniform(40, 400)
                    d0 = self.when(f["sector"], 10, 330)
                    self.w.declare(f, s2, r.choice(self.agents), r.choice(HS_ALL), units, cv, d0,
                                   invoice=f"{s2['id'][3:6].upper()}-{r.randint(100000, 999999)}")
                    self.pay(f["acc"], s2["acc"], cv * r.uniform(1.0, 1.04), d0 + dt.timedelta(days=r.randint(3, 30)), remit="Goods")
            note = "established, unrelated customers of one popular supplier use the same agent and pay its list price at their own times."
        self.record("F9", "scheme" if scheme else "lookalike", firms, note)

    # ---------------------------------------------------------------- F10 split invoices
    def f10(self, scheme, variant):
        r = self.r
        cap = r.choice([10_000, 50_000])
        seller = self.firm(size=r.choice(["small", "medium"]), sector=r.choice(["construction", "retail", "manufacturing"]))
        buyer = self.firm(size=r.choice(["small", "medium"]))
        firms = [seller, buyer]
        if scheme and variant == "sellers":
            boss = seller["dirs"][0]
            for _ in range(r.randint(1, 2)):
                firms.append(self.firm(sector=seller["sector"], size="micro", directors=[boss], extra_dirs=False))
        if scheme and variant == "buyers":
            boss = buyer["dirs"][0]
            for _ in range(r.randint(1, 2)):
                firms.append(self.firm(size="micro", directors=[boss], extra_dirs=False))
        for f in firms:
            self.background(f)
        if scheme:
            total = r.uniform(12, 40) * cap
            d0 = self.day(20, 320)
            sellers = [seller] + (firms[2:] if variant == "sellers" else [])
            buyers = [buyer] + (firms[2:] if variant == "buyers" else [])
            left, span = total, r.randint(2, 25)
            while left > 0:
                a = min(left, cap * r.uniform(0.88, 0.995))
                s, b = r.choice(sellers), r.choice(buyers)
                d = d0 + dt.timedelta(days=r.randint(0, span))
                num = f"{r.choice(['INV', 'TI'])}-{r.randint(1000, 99999)}"
                if r.random() < 0.6:
                    self.inv(s["tin"], b, a, d - dt.timedelta(days=r.randint(0, 3)), number=num)
                self.pay(r.choice(b["accs"]), r.choice(s["accs"]), a, d, remit=f"Invoice {num.split('-')[1]}")
                left -= a
            note = (f"a sale of about {round(total, -3):,.0f} XTS is billed and paid as many records each just under "
                    f"{cap:,} XTS within {span + 1} days"
                    + {"sellers": ", spread across the seller's sister firms.", "buyers": ", paid from the buyer's sister firms.",
                       "plain": "."}[variant])
        else:
            n = r.choice([3, 4, 6, 10, 12])
            total = r.uniform(0.7, 0.98) * cap * n if variant == "small_inst" else r.uniform(150_000, 900_000)
            d0 = self.day(0, 364 - 30 * n) if 364 - 30 * n > 0 else self.w.start
            num = f"INV-{r.randint(1000, 99999)}"
            self.inv(seller["tin"], buyer, total, d0, number=num)
            each = round(total / n, -1)
            for i in range(n):
                a = each if i < n - 1 else total - each * (n - 1)
                self.pay(buyer["acc"], seller["acc"], a, d0 + dt.timedelta(days=30 * i + r.randint(5, 12)),
                         remit=f"{num} instalment {i + 1}/{n}")
            note = f"a customer pays one ordinary bill of {round(total, -3):,.0f} XTS in {n} monthly instalments."
        self.record("F10", "scheme" if scheme else "lookalike", firms, note)


VARIANTS = {
    "f1": (["one", "two", "services"], ["one", "two", "services"]),
    "f2": (["plain", "alias", "plain"], ["declared", "notrade"]),
    "f3": (["stake", "kickback", "signatory"], ["genuine", "declared", "genuine"]),
    "f4": (["same_addr", "same_acc", "both"], ["park", "building"]),
    "f5": (["closed", "abroad", "closed"], ["chain"]),
    "f6": (["one", "two", "one"], ["forwarder", "travel", "buying"]),
    "f7": (["director", "address", "account", "dir_addr", "account_addr"], ["director", "address", "dir_addr"]),
    "f8": (["single", "split", "third"], ["freight", "fx", "freight"]),
    "f9": (["same_days", "one_payer"], ["list", "tiered"]),
    "f10": (["plain", "sellers", "buyers"], ["big_inst", "small_inst", "big_inst"]),
}


def plant(w, seed):
    p = Planter(w, seed)
    jobs = []
    for fam, (sv, lv) in VARIANTS.items():
        jobs += [(fam, True, v) for v in p.variants(sv)] + [(fam, False, v) for v in p.variants(lv)]
    p.r.shuffle(jobs)  # interleave families so plant ids do not cluster by family
    for fam, scheme, v in jobs:
        getattr(p, fam)(scheme, v)
    p.finish()
    spellings(w, seed)  # name spellings for the new customs entries and bank accounts (deterministic, existing unchanged)
    order = {f"F{i}": i for i in range(1, 11)}
    p.key.sort(key=lambda k: (order[k["family"]], k["role"] != "scheme", k["id"]))
    return p.key


def check(key):
    seen = Counter(t for k in key for t in k["members"])
    dup = [t for t, n in seen.items() if n > 1]
    assert not dup, f"taxpayers in two plants: {dup}"
    c = Counter((k["family"], k["role"]) for k in key)
    assert all(c[(f"F{i}", r)] == 2 for i in range(1, 11) for r in ("scheme", "lookalike")), c
    return c


if __name__ == "__main__":
    import sys
    from world.generate import build
    seeds = [int(s) for s in sys.argv[1:]] or [201]
    for seed in seeds:
        w = build(seed, 2000)
        key = plant(w, seed)
        c = check(key)
        print(f"seed {seed}: {len(key)} plants, {sum(len(k['members']) for k in key)} member firms")
        for i in range(1, 11):
            print(f"  F{i:<3} scheme {c[(f'F{i}', 'scheme')]}  lookalike {c[(f'F{i}', 'lookalike')]}")
