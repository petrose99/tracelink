"""Blind linkage plants (set A): give the registers the mess real registers have, and keep the truth in a key.

Called after `w = build(seed, firms)` and `add_homes(w, seed)`. Adds person, firm and party-abroad entries (and bank
accounts abroad that carry only the paying bank's copy of a name) that are really the same as an entry already there
or added here, and entries that only look alike. Only adds records; draws only from its own stream.

    key = plant(w, seed)   # [{"group", "kind", "entity", "ids", "mess", "note"}, ...]
"""

import datetime as dt
import random
import re

from world import generate as G
from world import homes as H

LASTS = {**G.SECTOR, **G.MORE_LAST}
GIVEN_ALL = G.GIVEN + [p.split()[0] for p in G.PEOPLE]
FAMILY_ALL = G.FAMILY + [p.split()[1] for p in G.PEOPLE]
FEMALE = {"Ama", "Dina", "Elif", "Grace", "Ines", "Lena", "Nora", "Priya", "Rosa", "Tara", "Uma", "Wanjiru", "Zara",
          "Bea", "Clara", "Esther", "Gita", "Hana", "Joy", "Lila", "Naledi", "Rahel", "Thandi", "Vera", "Xenia",
          "Yara", "Bella", "Delia", "Fatima", "Ivy", "Kira", "Mira", "Nadia", "Pema", "Dara"}
MALE = [g for g in GIVEN_ALL if g not in FEMALE]
MIDDLE = ["Efua", "Marie", "James", "Ann", "Kwame", "Lee", "Rose", "John", "Thabo", "Elena", "Noor", "Peter", "Adaeze"]
NICK = {"Ben": ["Benjamin"], "Jon": ["Jonathan", "Jonny"], "Sami": ["Samuel", "Sam"], "Eli": ["Elias", "Elijah"],
        "Bea": ["Beatrice"], "Alan": ["Al"], "Viktor": ["Vik", "Vic"], "Grace": ["Gracie"], "Rosa": ["Rosie"],
        "Abel": ["Abe"], "Gabriel": ["Gabe", "Gabi"], "Isaac": ["Ike", "Zac"], "Esther": ["Essie"],
        "Bongani": ["Bongi"], "Thandi": ["Thandiwe"], "Emeka": ["Chukwuemeka"], "Femi": ["Oluwafemi"],
        "Leo": ["Leonard"], "Mateo": ["Teo"], "Priya": ["Priyanka"], "Delia": ["Del"], "Mira": ["Miriam"],
        "Lena": ["Helena"], "Kofi": ["Kofi Jnr"], "Simon": ["Si"], "Oscar": ["Ozzie"], "Hugo": ["Hugh"]}
TRANS = {"Yusuf": ["Yousef", "Yusif", "Youssef"], "Omar": ["Umar"], "Malik": ["Maalik"], "Farid": ["Fareed"],
         "Karim": ["Kareem"], "Amir": ["Ameer"], "Fatima": ["Fatimah", "Fatma"], "Dawit": ["Dawid"],
         "Rahel": ["Rachel"], "Viktor": ["Victor"], "Hussain": ["Hussein", "Husain"], "Haddad": ["Hadad"],
         "Farouk": ["Faruk", "Farooq"], "Qureshi": ["Kureshi", "Quraishi"], "Ivanova": ["Ivanowa"],
         "Jovanovic": ["Yovanovich", "Jovanovich"], "Kowalski": ["Kovalski"], "Xu": ["Hsu"], "Ito": ["Itoh"],
         "Ueda": ["Uyeda"], "Ilic": ["Ilich"], "Novak": ["Nowak"], "Moller": ["Moeller", "Muller"],
         "Fischer": ["Fisher"], "Becker": ["Bekker"], "Olsen": ["Olson"], "Larsen": ["Larson"],
         "Horvat": ["Horvath"], "Gomez": ["Gomes"], "Perez": ["Peres"], "Lopez": ["Lopes"], "Frey": ["Frei"],
         "Brandt": ["Brant"], "Dubois": ["Du Bois"], "Costa": ["Da Costa"], "Silva": ["Da Silva"]}
NEAR_GIVEN = [("Tara", "Dara"), ("Jon", "Joy"), ("Lena", "Lina"), ("Dina", "Dana"), ("Mira", "Kira"), ("Leo", "Lea"),
              ("Eli", "Ela"), ("Hana", "Hiro"), ("Ivy", "Ida"), ("Abel", "Ariel"), ("Uma", "Ama"), ("Rosa", "Rasa"),
              ("Simon", "Simone"), ("Gita", "Rita"), ("Omar", "Omari"), ("Bea", "Ben")]
STREET_ABBR = {"Avenue": ["Ave", "Av."], "Close": ["Cl."], "Street": ["St", "Str."], "Lane": ["Ln", "La."],
               "Road": ["Rd", "Rd."], "Drive": ["Dr.", "Drv"], "Way": ["Wy"], "Crescent": ["Cres.", "Cr"],
               "Grove": ["Gr.", "Grv"], "Row": ["Rw"], "View": ["Vw"]}
FIRM_ABBR = {"Trading": "Trdg", "Construction": "Constr.", "Engineering": "Eng.", "Holdings": "Hldgs",
             "Enterprises": "Ent.", "Transport": "Transp.", "Supplies": "Suppl.", "Furniture": "Furn.",
             "Pharmacy": "Pharm.", "Logistics": "Logist.", "Builders": "Bldrs", "Packaging": "Pkg",
             "Electrics": "Elec.", "Minerals": "Min.", "Hardware": "Hdwr", "Textiles": "Text.", "Motors": "Mtrs",
             "Couriers": "Cour.", "Fisheries": "Fish.", "Quarries": "Qrys", "Plumbing": "Plmb.", "Agri": "Agric.",
             "Engineering ": "Eng ", "& Sons": "and Sons", "Farms": "Fms", "Stores": "Strs", "Bakery": "Bkry"}
FP_ABBR = {"Trading": "TRDG", "Supply": "SUPP", "Industries": "INDS", "Components": "COMPNTS", "Machinery": "MACHY",
           "Foods": "FDS", "Chemicals": "CHEM", "Textiles": "TEXT", "Software": "SFTWR", "Consulting": "CONSLT",
           "Group": "GRP", "Holdings": "HLDGS", "Industrial": "INDL", "Exports": "EXPTS", "Electronics": "ELECTR",
           "Metals": "MTLS", "Advisory": "ADV", "Parts": "PTS", "Trade": "TRD", "Machinery ": "MACH ",
           "International": "INTL"}
FP_NEAR_FIRST = {"Thorne": "Thornton", "Radley": "Bradley", "Marsden": "Marston", "Hollis": "Hollins",
                 "Ingram": "Ingham", "Garrick": "Garrett", "Fenwick": "Fenton", "Prescott": "Preston",
                 "Lockwood": "Lockhart", "Stanmore": "Stanmoor", "Wexford": "Wexham", "Yardley": "Yardwell",
                 "Aldren": "Aldred", "Everly": "Everley", "Calloway": "Galloway", "Dorrance": "Torrance",
                 "Kerrigan": "Corrigan", "Norcross": "Northcross", "Ollerton": "Allerton", "Baxter": "Baxendale",
                 "Atlas": "Atlast", "Bluewater": "Blue Water", "Corvid": "Corvin", "Dunmore": "Dunmoor",
                 "Eastline": "Eastlink", "Fairhaven": "Fairhavens", "Goldcrest": "Goldcrust", "Highmark": "Highmore",
                 "Ironbridge": "Ironbridges", "Juno": "Juna", "Keystone": "Keyston", "Lumen": "Lumina",
                 "Mosaic": "Mosaica", "Northgate": "Northgates", "Oakridge": "Oakbridge"}
FRESH_FP = [("Ashby", "Ashley"), ("Brennan", "Brannan"), ("Carver", "Carvel"), ("Dalton", "Dalston"),
            ("Ellison", "Allison"), ("Fairley", "Farley"), ("Gresham", "Grisham"), ("Harlow", "Harlowe"),
            ("Kingsley", "Kingsbury"), ("Langford", "Lankford"), ("Merriman", "Merryman"), ("Pemberton", "Pembert")]
SERVICE = G.SERVICE + ["Goods", "Freight", "Spare parts"]
BANKS = ["HRBK", "CNTB", "MRCB", "FSTB", "ORIB", "SEAB", "TRDB"]
SUFFIX_RE = re.compile(r"( \(Pty\) Ltd| Pty Ltd| Ltd| Limited| Co| Holdings| Enterprises| & Sons)$")
FP_SUFFIX_RE = re.compile(r" (Ltd|Co|GmbH|SA|Group|Inc)$")
CLEAN_PERSON = re.compile(r"^[A-Z][a-z]+ [A-Z][a-z]+$")


def plant(w, seed):
    saved = w.r
    w.r = random.Random(f"blind-linkage-a:{seed}")
    try:
        return _Planter(w, seed).run()
    finally:
        w.r = saved


class _Planter:
    def __init__(self, w, seed):
        self.w, self.seed, self.r = w, seed, w.r
        self.key = []
        self.used = set()
        self.tlabels = {t["label"] for t in w.nodes["Taxpayer"]}
        self.fp_ids = {f["id"] for f in w.nodes["ForeignParty"]}
        self.addr_texts = set(w.addresses.values())
        planted = {m for p in w.planted for m in p["members"]}
        self.home = {}
        self.loc = {}
        self.acc = {}
        self.roles = {}       # person -> [tin]
        self.dirs = {}        # tin -> [person]
        fp_acc = {}
        for l in w.links:
            if l[0] == "LIVES_AT":
                self.home[l[2]] = w.addresses[l[4]]
            elif l[0] == "LOCATED_AT":
                self.loc[l[2]] = w.addresses[l[4]]
            elif l[0] == "HOLDS" and l[1] == "Taxpayer":
                self.acc.setdefault(l[2], l[4])
            elif l[0] == "HOLDS" and l[1] == "ForeignParty":
                fp_acc.setdefault(l[2], l[4])
            elif l[0] in ("DIRECTS", "OWNS") and l[1] == "Person":
                self.roles.setdefault(l[2], []).append(l[4])
                self.dirs.setdefault(l[4], []).append(l[2])
        tnode = {t["id"]: t for t in w.nodes["Taxpayer"]}
        self.tnode = tnode
        # existing entries usable as one entry of a group: clean names, away from the nine planted cases
        self.ex_people = [p for p in w.nodes["Person"] if CLEAN_PERSON.match(p["label"]) and p["id"] in self.home
                          and not any(t in planted for t in self.roles.get(p["id"], []))
                          and len(self.roles.get(p["id"], [])) == 1]
        self.ex_firms = [t for t in w.nodes["Taxpayer"] if t["status"] == "active" and t["id"] not in planted
                         and t["label"] == w.clean_names.get(t["label"], t["label"]) and not t["label"].isupper()
                         and t["id"] in self.dirs and t["id"] in self.acc and t["id"] in self.loc]
        self.ex_dormant = [t for t in w.nodes["Taxpayer"] if t["status"] == "dormant" and t["id"] not in planted
                           and t["label"] == w.clean_names.get(t["label"], t["label"]) and t["id"] in self.dirs
                           and all(len(self.roles.get(p, [])) == 1 for p in self.dirs[t["id"]])]
        skip = {n for n, _ in G.FOREIGN[:10]} | {G.FOREIGN[12][0]}
        self.ex_fps = [dict(f, acc=fp_acc[f["id"]]) for f in w.nodes["ForeignParty"]
                       if f["id"] in fp_acc and f["label"] not in skip]
        self.payers = [t["id"] for t in w.nodes["Taxpayer"] if t["status"] == "active" and t["id"] in self.acc
                       and t["id"] not in planted]
        self.fp_payers = {}
        paid_from, paid_to = {}, {}
        for l in w.links:
            if l[0] == "PAID_FROM":
                paid_from[l[2]] = l[4]
            elif l[0] == "PAID_TO":
                paid_to[l[2]] = l[4]
        acc_owner = {a: t for t, a in self.acc.items()}
        acc_fp = {a: f for f, a in fp_acc.items()}
        for pid, to in paid_to.items():
            if to in acc_fp and paid_from.get(pid) in acc_owner:
                lst = self.fp_payers.setdefault(acc_fp[to], [])
                if acc_owner[paid_from[pid]] not in lst:
                    lst.append(acc_owner[paid_from[pid]])

    # ---------- small helpers ----------
    def pick(self, pool, pred=lambda x: True):
        cands = [x for x in pool if x["id"] not in self.used and pred(x)]
        if not cands:
            return None
        x = self.r.choice(cands)
        self.used.add(x["id"])
        return x

    def group(self, kind, entity, ids, mess, note):
        self.key.append({"group": f"la{self.seed}-{len(self.key) + 1:02d}", "kind": kind, "entity": entity,
                         "ids": list(ids), "mess": mess, "note": note})

    def date(self, lo, hi):
        return lo + dt.timedelta(days=self.r.randint(0, (hi - lo).days))

    def fresh_home(self, town=None, not_town=None):
        while True:
            t = town or self.r.choice([x for x in G.TOWNS if x != not_town])
            a = f"{self.r.randint(1, 180)} {self.r.choice(H.HOME_STREETS)}, {t}"
            if a not in self.addr_texts and self.free_id(a):
                self.addr_texts.add(a)
                return a

    def fresh_premises(self, town=None):
        while True:
            a = f"{self.r.randint(1, 400)} {self.r.choice(G.STREETS + G.MORE_STREETS)}, {town or self.r.choice(G.TOWNS)}"
            if a not in self.addr_texts and self.free_id(a):
                self.addr_texts.add(a)
                return a

    def free_id(self, text):
        aid = "ADR-" + "".join(c for c in text.lower() if c.isalnum())[:32]
        return aid not in self.w.addresses

    def addr_variant(self, a):
        """The same address written another way (a different address record)."""
        num_street, _, town = a.partition(", ")
        num, _, street = num_street.partition(" ")
        words = street.split()
        for _ in range(20):
            k = self.r.randrange(4)
            if k == 0 and words[-1] in STREET_ABBR:
                v = f"{num} {' '.join(words[:-1])} {self.r.choice(STREET_ABBR[words[-1]])}, {town}"
            elif k == 1:
                v = f"No. {num} {street}, {town}"
            elif k == 2:
                v = f"{num} {G.typo(self.r, street)}, {town}"
            else:
                v = f"{num} {street}"
            if self.free_id(v) and v != a:
                self.addr_texts.add(v)
                return v
        return self.fresh_home()

    def typo_of(self, s):
        for _ in range(30):
            v = G.typo(self.r, s)
            caps = [x[0].isupper() for x in s.split()] == [x[0].isupper() for x in v.split()]
            if v.lower() != s.lower() and caps:
                return v
        return s[:-1] + s[-1] * 2

    # ---------- making entries ----------
    def person(self, name, home):
        pid = self.w.nid("P", "NV-P")
        self.w.nodes["Person"].append({"id": pid, "label": name})
        H.lives(self.w, pid, home)
        self.home[pid] = home
        return pid

    def firm_name(self, last=None, mid=None):
        while True:
            l = last or self.r.choice(list(LASTS))
            m = self.r.choice(G.MID) if mid is None else mid
            n = f"{self.r.choice(G.FIRST + G.MORE_FIRST)} {m}{l}{self.r.choice(G.SUFFIX)}"
            if n not in self.tlabels:
                return n

    def firm(self, name, sector, addr, directors, reg=None, status="active", last_period=202512, owes=None):
        """A new register entry with the ordinary life of a firm: registration, directors, an account, returns,
        a little domestic trade."""
        w, r = self.w, self.r
        reg = reg or dt.date(r.randint(2005, 2023), r.randint(1, 12), r.randint(1, 28))
        tin = w.nid("T", "NV-T")
        w.nodes["Taxpayer"].append({"id": tin, "label": name, "sector": sector, "status": status,
                                    "regDate": reg.isoformat()})
        self.tlabels.add(name)
        w.link("LOCATED_AT", "Taxpayer", tin, "Address", w.address(addr, w.known(addr)),
               sourcePk=f"taxpayer-register:{tin}")
        acc = w.account("Taxpayer", tin)
        f = {"tin": tin, "name": name, "acc": acc, "reg": reg}
        for pid, kind in directors:
            w.role("Person", pid, f, kind=kind, pct=r.choice([51, 60, 100]) if kind == "OWNS" else None)
            self.roles.setdefault(pid, []).append(tin)
        first = reg.year * 100 + reg.month if reg.year == 2025 else None
        w.returns(f, last_period=last_period, first_period=first)
        if owes is not None:
            w.ledger(f, "CIT", 202412, assessed=owes + r.randint(40, 120) * 1000, unpaid=owes)
        lo = max(0, (reg - w.start).days + 5) if reg.year == 2025 else 0
        hi = min(364, (dt.date(last_period // 100, last_period % 100, 28) - w.start).days)
        if hi > lo:
            for _ in range(r.randint(2, 5)):
                other = self.acc[r.choice(self.payers)]
                a, b = (acc, other) if r.random() < 0.6 else (other, acc)
                w.pay(a, b, r.uniform(2_000, 22_000), w.day(lo, hi), remit=f"Invoice {r.randint(10000, 99999)}")
        self.acc[tin] = acc
        self.loc[tin] = addr
        self.dirs[tin] = [p for p, _ in directors]
        return f

    def new_firm_for(self, pid, kind="DIRECTS", sector_last=None, reg=None):
        last = sector_last or self.r.choice(list(LASTS))
        return self.firm(self.firm_name(last), LASTS[last], self.fresh_premises(), [(pid, kind)], reg=reg)

    def attach(self, pid, anchor_tin=None):
        """Give a second register entry something to direct: usually another firm, sometimes the same one."""
        x = self.r.random()
        if anchor_tin and x < 0.15:
            t = self.tnode.get(anchor_tin)
            f = {"tin": anchor_tin, "reg": dt.date.fromisoformat(t["regDate"]) if t else dt.date(2020, 1, 1)}
            self.w.role("Person", pid, f, kind="OWNS", pct=self.r.choice([20, 30, 49]),
                        since=self.date(max(f["reg"], dt.date(2018, 1, 1)), dt.date(2025, 6, 30)))
            return "also on the register as a shareholder of the same firm"
        if x < 0.30:
            t = self.pick(self.ex_firms)
            if t:
                f = {"tin": t["id"], "reg": dt.date.fromisoformat(t["regDate"])}
                self.w.role("Person", pid, f, since=self.date(max(f["reg"], dt.date(2015, 1, 1)), dt.date(2025, 9, 30)))
                return "directs another firm already on the register"
        self.new_firm_for(pid, kind=self.r.choice(["DIRECTS", "DIRECTS", "OWNS"]))
        return "directs another, newer firm"

    # ---------- people ----------
    def p_anchor(self, mess):
        """An existing person to use as the first entry (or a new one), fit for the mess."""
        def given(p):
            return p["label"].split()[0]

        def fam(p):
            return p["label"].split()[-1]
        pred = {"nickname": lambda p: given(p) in NICK,
                "transliteration": lambda p: given(p) in TRANS or fam(p) in TRANS,
                "married-name": lambda p: given(p) in FEMALE}.get(mess, lambda p: True)
        if self.r.random() < 0.65:
            p = self.pick(self.ex_people, pred)
            if p:
                return p["id"], p["label"], self.roles[p["id"]][0], False
        while True:
            g = self.r.choice({"nickname": list(NICK), "married-name": sorted(FEMALE)}.get(mess, GIVEN_ALL))
            f = self.r.choice(FAMILY_ALL)
            if mess == "transliteration" and g not in TRANS and f not in TRANS:
                f = self.r.choice([k for k in TRANS if k in FAMILY_ALL])
            if mess == "middle-name" and self.r.random() < 0.5:
                g = f"{g} {self.r.choice(MIDDLE)}"
            name = f"{g} {f}"
            pid = self.person(name, self.fresh_home())
            f_ = self.new_firm_for(pid)
            return pid, name, f_["tin"], True

    def p_variant(self, name, mess):
        r = self.r
        toks = name.split()
        g, mids, f = toks[0], toks[1:-1], toks[-1]
        if mess == "initials":
            ini = " ".join(x[0] + "." for x in [g] + mids)
            return r.choice([f"{ini} {f}", f"{ini.replace('.', '')} {f}", f"{f}, {ini}"])
        if mess == "swapped-names":
            return r.choice([f"{f} {' '.join([g] + mids)}", f"{f.upper()} {' '.join([g] + mids)}",
                             f"{f}, {' '.join([g] + mids)}"])
        if mess == "middle-name":
            return f"{g} {f}" if mids else f"{g} {r.choice(MIDDLE)} {f}"
        if mess == "typo":
            return self.typo_of(name)
        if mess == "nickname":
            return " ".join([r.choice(NICK[g])] + mids + [f])
        if mess == "transliteration":
            if f in TRANS and (g not in TRANS or r.random() < 0.5):
                return " ".join([g] + mids + [r.choice(TRANS[f])])
            return " ".join([r.choice(TRANS[g])] + mids + [f])
        if mess == "married-name":
            nf = r.choice([x for x in FAMILY_ALL if x != f])
            return r.choice([f"{g} {nf}", f"{g} {nf}", f"{g} {f}-{nf}"])
        if mess == "moved-house":
            return r.choice([name, name, name.upper()])
        if mess == "address-variant":
            return r.choice([name, name.upper(), name])
        raise ValueError(mess)

    def p_same(self, mess, anchor=None):
        r = self.r
        pid0, name0, tin0, new0 = anchor or self.p_anchor(mess)
        home0 = self.home[pid0]
        ids, notes = [pid0], []
        n_extra = 2 if r.random() < 0.2 else 1
        for k in range(n_extra):
            m = mess if k == 0 else r.choice(["initials", "typo", "address-variant", "swapped-names"])
            name = self.p_variant(name0, m)
            if mess == "moved-house" and k == 0:
                home, how = self.fresh_home(not_town=home0.split(", ")[-1] if r.random() < 0.5 else None), "moved house"
            elif mess == "married-name" and k == 0 and r.random() < 0.6:
                home, how = self.fresh_home(), "moved on marriage"
            elif mess == "address-variant" or (m != mess and r.random() < 0.5):
                home, how = self.addr_variant(home0), "home address written differently"
            else:
                x = r.random()
                home, how = ((home0, "same home") if x < 0.55 else (self.addr_variant(home0), "home written differently")
                             if x < 0.9 else (self.fresh_home(), "moved house"))
            pid = self.person(name, home)
            what = self.attach(pid, tin0)
            ids.append(pid)
            notes.append(f"'{name}' ({how}; {what})")
        self.group("same", "Person", ids, mess,
                   f"'{name0}' entered again as " + " and ".join(notes))
        return ids

    def p_different(self, mess):
        r = self.r
        if mess == "namesake" or mess == "namesake-same-town":
            p = self.pick(self.ex_people)
            if p:
                pid0, name0 = p["id"], p["label"]
            else:
                name0 = f"{r.choice(GIVEN_ALL)} {r.choice(FAMILY_ALL)}"
                pid0 = self.person(name0, self.fresh_home())
                self.new_firm_for(pid0)
            town0 = self.home[pid0].split(", ")[-1]
            home = self.fresh_home(town=town0) if mess == "namesake-same-town" else self.fresh_home(not_town=town0)
            pid = self.person(name0, home)
            self.new_firm_for(pid)
            self.group("different", "Person", [pid0, pid], mess,
                       f"two different people both called '{name0}', living apart"
                       + (" in the same town" if mess == "namesake-same-town" else " in different towns")
                       + ", directing unrelated firms")
            return
        if mess == "family-member":
            p = self.pick(self.ex_people)
            if p:
                pid0, name0, tin0 = p["id"], p["label"], self.roles[p["id"]][0]
            else:
                pid0, name0, tin0, _ = self.p_anchor("initials")
            g0, f0 = name0.split()[0], name0.split()[-1]
            g = r.choice([x for x in GIVEN_ALL if x[0] != g0[0]])
            pid = self.person(f"{g} {f0}", self.home[pid0])
            if r.random() < 0.5:
                t = self.tnode.get(tin0)
                f = {"tin": tin0, "reg": dt.date.fromisoformat(t["regDate"]) if t else dt.date(2020, 1, 1)}
                self.w.role("Person", pid, f, kind="OWNS", pct=r.choice([10, 25, 40]),
                            since=self.date(max(f["reg"], dt.date(2016, 1, 1)), dt.date(2025, 6, 30)))
                what = "holds shares in the family firm"
            else:
                self.new_firm_for(pid)
                what = "directs a firm of their own"
            self.group("different", "Person", [pid0, pid], mess,
                       f"'{name0}' and '{g} {f0}' share a family name and a home but are two people; the second {what}")
            return
        if mess == "father-son":
            p = self.pick(self.ex_people, lambda p: p["label"].split()[0] not in FEMALE)
            if p:
                pid0, name0 = p["id"], p["label"]
            else:
                name0 = f"{r.choice(MALE)} {r.choice(FAMILY_ALL)}"
                pid0 = self.person(name0, self.fresh_home())
                self.new_firm_for(pid0)
            name = f"{name0} {r.choice(['Jr', 'Jnr', 'II'])}"
            home = self.home[pid0] if r.random() < 0.6 else self.fresh_home(town=self.home[pid0].split(', ')[-1])
            pid = self.person(name, home)
            self.new_firm_for(pid, reg=self.date(dt.date(2019, 1, 1), dt.date(2025, 10, 31)))
            self.group("different", "Person", [pid0, pid], mess,
                       f"'{name0}' and his son '{name}': two people"
                       + (", same home" if home == self.home[pid0] else ", same town") + ", separate firms")
            return
        if mess == "near-name":
            a, b = r.choice(NEAR_GIVEN)
            fam = r.choice(FAMILY_ALL)
            p = self.pick(self.ex_people, lambda p: p["label"].split()[0] in (a, b))
            if p:
                pid0, name0 = p["id"], p["label"]
                g0, fam = name0.split()
                other = b if g0 == a else a
            else:
                name0, other = f"{a} {fam}", b
                pid0 = self.person(name0, self.fresh_home())
                self.new_firm_for(pid0)
            pid = self.person(f"{other} {fam}", self.fresh_home())
            self.new_firm_for(pid)
            self.group("different", "Person", [pid0, pid], mess,
                       f"'{name0}' and '{other} {fam}': one letter apart, two different people at different homes")
            return
        raise ValueError(mess)

    # ---------- firms ----------
    def t_anchor(self, pred=lambda t: True, mid=False):
        if self.r.random() < 0.65:
            t = self.pick(self.ex_firms, pred)
            if t:
                return t["id"], t["label"], t["sector"], self.loc[t["id"]], self.dirs[t["id"]], \
                    dt.date.fromisoformat(t["regDate"])
        while True:
            last = self.r.choice(list(LASTS))
            name = self.firm_name(last, mid=self.r.choice(G.MID[4:]) if mid else None)
            if pred({"label": name}):
                break
        pid = self.person(f"{self.r.choice(GIVEN_ALL)} {self.r.choice(FAMILY_ALL)}", self.fresh_home())
        f = self.firm(name, LASTS[last], self.fresh_premises(), [(pid, "DIRECTS")])
        return f["tin"], name, LASTS[last], self.loc[f["tin"]], [pid], f["reg"]

    def f_variant(self, name, mess):
        r = self.r
        m = SUFFIX_RE.search(name)
        core, suf = (name[:m.start()], m.group(0)) if m else (name, "")
        if mess == "abbreviation":
            keys = [k for k in FIRM_ABBR if k in name]
            k = r.choice(keys)
            return name.replace(k, FIRM_ABBR[k])
        if mess == "legal-form":
            if suf == " (Pty) Ltd":
                return core + r.choice([" Pty Ltd", " Ltd", "", " (Proprietary) Limited"])
            if suf == " Ltd":
                return core + r.choice(["", " Limited", " (Pty) Ltd"])
            return name + r.choice([" Ltd", " (Pty) Ltd", " Limited"])
        if mess == "typo":
            return self.typo_of(core) + suf
        if mess == "word-order":
            t = core.split()
            return " ".join([t[1], t[0]] + t[2:]) + suf
        if mess == "upper-case":
            return name.upper()
        raise ValueError(mess)

    def t_same(self, mess):
        r = self.r
        if mess in ("re-registered", "renamed"):
            return self.t_rereg(mess)
        pred = {"abbreviation": lambda t: any(k in t["label"] for k in FIRM_ABBR),
                "word-order": lambda t: len(SUFFIX_RE.sub("", t["label"]).split()) >= 3}.get(mess, lambda t: True)
        tin0, name0, sector, addr0, dirs0, reg0 = self.t_anchor(pred, mid=(mess == "word-order"))
        if not pred({"label": name0}):
            raise RuntimeError("anchor does not fit")
        name = self.f_variant(name0, mess)
        x = r.random()
        addr, how = ((addr0, "same premises") if x < 0.5 or self.w.known(addr0) else
                     (self.addr_variant(addr0), "premises written differently") if x < 0.85 else
                     (self.fresh_premises(), "a different address (the branch)"))
        d0 = dirs0[0]
        extra = []
        if r.random() < 0.5:
            director, dhow = d0, "the same director"
        else:
            pm = r.choice(["initials", "typo", "swapped-names", "address-variant"])
            ids = self.p_same_for(d0, pm)
            director, dhow = ids[1], "the director entered again under a variant name"
            extra = ids
        reg = min(self.date(reg0, reg0 + dt.timedelta(days=500)), dt.date(2025, 11, 28))
        f = self.firm(name, sector, addr, [(director, "DIRECTS")], reg=reg)
        self.group("same", "Taxpayer", [tin0, f["tin"]], mess,
                   f"'{name0}' registered a second time as '{name}': {how}, {dhow}")
        if extra:
            self.group("same", "Person", extra, pm,
                       f"director of '{name0}' entered again as '{self.label(extra[1])}' for its second registration")

    def label(self, pid):
        return next(p["label"] for p in reversed(self.w.nodes["Person"]) if p["id"] == pid)

    def p_same_for(self, pid0, mess):
        """A variant entry for an existing person, directing nothing yet (the caller gives it a firm)."""
        name0 = self.label(pid0)
        name = self.p_variant(name0, mess)
        home = self.addr_variant(self.home[pid0]) if mess == "address-variant" or self.r.random() < 0.3 \
            else self.home[pid0]
        return [pid0, self.person(name, home)]

    def t_rereg(self, mess):
        r = self.r
        end = r.randint(3, 8)
        old = None
        if r.random() < 0.5:
            old = self.pick(self.ex_dormant)
        if old:
            tin0, name0, sector, addr0, d0 = old["id"], old["label"], old["sector"], self.loc[old["id"]], \
                self.dirs[old["id"]][0]
            rets = {l[4] for l in self.w.links if l[0] == "FILED" and l[2] == tin0}
            end = max([rt["period"] for rt in self.w.nodes["Return"] if rt["id"] in rets and rt["tax"] == "VAT"
                       and rt["period"] // 100 == 2025] or [202500 + end]) % 100
        else:
            last = r.choice(list(LASTS))
            name0 = self.firm_name(last)
            sector, addr0 = LASTS[last], self.fresh_premises()
            d0 = self.person(f"{r.choice(GIVEN_ALL)} {r.choice(FAMILY_ALL)}", self.fresh_home())
            owes = r.choice([None, None, r.randint(80, 260) * 1000])
            f0 = self.firm(name0, sector, addr0, [(d0, "DIRECTS")], reg=dt.date(r.randint(2010, 2020), r.randint(1, 12),
                                                                                 r.randint(1, 28)),
                           status="dormant", last_period=202500 + end, owes=owes)
            tin0 = f0["tin"]
        m = SUFFIX_RE.search(name0)
        core, suf = (name0[:m.start()], m.group(0)) if m else (name0, "")
        if mess == "re-registered":
            name = r.choice([core + suf, core + r.choice([" Ltd", " (Pty) Ltd", " Holdings"]) if not suf else core,
                             f"{core} ({r.choice(['2025', 'New'])}){suf}", self.f_variant(name0, "legal-form")])
        else:
            t = core.split()
            alt = r.choice([x for x in LASTS if LASTS[x] == sector and x != t[-1]] or list(LASTS))
            name = r.choice([f"New {core}{suf}", f"{' '.join(t[:-1])} {alt}{suf}", f"{t[0]} Group{suf}",
                             f"{t[0]} {r.choice(['& Sons', 'Holdings', 'Enterprises'])}"])
        if name == name0 and mess == "renamed":
            name = f"New {name0}"
        x = r.random()
        addr, how = ((addr0, "same premises") if x < 0.35 else (self.addr_variant(addr0), "premises written differently")
                     if x < 0.55 else (self.fresh_premises(), "new premises"))
        extra = []
        if r.random() < 0.55:
            director, dhow = d0, "same director"
        else:
            pm = r.choice(["initials", "typo", "middle-name", "transliteration" if
                           any(t in TRANS for t in self.label(d0).split()) else "swapped-names"])
            extra = self.p_same_for(d0, pm)
            director, dhow = extra[1], "director entered again under a variant name"
        reg = dt.date(2025, end, 1) + dt.timedelta(days=r.randint(20, 110))
        reg = min(reg, dt.date(2025, 11, 28))
        f = self.firm(name, sector, addr, [(director, "DIRECTS")], reg=reg)
        self.group("same", "Taxpayer", [tin0, f["tin"]], mess,
                   f"'{name0}' stopped filing in 2025 and re-registered as '{name}' ({how}, {dhow})")
        if extra:
            self.group("same", "Person", extra, pm,
                       f"director of '{name0}' entered again as '{self.label(extra[1])}' for the new firm")

    def t_different(self, mess):
        r = self.r
        old = self.pick(self.ex_dormant) if mess == "lookalike-successor" else None
        if old:
            tin0, name0, sector, addr0 = old["id"], old["label"], old["sector"], self.loc[old["id"]]
        else:
            tin0, name0, sector, addr0, _, _ = self.t_anchor()
        m = SUFFIX_RE.search(name0)
        core, suf = (name0[:m.start()], m.group(0)) if m else (name0, "")
        t = core.split()
        same_trade = [x for x in LASTS if LASTS[x] == sector]
        if mess == "near-name":
            mids = [x for x in G.MID if x and x not in core + " "]
            name = r.choice([f"{t[0]} {r.choice(mids)}{' '.join(t[1:])}{suf}",
                             f"{t[0]} {r.choice([x for x in same_trade if x != t[-1]] or [t[-1] + ' Depot'])}{suf}",
                             f"{r.choice([x for x in G.FIRST + G.MORE_FIRST if x[:2] == t[0][:2] and x != t[0]] or ['North'])} "
                             f"{' '.join(t[1:])}{suf}"])
            addr, how = self.fresh_premises(), "elsewhere"
        elif mess == "shared-premises":
            name = f"{t[0]} {r.choice([x for x in same_trade if x != t[-1]] or ['Services'])}{r.choice(G.SUFFIX)}"
            addr, how = addr0, "at the same premises"
        elif mess == "namesake-firm":
            name = name0
            addr, how = self.fresh_premises(town=r.choice([x for x in G.TOWNS if x not in addr0])), "in another town"
        elif mess == "lookalike-successor":
            name = f"New {core}" if not core.startswith("New") else f"{core} Group"
            addr, how = self.fresh_premises(), "registered in 2025 by other people"
        else:
            raise ValueError(mess)
        if name in self.tlabels and mess != "namesake-firm":
            name = f"{name} Ltd" if not name.endswith("Ltd") else name.replace(" Ltd", " (Pty) Ltd")
        pid = self.person(f"{r.choice(GIVEN_ALL)} {r.choice([x for x in FAMILY_ALL])}", self.fresh_home())
        reg = self.date(dt.date(2025, 2, 1), dt.date(2025, 10, 31)) if mess == "lookalike-successor" else None
        f = self.firm(name, sector, addr, [(pid, "DIRECTS")], reg=reg)
        self.group("different", "Taxpayer", [tin0, f["tin"]], mess,
                   f"'{name0}' and '{name}' are two unrelated firms in the same trade, {how}, different directors")

    # ---------- parties abroad ----------
    def fp_new(self, name, country):
        w = self.w
        fid = "FP-" + "".join(c for c in name.lower() if c.isalnum())
        if fid in self.fp_ids:
            fid = f"{fid}-{country.lower()}"
        n = 2
        while fid in self.fp_ids:
            fid, n = f"{fid}{n}", n + 1
        self.fp_ids.add(fid)
        w.nodes["ForeignParty"].append({"id": fid, "label": name, "country": country})
        acc = w.account("ForeignParty", fid, country=country)
        acc_node = next(b for b in reversed(w.nodes["BankAccount"]) if b["id"] == acc)
        acc_node["holderName"] = G.as_written(self.r, name, "bank")
        fp = {"id": fid, "label": name, "country": country, "acc": acc}
        payers = self.r.sample(self.payers, self.r.randint(1, 3))
        self.pay_to(acc, payers, 1, 3)
        self.fp_payers[fid] = payers
        return fp

    def fp_name(self):
        while True:
            n = f"{self.r.choice(G.F_FIRST)} {self.r.choice(G.F_LAST)}{self.r.choice(G.F_SUFFIX)}"
            if "FP-" + "".join(c for c in n.lower() if c.isalnum()) not in self.fp_ids:
                return n

    def unheld(self, holder, country):
        """A bank account abroad known only by the name the paying bank wrote; nobody recorded who holds it."""
        w = self.w
        aid = w.nid("ACC", "ACC", 4)
        w.nodes["BankAccount"].append({"id": aid, "bankBic": f"{self.r.choice(BANKS)}{country}{self.r.randint(1, 9)}X",
                                       "country": country, "accountKind": "current", "holderName": holder})
        return aid

    def pay_to(self, acc, payers, lo, hi):
        for p in payers:
            for _ in range(self.r.randint(lo, hi)):
                self.w.pay(self.acc[p], acc, self.r.uniform(3_000, 45_000), self.w.day(5, 360),
                           remit=self.r.choice(SERVICE + [f"INV {self.r.randint(100000, 999999)}"]))

    def fp_spell(self, name, mess):
        r = self.r
        up = name.upper()
        for _ in range(20):
            if mess == "upper-case":
                v = up if r.random() < 0.7 else up + "."
            elif mess == "cut-off":
                v = up[:r.randint(min(10, len(up) - 3), max(10, len(up) - 3))].rstrip()
            elif mess == "abbreviation":
                keys = [k for k in FP_ABBR if k.strip() in name]
                k = r.choice(keys) if keys else None
                v = up.replace(k.strip().upper(), FP_ABBR[k].strip()) if keys else \
                    " ".join(x[0] + "." if i == 0 else x for i, x in enumerate(up.split()))
            elif mess == "legal-form":
                m = FP_SUFFIX_RE.search(name)
                if m:
                    alt = {"Ltd": ["LIMITED", "", "LTD."], "Co": ["COMPANY", "CO.", ""], "GmbH": ["", "G.M.B.H.", "GMBH."],
                           "SA": ["S.A.", "", "SOCIETE ANONYME"], "Group": ["", "GROUP LTD"], "Inc": ["INCORPORATED", "", "INC."]}
                    v = (up[:m.start()] + " " + r.choice(alt[m.group(1)])).strip()
                else:
                    v = up + r.choice([" LTD", " LIMITED", " CO", " SA"])
            elif mess == "typo":
                v = self.typo_of(name).upper() if r.random() < 0.7 else self.typo_of(name)
            else:
                raise ValueError(mess)
            if v and v != name:
                return v
        return up

    def f_same(self, mess):
        r = self.r
        fp = self.pick(self.ex_fps) if r.random() < 0.8 else None
        if not fp:
            fp = self.fp_new(self.fp_name(), r.choice(["XA", "XB", "XC"]))
        n = r.randint(2, 3)
        kinds = ["upper-case", "cut-off", "abbreviation", "legal-form", "typo"]
        if mess == "mixed-spellings":
            ks = r.sample(kinds, n)
        elif mess == "other-country-bank":
            ks = [r.choice(kinds) for _ in range(n)]
        else:
            ks = [mess] + [r.choice([mess, "upper-case"]) for _ in range(n - 1)]
        known = list(self.fp_payers.get(fp["id"], []))
        accs, names = [], []
        for i, k in enumerate(ks):
            holder = self.fp_spell(fp["label"], k)
            country = fp["country"]
            if mess == "other-country-bank" and i == 0:
                country = r.choice([c for c in ("XA", "XB", "XC") if c != fp["country"]])
            aid = self.unheld(holder, country)
            payers = r.sample(self.payers, r.randint(1, 3))
            if known and r.random() < 0.6:
                payers = [r.choice(known)] + payers[1:]
            self.pay_to(aid, payers, 1, 3)
            accs.append(aid)
            names.append(f"'{holder}'" + (f" (bank in {country})" if country != fp["country"] else ""))
        self.group("same", "ForeignParty", [fp["id"]] + accs, mess,
                   f"{fp['label']} ({fp['country']}) written by paying banks as " + ", ".join(names))

    def f_different(self, mess):
        r = self.r
        fp = self.pick(self.ex_fps) if r.random() < 0.8 else None
        if not fp:
            fp = self.fp_new(self.fp_name(), r.choice(["XA", "XB", "XC"]))
        first, rest = fp["label"].split(" ", 1)
        near = FP_NEAR_FIRST.get(first, first + "s")
        if mess == "near-name":
            name = f"{near} {rest}" if r.random() < 0.6 else \
                f"{first} {r.choice([x for x in G.F_LAST if x not in rest])}{r.choice(G.F_SUFFIX)}"
            other = self.fp_new(name, fp["country"] if r.random() < 0.7 else r.choice(["XA", "XB", "XC"]))
            self.group("different", "ForeignParty", [fp["id"], other["id"]], mess,
                       f"'{fp['label']}' and '{name}' ({other['country']}) are unrelated companies abroad")
        elif mess == "namesake-abroad":
            country = r.choice([c for c in ("XA", "XB", "XC") if c != fp["country"]])
            other = self.fp_new(fp["label"], country)
            self.group("different", "ForeignParty", [fp["id"], other["id"]], mess,
                       f"two unrelated companies called '{fp['label']}', one in {fp['country']}, one in {country}")
        elif mess == "lookalike-account":
            holder = r.choice([f"{near} {rest}".upper(),
                               f"{first} {r.choice([x for x in G.F_LAST if x not in rest])}".upper()])
            aid = self.unheld(holder, fp["country"] if r.random() < 0.6 else r.choice(["XA", "XB", "XC"]))
            self.pay_to(aid, r.sample(self.payers, r.randint(1, 3)), 1, 3)
            self.group("different", "ForeignParty", [fp["id"], aid], mess,
                       f"account abroad in the name '{holder}' belongs to someone other than '{fp['label']}'")
        elif mess == "unrelated-accounts":
            a, b = r.choice(FRESH_FP)
            last = r.choice(G.F_LAST)
            country = r.choice(["XA", "XB", "XC"])
            ids = []
            for nm in (f"{a} {last}", f"{b} {last}{r.choice(G.F_SUFFIX)}"):
                aid = self.unheld(nm.upper(), country if r.random() < 0.7 else r.choice(["XA", "XB", "XC"]))
                self.pay_to(aid, r.sample(self.payers, r.randint(1, 2)), 1, 3)
                ids.append(aid)
            self.used.discard(fp["id"])
            self.group("different", "ForeignParty", ids, mess,
                       f"accounts abroad in the names '{a} {last}' and '{b} {last}' belong to two different holders")
        else:
            raise ValueError(mess)

    # ---------- the mix ----------
    def run(self):
        r = self.r
        plan = []

        def cycle(messes, n):
            out = []
            while len(out) < n:
                out += r.sample(messes, len(messes))
            return out[:n]
        for m in cycle(["initials", "swapped-names", "middle-name", "typo", "nickname", "married-name",
                        "transliteration", "moved-house", "address-variant"], r.randint(7, 11)):
            plan.append(("p_same", m))
        for m in cycle(["abbreviation", "legal-form", "typo", "word-order", "upper-case", "re-registered",
                        "renamed"], r.randint(5, 9)):
            plan.append(("t_same", m))
        for m in cycle(["upper-case", "cut-off", "abbreviation", "legal-form", "typo", "mixed-spellings",
                        "other-country-bank"], r.randint(5, 8)):
            plan.append(("f_same", m))
        for m in cycle(["namesake", "namesake-same-town", "family-member", "father-son", "near-name"],
                       r.randint(4, 6)):
            plan.append(("p_different", m))
        for m in cycle(["near-name", "shared-premises", "namesake-firm", "lookalike-successor"], r.randint(3, 5)):
            plan.append(("t_different", m))
        for m in cycle(["near-name", "namesake-abroad", "lookalike-account", "unrelated-accounts"], r.randint(3, 5)):
            plan.append(("f_different", m))
        r.shuffle(plan)
        for fn, m in plan:
            getattr(self, fn)(m)
        return self.key
