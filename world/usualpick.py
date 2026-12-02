"""The usual audit pick: four ways a tax office often chooses firms without linked records, and how many of the
planted cases each reaches. Used by world/sweep.py; the methods are written in the README before any run.

Each pick uses only one firm's own records (its bank lines and customs entries; the returns in these worlds carry no
amounts) and chooses `n` firms, the size of the worklist in the same economy. Draws use their own seed
("usual-pick:<seed>"), never the world's stream. A planted case is reached when the pick holds at least one of its
firms (generous: auditing one firm on its own records does not show a link it left off its return).
"""

import random
from collections import Counter, defaultdict

METHODS = ("turnover", "claims", "sector", "random")
LABEL = {"turnover": "Largest turnover", "claims": "Largest refund or input-credit claims",
         "sector": "Sector rotation", "random": "Random draw"}


def own_records(w):
    """Per firm: money in, money out (its own accounts) and customs value of its imports."""
    holder = {}
    for typ, fl, fid, tl, tid, _ in w.links:
        if typ == "HOLDS" and fl == "Taxpayer":
            holder[tid] = fid
    amount = {p["id"]: p["amount"] for p in w.nodes["Payment"]}
    customs = {d["id"]: d["customsValue"] for d in w.nodes["Declaration"]}
    money_in, money_out, imports = defaultdict(float), defaultdict(float), defaultdict(float)
    for typ, fl, fid, tl, tid, _ in w.links:
        if typ == "PAID_TO" and tid in holder:
            money_in[holder[tid]] += amount[fid]
        elif typ == "PAID_FROM" and tid in holder:
            money_out[holder[tid]] += amount[fid]
        elif typ == "IMPORTED_BY":
            imports[tid] += customs[fid]
    return money_in, money_out, imports


def picks(w, n, seed):
    firms = sorted(t["id"] for t in w.nodes["Taxpayer"])
    sector = {t["id"]: t["sector"] for t in w.nodes["Taxpayer"]}
    money_in, money_out, imports = own_records(w)
    r = random.Random(f"usual-pick:{seed}")

    def top(score):
        return set(sorted(firms, key=lambda f: (-score(f), f))[:n])

    counts = Counter(sector.values())
    big = sorted(s for s, c in counts.items() if c >= n) or sorted(counts)
    focus = r.choice(big)
    in_focus = [f for f in firms if sector[f] == focus]
    out = {
        "turnover": top(lambda f: money_in[f]),
        "claims": top(lambda f: money_out[f] + imports[f]),
        "sector": set(r.sample(in_focus, min(n, len(in_focus)))),
        "random": set(r.sample(firms, n)),
    }
    return out, focus


def reach(w, n, seed):
    """How many planted cases (role hit) each pick reaches, and how many of its firms are planted at all."""
    chosen, focus = picks(w, n, seed)
    hits = [set(p["members"]) for p in w.planted if p["role"] == "hit"]
    planted_firms = set().union(*hits) if hits else set()
    return {"n": n, "focusSector": focus,
            **{m: {"reached": sum(1 for h in hits if h & chosen[m]),
                   "allFirms": sum(1 for h in hits if h <= chosen[m]),
                   "plantedFirmsPicked": len(chosen[m] & planted_firms)} for m in METHODS}}
