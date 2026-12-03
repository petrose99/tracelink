"""Plant ten arrangement families (twice as a scheme, twice as a lawful lookalike) into a built World.

plant(w, seed) adds firms, people, foreign parties, accounts, payments, customs entries, returns and ledger
entries to w and returns the answer key. It draws only from its own stream random.Random(f"blind-b:{seed}").
Plant firms get the same kind of ordinary life grow() gives every firm (purchases from and sales to ordinary
firms, some imports, some foreign services, monthly VAT, yearly CIT, a VAT ledger line), sized the same way.
"""

import datetime as dt
import random
from collections import Counter, defaultdict

from world import generate as g
from world.generate import AGENT_OFFICE, OFFICE_PARK, SEASON, SERVICE, SIZE, _MONTH_DAYS, as_written, noisy, typo

LASTS = {**g.SECTOR, **g.MORE_LAST}
FAMILIES = ["F1", "F2", "F3", "F4", "F5", "F6", "F7", "F8", "F9", "F10"]


class Planter:
    def __init__(self, w, seed):
        self.w, self.seed = w, seed
        self.r = random.Random(f"blind-b:{seed}")
        self.made = []
        self.key = []
        self.used = {t["label"] for t in w.nodes["Taxpayer"]}
        self.addrs = set(w.addresses.values())
        self.fp_ids = {f["id"] for f in w.nodes["ForeignParty"]}
        self.agents = [a["id"] for a in w.nodes["ClearingAgent"]]
        self.pnames = [p["label"] for p in w.nodes["Person"]]
        self.price = {}
        self.n0 = {k: len(w.nodes[k]) for k in ("Taxpayer", "Person", "BankAccount")}
        self.n0["links"] = len(w.links)
        self.own_acc = {}
        self.plabel = {}

        holds = defaultdict(list)
        for l in w.links:
            if l[0] == "HOLDS":
                holds[l[2]].append(l[4])
        self.ordinary = [{"tin": t["id"], "accs": holds[t["id"]], "sector": t["sector"]}
                         for t in w.nodes["Taxpayer"] if t["status"] == "active" and holds[t["id"]]]
        fp_acc = {f["id"]: holds[f["id"]][0] for f in w.nodes["ForeignParty"] if holds[f["id"]]}
        acc_owner = {a: h for h, accs in holds.items() for a in accs}

        # existing customs streams: (supplier, hs) -> unit prices and agents used
        sup, ag = {}, {}
        for l in w.links:
            if l[0] == "SUPPLIED_BY" and l[1] == "Declaration":
                sup[l[2]] = l[4]
            elif l[0] == "DECLARED_BY":
                ag[l[2]] = l[4]
        unit = defaultdict(list)
        self.pair_agents = defaultdict(set)
        for d in w.nodes["Declaration"]:
            k = (sup[d["id"]], d["hsCode"])
            unit[k].append(d["unitValue"])
            self.pair_agents[k].add(ag[d["id"]])
        owners = {l[2] for l in w.links if l[0] == "OWNS" and l[1] == "ForeignParty"}
        self.ex_price = {k: sorted(v)[len(v) // 2] for k, v in unit.items() if k[0] not in owners}
        self.ex_sup = {s: {"id": s, "acc": fp_acc[s]} for s, _ in self.ex_price}

        # existing foreign service providers and export buyers, found from the payments they make or receive
        pay_from, pay_to = {}, {}
        for l in w.links:
            if l[0] == "PAID_FROM":
                pay_from[l[2]] = l[4]
            elif l[0] == "PAID_TO":
                pay_to[l[2]] = l[4]
        prov, buy = set(), set()
        for p in w.nodes["Payment"]:
            if p["remittanceInfo"] in SERVICE:
                h = acc_owner.get(pay_to[p["id"]])
                if h and h.startswith("FP-") and h not in owners:
                    prov.add(h)
            elif p["remittanceInfo"] == "Export proceeds":
                buy.add(acc_owner.get(pay_from[p["id"]]))
        # how many local payers, and how many payments each, an ordinary firm receives from; what they pay
        tps = {t["id"] for t in w.nodes["Taxpayer"]}
        amount = {p["id"]: p["amount"] for p in w.nodes["Payment"]}
        inc = defaultdict(Counter)
        self.local_amounts = []
        for pid, to in pay_to.items():
            a, b = acc_owner.get(pay_from[pid]), acc_owner.get(to)
            if a in tps and b in tps:
                inc[b][a] += 1
                self.local_amounts.append(amount[pid])
        self.in_template = [sorted(inc[t["tin"]].values()) for t in self.ordinary]
        self.providers = [{"id": h, "acc": fp_acc[h]} for h in sorted(prov)]
        self.buyers = [{"id": h, "acc": fp_acc[h]} for h in sorted(x for x in buy if x)]
        self.hs_all = g.HS + ["0901.21", "2523.29", "8429.52", "9403.60", "3808.91", "8703.23"]

    # ---------- dates and small helpers ----------

    def day(self, lo=0, hi=364):
        lo, hi = max(0, lo), min(364, hi)
        return self.w.start + dt.timedelta(days=self.r.randint(lo, max(lo, hi)))

    def when(self, sector, lo=0, hi=364):
        lo, hi = max(0, lo), min(364, hi)
        if hi - lo < 45:
            return self.day(lo, hi)
        while True:
            m = self.r.choices(range(12), weights=SEASON.get(sector, [8] * 12))[0]
            d = self.w.start + dt.timedelta(days=sum(_MONTH_DAYS[:m]) + self.r.randrange(_MONTH_DAYS[m]))
            if lo <= (d - self.w.start).days <= hi:
                return d

    def clip(self, d):
        return min(max(d, self.w.start), self.w.end)

    def dn(self, d):
        return (d - self.w.start).days

    def ref(self):
        return f"Invoice {self.r.randint(10000, 99999)}"

    def pay(self, frm, to, amount, when, remit=None):
        return self.w.pay(frm, to, amount, self.clip(when), remit=remit)

    # ---------- new records ----------

    def firm_name(self, last=None):
        r = self.r
        while True:
            la = last or r.choice(list(LASTS))
            if isinstance(la, list):
                la = r.choice(la)
            clean = f"{r.choice(g.FIRST + g.MORE_FIRST)} {r.choice(g.MID)}{la}{r.choice(g.SUFFIX)}"
            label = noisy(r, clean)
            if label not in self.used:
                self.used.add(label)
                self.w.clean_names[label] = clean
                return label, LASTS[la]

    def new_address(self):
        r = self.r
        while True:
            a = f"{r.randint(1, 400)} {r.choice(g.STREETS + g.MORE_STREETS)}, {r.choice(g.TOWNS)}"
            if a not in self.addrs:
                self.addrs.add(a)
                return a

    def person(self, label=None):
        r = self.r
        if label is None:
            if self.pnames and r.random() < 0.03:
                label = r.choice(self.pnames)
            else:
                label = noisy(r, f"{r.choice(g.GIVEN + [p.split()[0] for p in g.PEOPLE])} {r.choice(g.FAMILY)}")
        self.pnames.append(label)
        pid = self.w.nid("P", "NV-P")
        self.plabel[pid] = label
        self.w.nodes["Person"].append({"id": pid, "label": label})
        return pid

    def fp(self, country=None):
        r = self.r
        while True:
            name = f"{r.choice(g.F_FIRST)} {r.choice(g.F_LAST)}{r.choice(g.F_SUFFIX)}"
            fid = "FP-" + "".join(c for c in name.lower() if c.isalnum())
            if fid not in self.fp_ids:
                break
        self.fp_ids.add(fid)
        country = country or r.choice(["XA", "XB", "XC"])
        self.w.nodes["ForeignParty"].append({"id": fid, "label": name, "country": country})
        return {"id": fid, "acc": self.w.account("ForeignParty", fid, country=country), "label": name}

    def firm(self, size=None, last=None, addr=None, reg=None, directors=None, accs=None, status="active", bg=1.0,
             lo=0, hi=364, first_period=None, last_period=202512):
        """A plant firm built the way grow() builds one. directors=None gives it its own new director(s);
        bg is how much ordinary trade it gets (1 = like any firm), lo..hi the days it trades in."""
        w, r = self.w, self.r
        label, sector = self.firm_name(last)
        size = size or r.choices(list(SIZE), weights=[v[0] for v in SIZE.values()])[0]
        if isinstance(size, list):
            size = r.choice(size)
        tin = w.nid("T", "NV-T")
        reg = reg or dt.date(r.randint(1998, 2024), r.randint(1, 12), r.randint(1, 28))
        w.nodes["Taxpayer"].append({"id": tin, "label": label, "sector": sector, "status": status,
                                    "regDate": reg.isoformat()})
        if addr is None:
            x = r.random()
            addr = OFFICE_PARK if x < 0.05 else AGENT_OFFICE if x < 0.07 else self.new_address()
        w.link("LOCATED_AT", "Taxpayer", tin, "Address", w.address(addr, w.known(addr)),
               sourcePk=f"taxpayer-register:{tin}")
        f = {"tin": tin, "name": label, "reg": reg, "sector": sector, "size": size, "addr": addr,
             "related": [], "payees": {}, "last": last_period, "first": first_period, "ledgers": [],
             "lo": lo, "hi": hi, "bg": bg, "importer": False}
        if accs is None:
            accs = [w.account("Taxpayer", tin) for _ in range(2 if size == "medium" else 1)]
            self.own_acc[tin] = set(accs)
        else:
            for a in accs:
                w.link("HOLDS", "Taxpayer", tin, "BankAccount", a, sourcePk=f"bank-registry:{a}")
        f["accs"], f["acc"] = accs, accs[0]
        if directors is None:
            directors = [self.person() for _ in range(r.choice([1, 1, 2]) if size != "micro" else 1)]
        for d in directors:
            w.role("Person", d, f)
        f["directors"] = directors
        self.made.append(f)
        return f

    def declare(self, f, sup, agent, hs, units, value, when, num=None):
        num = num or f"{sup['id'][3:6].upper()}-{self.r.randint(100000, 999999)}"
        f["importer"] = True
        return self.w.declare(f, sup, agent, hs, units, value, self.clip(when), invoice=num), num

    # ---------- ordinary life of a plant firm ----------

    def background(self, f):
        """Purchases from and sales to ordinary firms, imports, foreign services, export sales: the grow() mix."""
        r, bg = self.r, f["bg"]
        lo, hi = f["lo"], f["hi"]
        if bg <= 0 or hi - lo < 5:
            return
        _, n_sup, (plo, phi) = SIZE[f["size"]]
        n_sup = max(1, round(n_sup * bg)) if bg < 1 else n_sup
        for s in r.sample(self.ordinary, n_sup):
            for _ in range(max(1, round(r.randint(2, 4 * n_sup + 2) * min(1, bg)))):
                self.pay(r.choice(f["accs"]), r.choice(s["accs"]), r.uniform(plo, phi),
                         self.when(f["sector"], lo, hi), remit=self.ref())
        counts = r.choice(self.in_template)
        if bg < 1:
            counts = counts[:max(0, round(len(counts) * bg))]
        span = (hi - lo + 1) / 365
        for c, k in zip(r.sample(self.ordinary, len(counts)), counts):
            for _ in range(max(1, round(k * span))):
                self.pay(r.choice(c["accs"]), r.choice(f["accs"]), r.choice(self.local_amounts) * r.uniform(0.95, 1.05),
                         self.when(c["sector"], lo, hi), remit=self.ref())
        if not f["importer"] and r.random() < 0.3 * bg and hi - lo > 60:
            big = f["size"] == "medium" and r.random() < 0.6
            for _ in range(r.randint(1, 2)):
                key = r.choice(sorted(self.ex_price))
                sup, hs, price = self.ex_sup[key[0]], key[1], self.ex_price[key]
                free = [a for a in self.agents if a not in self.pair_agents[key]] if big else self.agents
                agent = r.choice(free or self.agents)
                if big:
                    self.pair_agents[key].add(agent)
                for _ in range(r.randint(2, 5) if big else r.randint(1, 3)):
                    units = r.randint(400, 1200) if big else max(1, int(r.uniform(2_000, 25_000) / price))
                    cv = units * price * r.uniform(0.97, 1.03)
                    d0 = self.when(f["sector"], max(lo, 10), min(hi, 330))
                    _, num = self.declare(f, sup, agent, hs, units, cv, d0)
                    self.pay(f["acc"], sup["acc"], cv * r.uniform(1.0, 1.06), d0 + dt.timedelta(days=r.randint(3, 30)),
                             remit=f"INV {num}")
        if r.random() < 0.12 * bg and self.providers:
            p = r.choice(self.providers)
            total = 0
            for _ in range(r.randint(1, 4)):
                a = r.uniform(3_000, 20_000)
                total += a
                self.pay(f["acc"], p["acc"], a, self.when(f["sector"], lo, hi), remit=r.choice(SERVICE))
            f["payees"][p["id"]] = f["payees"].get(p["id"], 0) + total
        if not f["importer"] and r.random() < 0.08 * bg and self.buyers:
            b = r.choice(self.buyers)
            for _ in range(r.randint(2, 6)):
                self.pay(b["acc"], f["acc"], r.uniform(20_000, 160_000), self.when(f["sector"], lo, hi),
                         remit="Export proceeds")

    def file(self, f):
        w, r = self.w, self.r
        last = f["last"]
        for m in range(1, last % 100 + 1):
            p = 2025 * 100 + m
            if f["first"] and p < f["first"]:
                continue
            w.ret(f, "VAT", p)
        if last % 100 == 12:
            w.ret(f, "CIT", last, discloses=f["related"])
        if f["payees"]:
            w.ret(f, "WHT", last, payees=[(k, round(v, 2)) for k, v in f["payees"].items()])
        vat_unpaid = f.get("vat_unpaid", 0)
        assessed = r.randint(20, 90) * 1000
        w.ledger(f, "VAT", last, assessed=assessed, unpaid=min(assessed, vat_unpaid))
        for tax, period, assessed, unpaid in f["ledgers"]:
            w.ledger(f, tax, period, assessed=assessed, unpaid=unpaid)

    def relate(self, *firms):
        for a in firms:
            for b in firms:
                if a is not b and ("Taxpayer", b["tin"]) not in a["related"]:
                    a["related"].append(("Taxpayer", b["tin"]))

    def add(self, fam, role, k, members, note):
        self.key.append({"id": f"{fam}-{role}-{k}", "family": fam, "role": role,
                         "members": list(members), "note": note})

    def finish(self):
        self.renumber()
        for f in self.made:
            self.background(f)
        for f in self.made:
            self.file(f)
        for k in self.key:
            k["members"] = [m["tin"] for m in k["members"]]
        for f in self.made:
            if f.get("dormant"):
                for t in self.w.nodes["Taxpayer"]:
                    if t["id"] == f["tin"]:
                        t["status"] = "dormant"
        self.spellings()

    def renumber(self):
        """Plants are built one after another, so their firms, people and accounts got neighbouring ids. Hand the
        same ids out again in a shuffled firm order (each firm's accounts and directors right after it, as grow()
        does), so the members of one plant are not numbered side by side."""
        w, r = self.w, self.r
        new_t = [t["id"] for t in w.nodes["Taxpayer"][self.n0["Taxpayer"]:]]
        new_p = [x["id"] for x in w.nodes["Person"][self.n0["Person"]:]]
        new_a = [x["id"] for x in w.nodes["BankAccount"][self.n0["BankAccount"]:]]
        order = self.made[:]
        r.shuffle(order)
        firm_acc = {f["tin"]: [a for a in f["accs"] if a in self.own_acc.get(f["tin"], ())] for f in order}
        own = {a for v in firm_acc.values() for a in v}
        fp_accs = [a for a in new_a if a not in own]
        seq_a = fp_accs + [a for f in order for a in firm_acc[f["tin"]]]
        seen, seq_p = set(), []
        for f in order:
            for d in f["directors"]:
                if d not in seen:
                    seen.add(d)
                    seq_p.append(d)
        seq_p += [x for x in new_p if x not in seen]
        m = dict(zip([f["tin"] for f in order], sorted(new_t)))
        m.update(zip(seq_a, sorted(new_a)))
        m.update(zip(seq_p, sorted(new_p)))

        def mp(x):
            return m.get(x, x)

        for kind in ("Taxpayer", "Person", "BankAccount"):
            tail = w.nodes[kind][self.n0[kind]:]
            for x in tail:
                x["id"] = mp(x["id"])
            w.nodes[kind][self.n0[kind]:] = sorted(tail, key=lambda x: x["id"])
        links = w.links[self.n0["links"]:]
        for i, (typ, fl, fid, tl, tid, props) in enumerate(links):
            props = dict(props)
            props["sourcePk"] = ":".join(mp(x) for x in props["sourcePk"].split(":"))
            links[i] = (typ, fl, mp(fid), tl, mp(tid), props)
        w.links[self.n0["links"]:] = links
        for f in self.made:
            f["tin"], f["acc"] = mp(f["tin"]), mp(f["acc"])
            f["accs"] = [mp(a) for a in f["accs"]]
            f["directors"] = [mp(d) for d in f["directors"]]
            f["related"] = [(l, mp(i)) for l, i in f["related"]]
        self.made.sort(key=lambda f: f["tin"])

    def spellings(self):
        """Give new customs entries and bank accounts the names generate.spellings() would have given them."""
        w, seed = self.w, self.seed
        names = {t["id"]: t["label"] for k in ("Taxpayer", "ForeignParty", "Person") for t in w.nodes[k]}
        importer = {l[2]: l[4] for l in w.links if l[0] == "IMPORTED_BY"}
        holders = defaultdict(list)
        for l in w.links:
            if l[0] == "HOLDS":
                holders[l[4]].append(l[2])
        usual = {}
        for d in w.nodes["Declaration"]:
            if "importerName" in d:
                continue
            tin = importer[d["id"]]
            if tin not in usual:
                usual[tin] = as_written(random.Random(f"customs:{seed}:{tin}"), names[tin], "customs")
            rr = random.Random(f"customs:{seed}:{d['id']}")
            d["importerName"] = typo(rr, names[tin]).upper() if rr.random() < 0.08 else usual[tin]
        for b in w.nodes["BankAccount"]:
            hs = holders.get(b["id"], [])
            if len(hs) == 1 and "holderName" not in b:
                b["holderName"] = as_written(random.Random(f"bank:{seed}:{b['id']}"), names[hs[0]], "bank")
            elif len(hs) > 1:
                b.pop("holderName", None)

    # ---------- the ten families ----------

    def F1(self, role, k, v):
        """Foreign owner selling to a local firm; scheme leaves the owner off the CIT return."""
        r, w = self.r, self.w
        scheme = role == "scheme"
        o = self.fp()
        pct = r.choice([20, 25, 30, 40, 49, 51, 60, 75, 100])
        t = self.firm(size=r.choice(["small", "small", "medium"]))
        members = [t]
        if v == "holding":
            h = self.firm(size="micro", bg=0.4)
            w.role("ForeignParty", o["id"], h, kind="OWNS", pct=100)
            pct = pct if pct > 50 else 60
            w.role("Taxpayer", h["tin"], t, kind="OWNS", pct=pct)
            self.relate(h, t)
            if not scheme:
                h["related"].append(("ForeignParty", o["id"]))
                t["related"].append(("ForeignParty", o["id"]))
            members.append(h)
        else:
            since = dt.date(2025, r.randint(2, 6), r.randint(1, 28)) if v == "late" else None
            w.role("ForeignParty", o["id"], t, kind="OWNS", pct=pct, since=since)
            if not scheme:
                t["related"].append(("ForeignParty", o["id"]))
        goods = v in ("goods", "holding", "late") and not (v == "holding" and r.random() < 0.4)
        services = v in ("services", "late") or (v == "holding" and not goods)
        if goods:
            agent, hs = r.choice(self.agents), r.choice(self.hs_all)
            price = r.uniform(60, 320) * (r.uniform(1.1, 1.45) if scheme else 1.0)
            for _ in range(r.randint(3, 6)):
                units = r.randint(150, 900)
                cv = units * price * r.uniform(0.98, 1.02)
                d0 = self.when(t["sector"], 10, 330)
                _, num = self.declare(t, o, agent, hs, units, cv, d0)
                self.pay(t["acc"], o["acc"], cv * r.uniform(1.0, 1.04), d0 + dt.timedelta(days=r.randint(5, 40)),
                         remit=f"INV {num}")
        if services:
            remit, total = r.choice(["Management fee", "Royalty", "Technical services", "Software licence"]), 0
            lo = self.dn(dt.date(2025, 7, 1)) if v == "late" else 0
            for _ in range(r.randint(3, 8)):
                a = r.uniform(20_000, 75_000) * (r.uniform(1.0, 1.4) if scheme else 1.0)
                total += a
                self.pay(t["acc"], o["acc"], a, self.when(t["sector"], lo, 364), remit=remit)
            t["payees"][o["id"]] = total
        what = " and ".join(x for x, y in (("goods", goods), ("services", services)) if y)
        via = " through a local holding firm" if v == "holding" else ""
        if scheme:
            note = f"{o['label']} owns {pct}% of {t['name']}{via} and sells it {what}, but the CIT return names no foreign related party."
        else:
            note = f"{o['label']} owns {pct}% of {t['name']}{via} and sells it {what} at ordinary prices, declared as related on the CIT return."
        self.add("F1", role, k, members, note)

    def F2(self, role, k, v):
        """One person behind two firms that trade; scheme declares neither."""
        r, w = self.r, self.w
        scheme = role == "scheme"
        p = self.person()
        n = 3 if v == "owner" and r.random() < 0.35 else 2
        fs = []
        for i in range(n):
            if v in ("director", "no_trade_director") or (v == "director_owner" and i == 0):
                fs.append(self.firm(directors=[p] + ([self.person()] if r.random() < 0.3 else [])))
            elif v == "namesake" and i == 1:
                lab = self.plabel[p]
                lab = r.choice([lab, lab.upper(), typo(r, lab)])
                fs.append(self.firm(directors=[self.person(lab)]))
            elif v == "namesake":
                fs.append(self.firm(directors=[p]))
            else:
                f = self.firm(size=r.choice(["micro", "small", "small", "medium"]))
                w.role("Person", p, f, kind="OWNS", pct=r.choice([51, 60, 75, 100]))
                fs.append(f)
        if v == "director_owner":
            w.role("Person", p, fs[1], kind="OWNS", pct=r.choice([51, 60, 100]))
        if not v.startswith("no_trade"):
            for a, b in (list(zip(fs, fs[1:] + fs[:1])) if n == 3 else [(fs[0], fs[1])]):
                remit = (lambda: "Group recharge") if (not scheme and r.random() < 0.5) else self.ref
                for _ in range(r.randint(5, 15)):
                    self.pay(r.choice(a["accs"]), r.choice(b["accs"]), r.uniform(8_000, 45_000),
                             self.when(a["sector"]), remit=remit())
                if r.random() < 0.4:
                    for _ in range(r.randint(2, 5)):
                        self.pay(r.choice(b["accs"]), r.choice(a["accs"]), r.uniform(5_000, 30_000),
                                 self.when(b["sector"]), remit=self.ref())
        if not scheme and not v.startswith("no_trade"):
            self.relate(*fs)
        how = {"director": "directs", "owner": "owns", "namesake": "directs (registered twice under one name)",
               "director_owner": "directs one and owns the other of", "no_trade_director": "directs",
               "no_trade_owner": "owns"}[v]
        if scheme:
            note = f"One person {how} {n} firms that trade with each other, and no return declares the other firm as related."
        elif v.startswith("no_trade"):
            note = f"One person {how} {n} firms that never trade with each other; nothing needs declaring."
        else:
            note = f"One person {how} {n} firms that trade with each other, and each return declares the other as related."
        self.add("F2", role, k, fs, note)

    def F3(self, role, k, v):
        """Several firms paying one foreign party."""
        r, w = self.r, self.w
        scheme = role == "scheme"
        o = self.fp()
        n = r.randint(3, 5)
        remit = r.choice(SERVICE)
        if v == "hub":
            boss = self.person()
            fs = [self.firm(directors=[boss] + ([self.person()] if r.random() < 0.4 else [])) for _ in range(n)]
            w.role("ForeignParty", o["id"], fs[0], kind="OWNS", pct=r.choice([51, 75, 100]))
        else:
            fs = [self.firm(size=r.choice(["micro", "small", "small", "medium"])) for _ in range(n)]
        if v == "stakes":
            for f in fs:
                w.role("ForeignParty", o["id"], f, kind="OWNS", pct=r.choice([10, 15, 20, 25, 30]))
        if v == "roundtrip":
            boss = self.person()
            for f in fs:
                w.role("Person", boss, f, kind="OWNS", pct=r.choice([51, 60, 100]))
            self.relate(*fs)
        if v == "declared":
            for f in fs:
                w.role("ForeignParty", o["id"], f, kind="OWNS", pct=r.choice([40, 51, 75, 100]))
                f["related"].append(("ForeignParty", o["id"]))
        coordinated = scheme and r.random() < 0.6
        qdays = [self.dn(dt.date(2025, m, r.randint(20, 28))) for m in (3, 6, 9, 12)]
        total_all = 0
        for f in fs:
            total = 0
            if v == "genuine":
                count, (alo, ahi) = r.randint(1, 4), (4_000, 25_000)
            elif scheme:
                count, (alo, ahi) = r.randint(3, 6), (12_000, 60_000)
            else:
                count, (alo, ahi) = r.randint(3, 5), (20_000, 65_000)
            for i in range(count):
                a = r.uniform(alo, ahi)
                if scheme and r.random() < 0.3:
                    a = round(a, -3)
                total += a
                d = (self.day(qdays[i % 4] - 2, qdays[i % 4] + 2) if coordinated else self.when(f["sector"]))
                self.pay(f["acc"], o["acc"], a, d, remit=remit)
            f["payees"][o["id"]] = total
            total_all += total
        if v == "roundtrip":
            back = fs[0]
            for _ in range(r.randint(1, 2)):
                self.pay(o["acc"], back["acc"], total_all * r.uniform(0.25, 0.45),
                         self.day(200, 350), remit=r.choice(["Loan", "Capital contribution", "Advance"]))
        desc = {"stakes": f"{o['label']} holds registered stakes in each payer",
                "roundtrip": f"the firms share an owner and {o['label']} sends much of the money back as a loan",
                "hub": f"{o['label']} owns one payer whose director runs all of them",
                "genuine": f"{o['label']} is an unrelated foreign service provider paid at normal rates",
                "declared": f"{o['label']} owns the payers and every CIT return declares it"}[v]
        if scheme:
            note = f"{n} firms pay {remit.lower()} to {o['label']}, reported only as an ordinary payee, though {desc}."
        else:
            note = f"{n} firms pay {remit.lower()} to {o['label']}; {desc}."
        self.add("F3", role, k, fs, note)

    def F4(self, role, k, v):
        """Firms sharing premises or a bank account and trading with each other."""
        r, w = self.r, self.w
        scheme = role == "scheme"
        n = r.choice([2, 2, 3])
        if v == "office_park" or v == "agent_office":
            place = OFFICE_PARK if v == "office_park" else AGENT_OFFICE
            fs = [self.firm(addr=place) for _ in range(n)]
        elif v == "same_address":
            place = self.new_address()
            fs = [self.firm(addr=place) for _ in range(n)]
        elif v == "spelling":
            place = self.new_address()
            no, rest = place.split(" ", 1)
            short = rest
            for a, b in ((" Road", " Rd"), (" Street", " St"), (" Lane", " Ln"), (" Avenue", " Ave"), (" Drive", " Dr")):
                short = short.replace(a, b)
            variants = [place, f"Unit {r.randint(1, 6)}, {place}", f"{no}{r.choice('AB')} {rest}"]
            if short != rest:
                variants.append(f"{no} {short}")
            picks = [variants[0]] + r.sample(variants[1:], n - 1)
            fs = []
            for a in picks:
                self.addrs.add(a)
                fs.append(self.firm(addr=a))
        else:  # same_account
            a = self.firm(size=r.choice(["small", "medium"]))
            fs = [a] + [self.firm(size="micro", accs=[a["acc"]]) for _ in range(n - 1)]
        if v == "same_account":
            # the second firm uses the first firm's account for its takings and pays its bills from it too
            a = fs[0]
            for b in fs[1:]:
                for _ in range(r.randint(5, 12)):
                    self.pay(r.choice(self.ordinary)["accs"][0], a["acc"], r.uniform(3_000, 20_000),
                             self.when(b["sector"]), remit=self.ref())
        pairs = [(fs[i], fs[j]) for i in range(n) for j in range(n) if i < j]
        for a, b in pairs:
            if v in ("office_park", "agent_office"):
                if r.random() < 0.8:
                    for _ in range(r.randint(2, 7)):
                        self.pay(r.choice(a["accs"]), r.choice(b["accs"]), r.uniform(3_000, 25_000),
                                 self.when(a["sector"]), remit=self.ref())
            elif v != "same_account":
                for _ in range(r.randint(5, 14)):
                    self.pay(r.choice(a["accs"]), r.choice(b["accs"]), r.uniform(6_000, 40_000),
                             self.when(a["sector"]), remit=self.ref())
                if r.random() < 0.5:
                    for _ in range(r.randint(1, 4)):
                        self.pay(r.choice(b["accs"]), r.choice(a["accs"]), r.uniform(4_000, 25_000),
                                 self.when(b["sector"]), remit=self.ref())
        if v == "agent_office":
            for f in fs:
                key = r.choice(sorted(self.ex_price))
                sup, price = self.ex_sup[key[0]], self.ex_price[key]
                for _ in range(r.randint(1, 3)):
                    units = max(1, int(r.uniform(3_000, 25_000) / price))
                    cv = units * price * r.uniform(0.97, 1.03)
                    d0 = self.when(f["sector"], 10, 330)
                    _, num = self.declare(f, sup, r.choice(self.agents[:4]), key[1], units, cv, d0)
                    self.pay(f["acc"], sup["acc"], cv * r.uniform(1.0, 1.06), d0 + dt.timedelta(days=r.randint(3, 30)),
                             remit=f"INV {num}")
        where = {"same_address": "share one private address", "spelling": "share one address written different ways",
                 "same_account": "share one bank account", "office_park": "are tenants of Norvale Business Park",
                 "agent_office": "use their clearing agent's address"}[v]
        if scheme:
            note = f"{n} firms that {where} trade with each other, and none declares the connection."
        else:
            note = f"{n} unrelated firms that {where} trade with each other in the ordinary way."
        self.add("F4", role, k, fs, note)

    def F5(self, role, k, v):
        """Money moving firm to firm: a ring that comes home, or a chain that moves on."""
        r = self.r
        scheme = role == "scheme"
        n = r.randint(3, 5)
        fs = [self.firm(size="medium" if (i == 0 and v == "second_account") else None) for i in range(n)]
        rounds = r.randint(3, 7)
        start = r.uniform(60_000, 250_000)
        end_sup = self.fp() if v == "chain_import" else None
        end_firm = r.choice(self.ordinary)
        hs, agent = r.choice(self.hs_all), r.choice(self.agents)
        for _ in range(rounds):
            d = self.day(5, 300)
            amt = start * r.uniform(0.7, 1.3)
            for i in range(n):
                a = fs[i]
                if scheme:
                    b = fs[(i + 1) % n]
                    to = b["accs"][-1] if (i == n - 1 and v == "second_account") else b["acc"]
                    amt *= r.uniform(0.98, 0.997)
                    d += dt.timedelta(days=r.randint(1, 10) if v == "split_hops" else r.randint(1, 4))
                    parts = r.randint(2, 3) if v == "split_hops" else 1
                    for pa in [amt * x for x in self._split(parts)]:
                        self.pay(a["acc"], to, pa, d + dt.timedelta(days=r.randint(0, 2) if parts > 1 else 0),
                                 remit=self.ref())
                else:
                    amt *= r.uniform(0.8, 0.93)
                    d += dt.timedelta(days=r.randint(3, 20))
                    if i < n - 1:
                        self.pay(a["acc"], fs[i + 1]["acc"], amt, d, remit=self.ref())
                    elif v == "chain_import":
                        price = self.price.setdefault((end_sup["id"], hs), r.uniform(40, 300))
                        units = max(1, int(amt / price))
                        _, num = self.declare(a, end_sup, agent, hs, units, units * price, d - dt.timedelta(days=r.randint(5, 20)))
                        self.pay(a["acc"], end_sup["acc"], units * price * r.uniform(1.0, 1.04), d, remit=f"INV {num}")
                    else:
                        self.pay(a["acc"], end_firm["accs"][0], amt, d, remit=self.ref())
        if scheme:
            how = {"simple": "", "second_account": ", coming back into a second account of the first firm",
                   "split_hops": ", each hop split into smaller payments days apart"}[v]
            note = f"About {start:,.0f} XTS goes round a ring of {n} firms {rounds} times and returns to where it started{how}."
        else:
            note = f"Payments pass along a supply chain of {n} firms and leave it ({'to a foreign supplier' if end_sup else 'to an outside supplier'}); nothing comes back."
        self.add("F5", role, k, fs, note)

    def _split(self, n):
        x = [self.r.uniform(0.6, 1.4) for _ in range(n)]
        return [a / sum(x) for a in x]

    def F6(self, role, k, v):
        """Money from abroad leaving again: a conduit, or an agent earning a commission."""
        r = self.r
        scheme = role == "scheme"
        ins = [self.fp() for _ in range(r.randint(1, 2))]
        outs = [self.fp() for _ in range(r.randint(1, 2))]
        if scheme:
            a = self.firm(size="micro", last=["Trading", "Supplies", "Stores"], bg=0.25)
            fs = [a]
            if v == "two_firms":
                fs.append(self.firm(size="micro", bg=0.25))
            rin = r.choice(["Trade settlement", "Consulting services", "Payment for goods", "Contract payment"])
            rout = r.choice(["Trade settlement", "Purchase payment", "Services", "Contract payment"])
            kept = 0
            for _ in range(r.randint(5, 12)):
                d = self.day(5, 350)
                amt = r.uniform(40_000, 260_000)
                if v == "split_in":
                    for x in self._split(r.randint(2, 4)):
                        self.pay(r.choice(ins)["acc"], a["acc"], amt * x, d - dt.timedelta(days=r.randint(0, 4)), remit=rin)
                else:
                    self.pay(r.choice(ins)["acc"], a["acc"], amt, d, remit=rin)
                out = amt * r.uniform(0.975, 0.996)
                kept += amt - out
                src = a
                if v == "two_firms":
                    d += dt.timedelta(days=r.randint(0, 1))
                    self.pay(a["acc"], fs[1]["acc"], amt * r.uniform(0.993, 0.998), d, remit=self.ref())
                    src = fs[1]
                self.pay(src["acc"], r.choice(outs)["acc"], out, d + dt.timedelta(days=r.randint(0, 2)), remit=rout)
            note = (f"Money from {', '.join(x['label'] for x in ins)} leaves for {', '.join(x['label'] for x in outs)} "
                    f"within days through {len(fs)} local firm(s) that keep about {kept:,.0f} XTS and do little else.")
            self.add("F6", role, k, fs, note)
            return
        if v == "forwarder":
            a = self.firm(size=["small", "medium"], last=["Logistics", "Transport", "Couriers"])
            rin, rout, keep, lag = "Freight charges", "Freight", (0.85, 0.93), (5, 25)
        else:
            a = self.firm(size=["small", "medium"], last=["Trading", "Supplies"])
            rin, rout, keep, lag = "Buying commission and goods", "Goods purchase", (0.92, 0.97), (3, 15)
        locals_ = r.sample(self.ordinary, r.randint(1, 3)) if v == "forwarder" else []
        for _ in range(r.randint(6, 14)):
            d = self.day(5, 340)
            amt = r.uniform(30_000, 200_000)
            if locals_ and r.random() < 0.35:
                self.pay(r.choice(locals_)["accs"][0], a["acc"], amt, d, remit=rin)
            else:
                self.pay(r.choice(ins)["acc"], a["acc"], amt, d, remit=rin)
            self.pay(a["acc"], r.choice(outs)["acc"], amt * r.uniform(*keep), d + dt.timedelta(days=r.randint(*lag)),
                     remit=rout)
        what = "freight forwarder" if v == "forwarder" else "buying agent"
        note = f"A {what} receives customers' money from abroad and passes it on to suppliers abroad, keeping a normal commission and trading otherwise as usual."
        self.add("F6", role, k, [a], note)

    def F7(self, role, k, v):
        """An old firm stops; a new one carries on."""
        r, w = self.r, self.w
        scheme = role == "scheme"
        last = 202500 + r.randint(3, 8)
        stop = dt.date(2025, last % 100, 1) + dt.timedelta(days=r.randint(10, 27))
        a = self.firm(size=r.choice(["micro", "small", "small", "medium"]), hi=self.dn(stop), last_period=last)
        a["dormant"] = True
        assessed = r.randint(60, 300) * 1000
        unpaid = min(assessed, r.randint(100, 250) * 1000) if scheme else 0
        a["ledgers"].append(("CIT", 202412, assessed, unpaid))
        if scheme and r.random() < 0.5:
            a["vat_unpaid"] = r.randint(15, 60) * 1000
        gap = r.randint(-25, 70) if scheme else r.randint(30, 130)
        reg = min(stop + dt.timedelta(days=gap), dt.date(2025, 11, 28))
        same_dir = v in ("same_director", "director_and_address", "closed_same_director")
        same_addr = v in ("same_address", "director_and_address", "sold_same_address")
        b = self.firm(size=a["size"] if r.random() < 0.7 else None, last=next((x for x in LASTS if x in self.w.clean_names.get(a["name"], a["name"])), None),
                      reg=reg, addr=a["addr"] if same_addr else None, directors=a["directors"][:1] if same_dir else None,
                      accs=[a["acc"]] if v == "same_account" else None, lo=self.dn(reg), first_period=reg.year * 100 + reg.month)
        # the customers follow the business
        for c in r.sample(self.ordinary, r.randint(2, 4)):
            for _ in range(r.randint(2, 5)):
                self.pay(r.choice(c["accs"]), a["acc"], r.uniform(3_000, 25_000), self.when(c["sector"], 0, self.dn(stop)),
                         remit=self.ref())
            if scheme or v == "sold_same_address" or r.random() < 0.4:
                for _ in range(r.randint(2, 5)):
                    self.pay(r.choice(c["accs"]), b["acc"], r.uniform(3_000, 25_000),
                             self.when(c["sector"], self.dn(reg), 364), remit=self.ref())
        how = {"same_director": "the same director", "same_address": "the same premises",
               "same_account": "the same bank account", "director_and_address": "the same director at the same premises",
               "closed_same_director": "the same director", "sold_same_address": "a new owner at the same premises"}[v]
        if scheme:
            note = f"{a['name']} stopped filing in {last % 100}/2025 owing tax, and {b['name']}, with {how}, carries on its business."
        else:
            note = f"{a['name']} closed in {last % 100}/2025 with its tax paid, and {b['name']}, with {how}, started afterwards."
        self.add("F7", role, k, [a, b], note)

    def F8(self, role, k, v):
        """An importer's bank payments compared with its customs values."""
        r = self.r
        scheme = role == "scheme"
        f = self.firm(size=r.choice(["small", "small", "medium"]))
        sup = self.fp()
        other = self.fp() if v == "other_fp" else None
        agent, hs = r.choice(self.agents), r.choice(self.hs_all)
        price = r.uniform(40, 400)
        under = r.uniform(0.5, 0.8)
        for _ in range(r.randint(3, 7)):
            units = max(5, int(r.uniform(15_000, 110_000) / price))
            true = units * price * r.uniform(0.98, 1.02)
            d0 = self.when(f["sector"], 10, 320)
            cv = true * under if scheme else true
            _, num = self.declare(f, sup, agent, hs, units, cv, d0)
            d1 = d0 + dt.timedelta(days=r.randint(3, 30))
            if v == "single_overpay":
                self.pay(f["acc"], sup["acc"], true * r.uniform(1.0, 1.03), d1, remit=f"INV {num}")
            elif scheme:
                self.pay(f["acc"], sup["acc"], cv * r.uniform(1.0, 1.02), d1, remit=f"INV {num}")
                rest = true - cv
                frm = f["accs"][-1] if v == "second_account" else f["acc"]
                to = other["acc"] if other else sup["acc"]
                self.pay(frm, to, rest * r.uniform(0.98, 1.02), d1 + dt.timedelta(days=r.randint(2, 40)),
                         remit=r.choice([None, "Balance", "Commission", "Service fee", "Consulting", f"Ref {num[-4:]}"]))
            elif v == "freight":
                self.pay(f["acc"], sup["acc"], cv * r.uniform(1.0, 1.03), d1, remit=f"INV {num}")
                self.pay(f["acc"], sup["acc"], cv * r.uniform(0.03, 0.09), d1 + dt.timedelta(days=r.randint(0, 20)),
                         remit=f"Freight INV {num}")
            else:  # fx: bank charges and exchange moves, sometimes a deposit then a balance
                tot = cv * r.uniform(1.03, 1.09)
                if r.random() < 0.4:
                    self.pay(f["acc"], sup["acc"], tot * 0.3, d0 - dt.timedelta(days=r.randint(5, 20)), remit=f"Deposit INV {num}")
                    self.pay(f["acc"], sup["acc"], tot * 0.7, d1, remit=f"INV {num}")
                else:
                    self.pay(f["acc"], sup["acc"], tot, d1, remit=f"INV {num}")
        if scheme:
            how = {"same_fp": "a separate payment to the supplier", "other_fp": f"a payment to {other['label'] if other else ''}",
                   "single_overpay": "one payment well above the entry value", "second_account": "a separate payment from a second account"}[v]
            note = f"{f['name']} declares imports from {sup['label']} at about {under:.0%} of what it pays; the rest goes by {how}."
        else:
            why = "separately invoiced freight" if v == "freight" else "bank charges and exchange rates"
            note = f"{f['name']} pays {sup['label']} a little above the customs values because of {why}."
        self.add("F8", role, k, [f], note)

    def F9(self, role, k, v):
        """Importers bringing in the same goods from one supplier through one agent."""
        r, w = self.r, self.w
        scheme = role == "scheme"
        sup = self.fp()
        agent, hs = r.choice(self.agents), r.choice(self.hs_all)
        price = r.uniform(40, 400)
        if scheme:
            n = r.randint(2, 4)
            boss = self.person()
            if v == "common_owner":
                fs = [self.firm() for _ in range(n)]
                for f in fs:
                    w.role("Person", boss, f, kind="OWNS", pct=r.choice([51, 60, 100]))
            elif v == "split_consignment":
                fs = [self.firm(directors=[boss]) for _ in range(n)]
            else:
                fs = [self.firm() for _ in range(n)]
            for _ in range(r.randint(2, 5)):
                d = self.day(10, 320)
                total = r.randint(300, 1500)
                shares = self._split(n)
                for f, s in zip(fs, shares):
                    units = max(5, int(total * s))
                    dd = d if v == "split_consignment" else d + dt.timedelta(days=r.randint(0, 3))
                    up = price if r.random() < 0.6 else price * r.uniform(0.999, 1.001)
                    _, num = self.declare(f, sup, agent, hs, units, units * up, dd)
                    payer = fs[0] if v == "one_payer" else f
                    self.pay(payer["acc"], sup["acc"], units * up * r.uniform(1.0, 1.03),
                             dd + dt.timedelta(days=r.randint(3, 20)), remit=f"INV {num}")
            how = {"common_owner": "share an undeclared owner", "one_payer": "have their entries paid by one of them",
                   "split_consignment": "share a director and split each consignment between them"}[v]
            note = f"{n} importers {how}: same goods from {sup['label']}, same agent, same price, same days."
        else:
            n = r.randint(3, 5)
            fs = [self.firm() for _ in range(n)]
            for f in fs:
                for _ in range(r.randint(1, 4)):
                    units = max(5, int(r.uniform(4_000, 60_000) / price))
                    ag = agent if (v == "list_price" or r.random() < 0.7) else r.choice(self.agents)
                    up = price * r.uniform(0.985, 1.015)
                    d0 = self.when(f["sector"], 10, 330)
                    _, num = self.declare(f, sup, ag, hs, units, units * up, d0)
                    self.pay(f["acc"], sup["acc"], units * up * r.uniform(1.0, 1.06),
                             d0 + dt.timedelta(days=r.randint(3, 30)), remit=f"INV {num}")
            note = f"{n} unrelated customers of {sup['label']} import the same goods through the same agent at its list price, each on its own dates."
        self.add("F9", role, k, fs, note)

    def F10(self, role, k, v):
        """A large sale paid in many pieces."""
        r, w = self.r, self.w
        scheme = role == "scheme"
        seller = self.firm(size=r.choice(["small", "medium"]),
                           last=["Construction", "Builders", "Engineering", "Furniture"] if v == "progress" else None)
        total = r.uniform(150_000, 500_000)
        start = self.day(10, 280)
        if scheme:
            cap = r.choice([10_000, 20_000, 25_000])
            if v == "split_receipts":
                buyer, payers, members = self.fp(), None, [seller]
            elif v == "multi_buyer":
                boss = self.person()
                payers = [self.firm() for _ in range(r.randint(2, 3))]
                for p in payers:
                    w.role("Person", boss, p, kind="OWNS", pct=r.choice([51, 100]))
                members = [seller] + payers
            else:
                payers = [self.firm()]
                members = [seller] + payers
            span = r.randint(10, 60)
            left = total
            while left > 0:
                a = min(left, cap * r.uniform(0.7, 0.995))
                left -= a
                d = start + dt.timedelta(days=r.randint(0, span))
                to = r.choice(seller["accs"])
                if payers is None:
                    self.pay(buyer["acc"], to, a, d, remit="Export proceeds")
                else:
                    self.pay(r.choice(payers)["acc"], to, a, d, remit=self.ref())
            where = {"split_receipts": "from a foreign buyer", "multi_buyer": "through several firms of one owner",
                     "single": "by one buyer"}[v]
            note = f"A sale of about {total:,.0f} XTS is paid {where} in many pieces under {cap:,} XTS over {span} days."
        else:
            buyer = self.firm()
            members = [seller, buyer]
            num = r.randint(10000, 99999)
            if v == "instalments":
                n = r.randint(3, 12)
                for i in range(n):
                    self.pay(buyer["acc"], seller["acc"], total / n, start + dt.timedelta(days=30 * i + r.randint(-2, 2)),
                             remit=f"Invoice {num} instalment {i + 1}/{n}")
                note = f"A customer pays an ordinary bill of about {total:,.0f} XTS in {n} monthly instalments."
            else:
                parts = r.choice([[0.3, 0.4, 0.3], [0.2, 0.3, 0.3, 0.2], [0.5, 0.5], [0.25, 0.5, 0.25]])
                d = start
                for i, p in enumerate(parts):
                    self.pay(buyer["acc"], seller["acc"], total * p, d, remit=f"Invoice {num} progress payment {i + 1}")
                    d += dt.timedelta(days=r.randint(20, 50))
                note = f"A customer pays a project bill of about {total:,.0f} XTS in {len(parts)} stage payments."
        self.add("F10", role, k, members, note)


VARIANTS = {
    "F1": (["goods", "services", "holding", "late"], ["goods", "services", "holding", "late"]),
    "F2": (["director", "owner", "namesake", "director_owner"], ["director", "owner", "no_trade_director", "no_trade_owner"]),
    "F3": (["stakes", "roundtrip", "hub"], ["genuine", "genuine", "declared"]),
    "F4": (["same_address", "same_account", "spelling"], ["office_park", "agent_office"]),
    "F5": (["simple", "second_account", "split_hops"], ["chain_local", "chain_import"]),
    "F6": (["single", "two_firms", "split_in"], ["forwarder", "buying_agent"]),
    "F7": (["same_director", "same_address", "same_account", "director_and_address"],
           ["closed_same_director", "sold_same_address"]),
    "F8": (["same_fp", "other_fp", "single_overpay", "second_account"], ["freight", "fx"]),
    "F9": (["common_owner", "one_payer", "split_consignment"], ["list_price", "mixed_agent"]),
    "F10": (["single", "multi_buyer", "split_receipts"], ["instalments", "progress"]),
}


def plant(w, seed):
    p = Planter(w, seed)
    jobs = []
    for fam in FAMILIES:
        sv, lv = VARIANTS[fam]
        for role, vs in (("scheme", sv), ("lookalike", lv)):
            picks = p.r.sample(vs, 2) if len(set(vs)) >= 2 else [p.r.choice(vs) for _ in range(2)]
            jobs += [(fam, role, i + 1, v) for i, v in enumerate(picks)]
    p.r.shuffle(jobs)
    for fam, role, i, v in jobs:
        getattr(p, fam)(role, i, v)
    p.finish()
    order = {f: i for i, f in enumerate(FAMILIES)}
    return sorted(p.key, key=lambda x: (order[x["family"]], x["role"] != "scheme", x["id"]))


if __name__ == "__main__":
    import time
    from world.generate import build

    t0 = time.time()
    w = build(301, 2000)
    key = plant(w, 301)
    c = Counter((k["family"], k["role"]) for k in key)
    for fam in FAMILIES:
        print(f"{fam:4} scheme {c[(fam, 'scheme')]}  lookalike {c[(fam, 'lookalike')]}  "
              f"firms {sum(len(k['members']) for k in key if k['family'] == fam)}")
    print(f"{len(key)} plants, {len({m for k in key for m in k['members']})} plant firms, {time.time() - t0:.0f}s")
