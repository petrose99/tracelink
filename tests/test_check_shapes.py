"""The shapes the first blind run showed the checks missing (4zh), each added to the seed-7 demo world: the
broadened checks find them, and their lawful versions stay quiet. Written from the blind run's per-family
explanations and the officer's reasoning, never from the blind plants themselves."""

import datetime as dt

import pytest
import relate

from checks.run import run
from world.generate import build, write

D = dt.date


def person(w, label):
    pid = w.nid("P", "NV-P")
    w.nodes["Person"].append({"id": pid, "label": label})
    return pid


def plant_shapes(w):
    """Adds each shape to the world; returns {name: (check, members, should_fire)}."""
    out = {}
    agents = [n["id"] for n in w.nodes["ClearingAgent"]]

    # R2: a foreign owner paid fees, no goods; and the same owner declared
    for name, declared in (("owner-fees", False), ("owner-fees-declared", True)):
        owner = w.fparty(3)
        f = w.firm()
        w.role("Person", w.person(), f)
        w.role("ForeignParty", owner["id"], f, kind="OWNS", pct=70)
        for k in range(4):
            w.pay(f["acc"], owner["acc"], 45_000, D(2025, 2 + 2 * k, 10), remit="Management fee")
        w.returns(f, discloses=[("ForeignParty", owner["id"])] if declared else ())
        out[name] = ("R2", [f["tin"]], not declared)

    # R4: one director registered twice under two spellings; the two firms trade
    pair = [w.firm(), w.firm()]
    w.role("Person", person(w, "Tomas Okafor"), pair[0])
    w.role("Person", person(w, "Thomas Okafor"), pair[1])
    for k in range(5):
        w.pay(pair[k % 2]["acc"], pair[1 - k % 2]["acc"], 50_000, D(2025, 3 + k, 5), remit="Goods supplied")
    for f in pair:
        w.returns(f)
    out["director-two-spellings"] = ("R4", sorted(f["tin"] for f in pair), True)

    # R6: a ring of four local firms; a ring of three local firms with one leg through a party abroad;
    # and a supply chain where the money moves on and does not come back
    ring = [w.firm() for _ in range(4)]
    for k in range(4):
        w.pay(ring[k]["acc"], ring[(k + 1) % 4]["acc"], 300_000 - 1_000 * k, D(2025, 5, 2) + dt.timedelta(days=9 * k))
    abroad = w.fparty(13)
    ring3 = [w.firm() for _ in range(3)]
    hops = [ring3[0]["acc"], ring3[1]["acc"], abroad["acc"], ring3[2]["acc"]]
    for k in range(4):
        w.pay(hops[k], hops[(k + 1) % 4], 250_000 - 1_000 * k, D(2025, 8, 4) + dt.timedelta(days=8 * k))
    chain = [w.firm() for _ in range(4)]
    for k in range(3):
        w.pay(chain[k]["acc"], chain[k + 1]["acc"], 280_000 - 20_000 * k, D(2025, 9, 1) + dt.timedelta(days=7 * k))
    for f in ring + ring3 + chain:
        w.role("Person", w.person(), f)
        w.returns(f)
    out["ring-of-four"] = ("R6", sorted(f["tin"] for f in ring), True)
    out["ring-via-abroad"] = ("R6", sorted(f["tin"] for f in ring3), True)
    out["supply-chain"] = ("R6", sorted(f["tin"] for f in chain), False)

    # R7: money from abroad passes through two local firms and leaves again; a forwarder keeping a normal commission
    for name, keep in (("through-two-firms", 0.006), ("forwarder", 0.08)):
        a, b = w.firm(), w.firm()
        src, dst = w.fparty(2), w.fparty(5)
        amt, d0 = 320_000, D(2025, 6, 3) if keep < 0.05 else D(2025, 10, 3)
        w.pay(src["acc"], a["acc"], amt, d0)
        w.pay(a["acc"], b["acc"], amt * (1 - keep), d0 + dt.timedelta(days=2))
        w.pay(b["acc"], dst["acc"], amt * (1 - keep) ** 2, d0 + dt.timedelta(days=4))
        for f in (a, b):
            w.role("Person", w.person(), f)
            w.returns(f)
        out[name] = ("R7", sorted([a["tin"], b["tin"]]), keep < 0.05)

    # R8: the successor registered two months BEFORE the old firm's last return, 70,000 XTS left unpaid;
    # and the same with the tax paid
    for name, unpaid in (("successor-before-last-return", 70_000), ("successor-paid-up", 0)):
        old = w.firm(reg=D(2017, 5, 1), status="dormant")
        p = w.person()
        w.role("Person", p, old)
        w.returns(old, last_period=202506)
        w.ledger(old, "CIT", 202412, assessed=unpaid + 50_000, unpaid=unpaid)
        new = w.firm(reg=D(2025, 5, 20))
        w.role("Person", p, new, since=D(2025, 5, 20))
        w.returns(new, first_period=202506)
        out[name] = ("R8", sorted([old["tin"], new["tin"]]), unpaid > 0)

    # R9: invoices paid at the customs value, the balance paid separately without the invoice number; and an
    # importer paying a little more for freight invoiced separately
    for name, extra in (("balance-paid-separately", 0.6), ("freight-on-top", 0.05)):
        f = w.firm()
        w.role("Person", w.person(), f)
        w.returns(f)
        sup = w.fparty(8 if extra > 0.3 else 11)
        total = 0
        for k in range(3):
            cv = 120_000 + 10_000 * k
            num = f"Z{name[:3].upper()}-{k}"
            when = D(2025, 3 + 3 * k, 12)
            w.declare(f, sup, agents[3], "8517.62", 400, cv, when, invoice=num)
            w.pay(f["acc"], sup["acc"], cv, when + dt.timedelta(days=6), remit=f"INV {num}")
            total += cv
        w.pay(f["acc"], sup["acc"], total * extra, D(2025, 11, 20), remit="Settlement")
        out[name] = ("R9", [f["tin"]], extra > 0.3)

    # R3: three customers of one supplier pay its list price for the same goods; two use the same agent
    sup = w.fparty(14)
    trio = [w.firm(), w.firm(), w.firm()]
    for j, f in enumerate(trio):
        w.role("Person", w.person(), f)
        w.returns(f)
        for k in range(2):
            w.declare(f, sup, agents[0] if j < 2 else agents[3], "9403.60", 800, 800 * 150.0 * (1 + 0.004 * j),
                      D(2025, 4 + 4 * k, 8 + j))
    out["list-price"] = ("R3", sorted(f["tin"] for f in trio[:2]), False)
    return out


@pytest.fixture(scope="module")
def shapes(tmp_path_factory):
    w = build(7)
    planted = plant_shapes(w)
    out = tmp_path_factory.mktemp("shapes") / "w.rl"
    db = write(w, out)
    hits = run(db)
    db.close()
    return planted, hits, w


@pytest.mark.parametrize("name", ["owner-fees", "director-two-spellings", "ring-of-four", "ring-via-abroad",
                                  "through-two-firms", "successor-before-last-return", "balance-paid-separately"])
def test_broadened_check_finds_shape(shapes, name):
    planted, hits, _ = shapes
    check, members, _ = planted[name]
    got = [h for h in hits if h["check"] == check and set(members) <= set(h["members"])]
    assert got, (name, [h for h in hits if h["check"] == check])


@pytest.mark.parametrize("name", ["owner-fees-declared", "supply-chain", "forwarder", "successor-paid-up",
                                  "freight-on-top", "list-price"])
def test_lawful_version_left_alone(shapes, name):
    planted, hits, _ = shapes
    check, members, _ = planted[name]
    assert not [h for h in hits if h["check"] == check and set(members) & set(h["members"])], name


def test_demo_cases_unchanged(shapes):
    _, hits, w = shapes
    got = {(h["check"], tuple(h["members"])) for h in hits}
    for p in w.planted:
        assert ((p["check"], tuple(p["members"])) in got) == (p["role"] == "hit"), p


def test_spelling_link_is_not_a_shared_director(shapes):
    _, hits, _ = shapes
    h = next(h for h in hits if h["check"] == "R4" and "slip of the pen" in h["why"])
    assert "perhaps one person entered twice" in h["why"] and len(h["refs"]) >= 4


def test_one_slip_of_the_pen_and_not_more(tmp_path):
    """SAME_NAME links names one dropped, added or swapped letter apart in a part of five letters or more; never
    identical names (different people to the register), a changed letter, or a slip in a short given name."""
    from world.generate import DERIVE, name_keys
    names = {"a": "Tomas Okafor", "b": "Thomas Okafor", "c": "Tara Olsen", "d": "Dara Olsen", "e": "Karim Khan",
             "f": "KARIM KHAN", "g": "Kraim Khan", "i": "Karin Khan", "k": "Jon Ito", "l": "Joy Ito",
             "m": "Esther Becker", "n": "Essther Becker", "o": "Esther Bekcer"}
    db = relate.connect(str(tmp_path / "n.rl"))
    db.execute("UNWIND $r AS r CREATE (:Person {id: r.id, label: r.l, nameKeys: r.k})",
               {"r": [{"id": k, "l": v, "k": name_keys(v)} for k, v in names.items()]})
    db.execute(DERIVE["SAME_NAME"])
    got = sorted((r["a"], r["b"]) for r in db.execute("MATCH (a)-[:SAME_NAME]->(b) RETURN a.id AS a, b.id AS b"))
    db.close()
    assert got == [("a", "b"), ("e", "g"), ("f", "g"), ("m", "n"), ("m", "o")]
