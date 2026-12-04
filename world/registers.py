"""The mess real registers have (step 4zu, part 0): a seeded stage that ADDS records to a built world and changes
none of the ones already there.

- Home addresses for every person on the company register (a director's row gives one), so two entries for one
  person can be compared on more than the name.
- The same director entered twice: a second register entry under another spelling (initial, names swapped, a
  middle initial) with its own id, the same home address or the same address written differently. One of them
  directs a new firm that trades with the first entry's firm over the floor, and neither declares the other: R4
  (common director) cannot see it until the two entries are matched, because the names are more than one slip of
  the pen apart.
- A firm re-registered under a new name after it stopped filing with tax unpaid, at a new address, its director
  entered under another spelling: R8 cannot see it until the director entries are matched.
- Payments to parties abroad whose bank account carries only the name as the paying bank wrote it, no key to the
  party abroad.
- True namesakes: a different person with exactly the same name as one already on the register, living elsewhere,
  directing another firm. They must stay apart.

Every one of these is ours, so any number counted from them is a self-test, not evidence. What each one is goes
in `w.linkage` (written to planted.json's "linkage" list, which the app and the agent never read).
Own random stream (`registers:<seed>`), run after everything else, so the world's ids, records and checks stay
as they were."""

import datetime as dt
import random

from world import generate as G

HOME_STREETS = ["Acacia Avenue", "Baobab Close", "Cedar Street", "Daisy Lane", "Elm Road", "Fig Tree Drive",
                "Gum Street", "Hibiscus Way", "Ironwood Crescent", "Jacaranda Road", "Kiaat Lane", "Lemon Grove"]
ABBREV = {"Road": "Rd", "Street": "St", "Avenue": "Ave", "Lane": "Ln", "Drive": "Dr", "Close": "Cl",
          "Crescent": "Cres", "Way": "Wy", "Grove": "Gr"}
BANK_FORMS = [lambda n: n.upper(), lambda n: n.upper().replace(" LTD", " LIMITED").replace(" CO", " COMPANY"),
              lambda n: n.replace("Holdings", "Hldgs").replace("Industrial", "Ind.").replace("Supply", "Sply"),
              lambda n: n.upper()[:14].rstrip(), lambda n: n.replace(" Ltd", "").replace(" Co", "")]


def variant(r, name, k):
    """Another way a clerk enters the same person, more than one slip of the pen away: an initial, the names
    swapped with a comma, or a middle initial."""
    parts = name.split()
    given, family = parts[0], parts[-1]
    forms = [f"{given[0]}. {family}", f"{family}, {given}", f"{given} {chr(65 + r.randrange(26))}. {family}"]
    return forms[k % len(forms)]


def written_otherwise(text):
    """The same address written another way: the street word shortened, no comma."""
    out = text
    for a, b in ABBREV.items():
        out = out.replace(f" {a},", f" {b}").replace(f" {a}", f" {b}")
    return out if out != text else text.replace(",", "")


def add(w, seed):
    r = random.Random(f"registers:{seed}")
    keep_r, w.r = w.r, r                       # the World's helpers draw from this stage's own stream
    try:
        _add(w, r)
    finally:
        w.r = keep_r


def _add(w, r):
    lab = w.linkage = []
    scale = max(1, round(len(w.nodes["Taxpayer"]) / G.BASE_FIRMS))
    people = list(w.nodes["Person"])
    names = {p["label"] for p in people}
    directs = {}
    for typ, fl, fid, tl, tid, _ in w.links:
        if typ == "DIRECTS" and fl == "Person":
            directs.setdefault(fid, []).append(tid)
    firms = {t["id"]: t for t in w.nodes["Taxpayer"]}
    accs = {}
    for typ, fl, fid, tl, tid, _ in w.links:
        if typ == "HOLDS" and fl == "Taxpayer":
            accs.setdefault(fid, tid)
    related = set()
    for typ, fl, fid, tl, tid, _ in w.links:     # firms in any check pattern or declared group: leave them alone
        if typ in ("DISCLOSES_RELATED", "OWNS"):
            related.add(tid)
    planted_firms = {m for p in w.planted for m in p["members"]}
    quiet = [t["id"] for t in w.nodes["Taxpayer"]
             if t["status"] == "active" and t["id"] not in planted_firms and t["id"] not in related]
    # one director, one firm, ordinary: the people the duplicates and namesakes copy
    plain = [p for p in people if len(directs.get(p["id"], [])) == 1 and directs[p["id"]][0] in quiet
             and p["label"] == " ".join(p["label"].split()) and len(p["label"].split()) == 2]
    r.shuffle(plain)

    # ---- home addresses for every person ----
    used = set(w.addresses.values())
    home = {}
    for p in people:
        while True:
            a = f"{r.randint(1, 180)} {r.choice(HOME_STREETS)}, {r.choice(G.TOWNS)}"
            if a not in used:
                used.add(a)
                break
        home[p["id"]] = a
        lives(w, p["id"], a)

    def new_person(label, addr):
        pid = w.nid("P", "NV-P")
        w.nodes["Person"].append({"id": pid, "label": label})
        lives(w, pid, addr)
        return pid

    def ordinary_firm(director, reg=None, status="active", last_period=202512, first_period=None):
        f = w.firm(reg=reg, status=status)
        w.role("Person", director, f)
        w.returns(f, last_period=last_period, first_period=first_period)
        return f

    def firm_of(tin):
        t = firms[tin]
        return {"tin": tin, "name": t["label"], "acc": accs[tin], "reg": dt.date.fromisoformat(t["regDate"])}

    pick = iter(plain)

    # ---- the same director entered twice ----
    for k in range(3 * scale):
        p = next(pick)
        addr = home[p["id"]] if k % 2 == 0 else written_otherwise(home[p["id"]])
        dup = new_person(variant(r, p["label"], k), addr)
        f = ordinary_firm(dup)
        note = "the same director entered twice"
        if k % 3 == 0:                          # hides an R4 pair until the two entries are matched
            mine = firm_of(directs[p["id"]][0])
            for a in w.spread(r.uniform(150_000, 240_000), 5):
                x, y = r.sample([mine, f], 2)
                w.pay(x["acc"], y["acc"], a, w.day(20, 340), remit="Goods supplied")
            note += f"; {mine['tin']} and {f['tin']} trade, neither declares the other (R4 once matched)"
            lab.append({"kind": "hidden_pair", "check": "R4", "members": sorted([mine["tin"], f["tin"]]),
                        "via": [p["id"], dup]})
        lab.append({"kind": "same_person", "ids": [p["id"], dup], "note": note})

    # ---- a firm re-registered under a new name after it stopped filing, tax unpaid ----
    for k in range(scale):
        p = next(pick)
        old = ordinary_firm(p["id"], reg=dt.date(r.randint(2012, 2018), r.randint(1, 12), 1), status="dormant",
                            last_period=202504)
        unpaid = r.randint(60, 120) * 1000
        w.ledger(old, "CIT", 202412, assessed=unpaid + 40_000, unpaid=unpaid)
        dup = new_person(variant(r, p["label"], k + 1), written_otherwise(home[p["id"]]))
        new = ordinary_firm(dup, reg=dt.date(2025, 7, r.randint(1, 28)), first_period=202507)
        lab.append({"kind": "same_person", "ids": [p["id"], dup], "note": "director of a firm and its re-registration"})
        lab.append({"kind": "hidden_pair", "check": "R8", "members": sorted([old["tin"], new["tin"]]),
                    "via": [p["id"], dup]})
        lab.append({"kind": "reregistered", "ids": [old["tin"], new["tin"]], "check": "R8",
                    "note": f"stopped filing April 2025 with {unpaid} XTS unpaid; re-registered July 2025"})

    # ---- parties abroad written on bank payments without a key ----
    payers = [firm_of(t) for t in quiet]
    abroad = [f for f in w.nodes["ForeignParty"]]
    r.shuffle(abroad)
    for k in range(4 * scale):
        fp = abroad[k % len(abroad)]
        aid = w.nid("ACC", "ACC", 4)
        w.nodes["BankAccount"].append({"id": aid, "bankBic": f"OFBK{fp['country']}3X", "country": fp["country"],
                                       "accountKind": "current", "holderName": BANK_FORMS[k % len(BANK_FORMS)](fp["label"])})
        payer = r.choice(payers)
        for _ in range(r.randint(1, 3)):
            w.pay(payer["acc"], aid, r.uniform(3_000, 18_000), w.day(), remit="Supplier payment")
        lab.append({"kind": "unkeyed_payee", "ids": [fp["id"], aid]})

    # ---- true namesakes ----
    for k in range(2 * scale):
        p = next(pick)
        twin = new_person(p["label"], f"{r.randint(1, 180)} {r.choice(G.MORE_STREETS)}, {r.choice(G.TOWNS)}")
        ordinary_firm(twin)
        lab.append({"kind": "namesake", "ids": [p["id"], twin]})


def lives(w, pid, text):
    w.link("LIVES_AT", "Person", pid, "Address", w.address(text), sourcePk=f"company-register:home:{pid}")
