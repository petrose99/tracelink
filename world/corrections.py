"""The `corrections` stage: dated amendments to records the office already holds (step rc1).

Real registers change after the fact: a firm amends a return, an invoice is reversed, the company register corrects a
director's record, a bank account moves. Each change here is an amendment event: a new record (its own id) that
SUPERSEDES an old one, with the date it arrived. It never edits or deletes the old record: the office store keeps
both, and a sealed case keeps the version it rested on.

The stage runs after the register mess, on the same seeded world, and is applied to the office store as a later batch
(tracelink/recheck.py). It changes no planted case: what an amendment changes (a resubmission flag, a reversal, an
appointment date, a bank code) is not what the nine checks read, so every planted finding and lookalike stays as it
was (tests/test_recheck.py proves it on the demo world and a blind world). A few amendments touch records the planted
cases rest on, so a sealed case can come back and still hold. `disclosure()` makes the one kind that does change a
finding: an amended company tax return that now declares a related party (the demo path).

    python -m world.corrections --seed 7            # list the amendments for the demo world
"""

import argparse
import datetime as dt
import json
import random

KINDS = ("amended-return", "reversed-invoice", "corrected-director", "changed-account")
FIRST, LAST = dt.date(2026, 1, 12), dt.date(2026, 3, 27)     # amendments arrive after the year the checks read


def _when(r):
    return (FIRST + dt.timedelta(days=r.randint(0, (LAST - FIRST).days))).isoformat()


def _plain_date(s):
    d = dt.date.fromisoformat(str(s)[:10])
    return f"{d.day} {d.strftime('%B %Y')}"


def corrections(w, seed, per_kind=3, focus=None):
    """The amendments for world `w` (world/generate.py build): `per_kind` of each kind, seeded. One of each kind lands
    on a record a planted case rests on (when there is one), the rest on ordinary firms. `focus`: the firms whose records get that first pick
    (default: the planted cases' firms; a blind world passes its own plants'). Sorted by date."""
    r = random.Random(f"corrections-{seed}")
    firms = {t["id"]: t["label"] for t in w.nodes["Taxpayer"]}
    planted = sorted({m for p in w.planted for m in p["members"] if m in firms} if focus is None
                     else {m for m in focus if m in firms})
    plain = sorted(set(firms) - set(planted))

    owner, returns, invoices, accounts, directs = {}, [], {}, {}, []
    for typ, fl, fid, tl, tid, props in w.links:
        if typ == "FILED":
            owner[tid] = fid
        elif typ == "HOLDS" and fl == "Taxpayer":
            accounts[tid] = fid
        elif typ == "BILLED_TO":
            invoices[fid] = tid
        elif typ == "DIRECTS" and tid in firms and props.get("validFrom"):
            directs.append((fid, tid, props))
    people = {p["id"]: p["label"] for p in w.nodes["Person"]}
    vat = {x["id"]: x for x in w.nodes["Return"] if x["kind"] == "VatReturn"}
    returns = sorted((owner[i], i) for i in vat if i in owner)
    inv = {x["id"]: x for x in w.nodes["Invoice"]}
    acc = {x["id"]: x for x in w.nodes["BankAccount"]}

    def pick(pool, n):
        """n items: the first on a planted firm's record when the pool has one, the rest on ordinary firms."""
        on_plant = [x for x in pool if x[0] in planted]
        rest = [x for x in pool if x[0] in plain]
        out = [r.choice(on_plant)] if on_plant else []
        r.shuffle(rest)
        return out + rest[: n - len(out)]

    out = []
    for firm, rid in pick(returns, per_kind):
        x = vat[rid]
        out.append({"kind": "amended-return", "record": "node", "label": "VatReturn", "source": "tax-returns",
                    "supersedes": rid, "replacement": f"{rid}-A1", "set": {"amended": True},
                    "what": f"{firms[firm]} amended its VAT return for {_period(x['period'])}"})
    for firm, iid in pick(sorted((t, i) for i, t in invoices.items() if i in inv), per_kind):
        x = inv[iid]
        out.append({"kind": "reversed-invoice", "record": "node", "label": "Invoice", "source": "e-invoice",
                    "supersedes": iid, "replacement": f"{iid}-R1", "set": {"reversed": True},
                    "what": f"invoice {x['invoiceNumber']} to {firms[firm]} of {_plain_date(x['issueDate'])} was reversed"})
    for firm, pid, props in pick(sorted((t, p, pr) for p, t, pr in directs if p in people), per_kind):
        old = dt.date.fromisoformat(props["validFrom"])
        new = (old - dt.timedelta(days=r.randint(3, 40))).isoformat()
        out.append({"kind": "corrected-director", "record": "link", "label": "DIRECTS", "source": "company-register",
                    "supersedes": props["sourcePk"], "replacement": props["sourcePk"] + ":C1", "set": {"validFrom": new},
                    "what": f"the company register corrected the date {people[pid]} became a director of "
                            f"{firms[firm]}: {_plain_date(new)}, not {_plain_date(old)}"})
    for firm, aid in pick(sorted((t, a) for a, t in accounts.items() if a in acc and acc[a]["country"] == "XN"),
                          per_kind):
        out.append({"kind": "changed-account", "record": "node", "label": "BankAccount", "source": "bank-registry",
                    "supersedes": aid, "replacement": f"{aid}-M1", "set": {"bankBic": "NVBKXN02"},
                    "what": f"the bank account of {firms[firm]} moved to another bank in Norvale"})
    for a in out:
        a["on"] = _when(r)
    out.sort(key=lambda a: (a["on"], a["supersedes"]))
    for i, a in enumerate(out, 1):
        a["id"] = f"AMD-{seed}-{i:03d}"
    return out


def disclosure(return_id, firm_label, related_id, related_label, on, related_label_kind="Taxpayer", seed=0):
    """An amended company tax return that now declares `related_id` as a related party: the amendment that changes a
    finding (a firm answers the information request by correcting its return)."""
    return {"id": f"AMD-{seed}-D-{return_id}", "kind": "amended-return", "record": "node", "label": "CitReturn",
            "source": "tax-returns", "supersedes": return_id, "replacement": f"{return_id}-A1",
            "set": {"amended": True},
            "adds": [{"type": "DISCLOSES_RELATED", "to": related_id, "toLabel": related_label_kind,
                      "props": {"sourcePk": f"tax-returns:{return_id}-A1:related", "status": "observed"}}],
            "on": on, "what": f"{firm_label} amended its company tax return and now declares {related_label} as a "
                              f"related party"}


def _period(p):
    return dt.date(p // 100, p % 100, 1).strftime("%B %Y")


# ---------- one amendment on a graph held as rows (tracelink/dump.py's node and link rows) ----------

def _swap(v, old, new):
    if v == old:
        return new
    if isinstance(v, list) and old in v:
        return [new if x == old else x for x in v]
    return v


def apply(nodes, links, a):
    """The graph after amendment `a`, as new (nodes, links) lists: the superseded record is replaced by its
    replacement (same kind, the amendment's changes, `supersedes` and `amendedOn` on it), every link and every
    property that named the old record names the new one. Returns (nodes, links, applied?): False when the graph does
    not hold the old record."""
    old, new = a["supersedes"], a["replacement"]
    hit = False
    if a["record"] == "node":
        out_nodes = []
        labels = None
        for n in nodes:
            if n["props"].get("id") == old:
                hit, labels = True, n["labels"]
                n = {"labels": n["labels"], "props": {**n["props"], **a["set"], "id": new, "supersedes": old,
                                                      "amendedOn": a["on"]}}
            out_nodes.append(n)
        if not hit:
            return nodes, links, False
        out_links = []
        for lk in links:
            lk = {**lk, "s": new if lk["s"] == old else lk["s"], "e": new if lk["e"] == old else lk["e"],
                  "props": {k: _swap(v, old, new) for k, v in lk["props"].items()}}
            out_links.append(lk)
        have = {n["props"].get("id"): n["labels"] for n in out_nodes}
        for x in a.get("adds", ()):
            if x["to"] in have:
                out_links.append({"s": new, "al": labels, "type": x["type"], "props": dict(x["props"]),
                                  "e": x["to"], "bl": have[x["to"]]})
        return out_nodes, out_links, True
    out_links = []
    for lk in links:
        p = lk["props"]
        if p.get("sourcePk") == old and lk["type"] == a["label"]:
            hit = True
            p = {**p, **a["set"], "sourcePk": new, "supersedes": old, "amendedOn": a["on"]}
        else:
            p = {k: _swap(v, old, new) for k, v in p.items()}
        out_links.append({**lk, "props": p})
    return (nodes, out_links, True) if hit else (nodes, links, False)


def apply_all(nodes, links, amendments):
    """(nodes, links, [ids applied]) after each amendment in date order."""
    done = []
    for a in sorted(amendments, key=lambda a: (a["on"], a["id"])):
        nodes, links, ok = apply(nodes, links, a)
        if ok:
            done.append(a["id"])
    return nodes, links, done


# ---------- the later batch into the office store ----------

WRITE = ("UNWIND $rows AS r MERGE (a:Amendment {id: r.id}) "
         "SET a.kind = r.kind, a.on = r.on, a.source = r.source, a.record = r.record, a.label = r.label, "
         "a.supersedes = r.supersedes, a.replacement = r.replacement, a.what = r.what, a.change = r.change")


def rows(amendments):
    """The amendments as the Amendment nodes' rows (the change itself as JSON text: plain properties only)."""
    return [{**{k: a[k] for k in ("id", "kind", "on", "source", "record", "label", "supersedes", "replacement",
                                  "what")},
             "change": json.dumps({"set": a["set"], "adds": a.get("adds", [])}, sort_keys=True)} for a in amendments]


def from_row(r):
    """An amendment back from an Amendment node's row."""
    ch = json.loads(r["change"] or "{}")
    return {**{k: r[k] for k in ("id", "kind", "on", "source", "record", "label", "supersedes", "replacement",
                                 "what")},
            "set": ch.get("set", {}), "adds": ch.get("adds", [])}


def write(db, amendments):
    """Write the amendments into a store (Relate or the office's graph server over Bolt) as Amendment nodes; where the
    store holds the superseded record as a node, an (:Amendment)-[:SUPERSEDES]->(old) link too. Idempotent."""
    if not amendments:
        return 0
    db.execute(WRITE, {"rows": rows(amendments)})
    for label in sorted({a["label"] for a in amendments if a["record"] == "node"}):
        if not label.isalnum():
            raise ValueError(f"label not safe to write: {label!r}")
        db.execute(f"UNWIND $rows AS r MATCH (a:Amendment {{id: r.id}}), (o:{label} {{id: r.supersedes}}) "
                   "MERGE (a)-[:SUPERSEDES {on: r.on}]->(o)",
                   {"rows": [{"id": a["id"], "supersedes": a["supersedes"], "on": a["on"]}
                             for a in amendments if a["label"] == label and a["record"] == "node"]})
    return len(amendments)


def main(argv=None):
    from world.generate import build

    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    out = corrections(build(a.seed, registers=True), a.seed)
    if a.json:
        print(json.dumps(out, indent=1))
    else:
        for x in out:
            print(f"{x['id']}  {x['on']}  {x['kind']:<19} {x['supersedes']:<40} {x['what']}")


if __name__ == "__main__":
    main()
