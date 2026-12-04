"""Step 4w: every claim's facts are checked against the records it cites, not just that the records exist.

The model is stubbed with right, wrong-amount, wrong-party, wrong-date, wrong-director and wrong-count claims; no test
reaches a real model."""

import json
import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from agent import brief as B  # noqa: E402
from agent import facts as F  # noqa: E402
from agent.graph import Graph  # noqa: E402

REG = "company-register:NV-T-047:NV-P-047"      # Rosa Lima directs Elm Minerals
P77, P78 = "PAY-00077", "PAY-00078"             # 42,177.50 Zephyr -> Elm (2025-02-02); 59,643.37 Elm -> Zephyr


@pytest.fixture(autouse=True)
def no_key(monkeypatch):
    monkeypatch.setattr(B, "load_env", lambda *a, **k: None)
    for k in ("LLM_API_KEY", "LLM_BASE_URL", "LLM_MODEL", "LLM_FALLBACK_MODELS"):
        monkeypatch.delenv(k, raising=False)


@pytest.fixture(scope="module")
def g():
    return Graph(ROOT / "data" / "demo.rl")


def one(g, line):
    out = B.verify(g, {"findings": [line]})
    return out["findings"], out["dropped"]


def test_right_facts_are_kept(g):
    kept, dropped = one(g, {"text": "Elm Minerals paid Zephyr Pharma about 59,600 XTS on 2025-07-25; Zephyr paid "
                                    "42,178 XTS back. Rosa Lima directs Elm Minerals.",
                            "refs": [P77, P78, REG],
                            "facts": [{"kind": "amount", "xts": 101821}, {"kind": "paid", "from": "NV-T-047", "to": "NV-T-048"},
                                      {"kind": "paid", "from": "Zephyr Pharma", "to": "Elm Minerals"},
                                      {"kind": "date", "date": "2025-02-02"},
                                      {"kind": "directs", "who": "NV-P-047", "firm": "NV-T-047"},
                                      {"kind": "count", "n": 2, "of": "payments"}]})
    assert len(kept) == 1 and not dropped


def test_wrong_amount_is_dropped_with_the_real_figure(g):
    kept, dropped = one(g, {"text": "Elm Minerals paid 900,000 XTS to Zephyr Pharma.", "refs": [P78]})
    assert not kept
    assert dropped[0]["reason"] == "says 900,000 XTS; the records show 59,643 XTS" and dropped[0]["wrongFact"]


def test_wrong_amount_in_structured_facts_only(g):
    kept, dropped = one(g, {"text": "They paid each other.", "refs": [P77, P78],
                            "facts": [{"kind": "amount", "xts": 250000}]})
    assert not kept and dropped[0]["reason"] == "says 250,000 XTS; the 2 cited payments total 101,820 XTS"


def test_wrong_party_is_dropped(g):
    kept, dropped = one(g, {"text": "Elm Minerals paid Willow Foods.", "refs": [P78],
                            "facts": [{"kind": "paid", "from": "NV-T-047", "to": "NV-T-037"}]})
    assert not kept
    assert dropped[0]["reason"] == ("says Elm Minerals (NV-T-047) paid NV-T-037; the cited payments go from "
                                    "Elm Minerals to Zephyr Pharma")


def test_payer_and_payee_by_bank_account(g):
    """Found by the 4x measure: the agent named the payer and payee by their bank accounts, which is right."""
    kept, _ = one(g, {"text": "ACC-0057 paid ACC-0058.", "refs": [P78],
                      "facts": [{"kind": "paid", "from": "ACC-0057", "to": "ACC-0058"}]})
    assert kept
    kept, dropped = one(g, {"text": "ACC-0058 paid ACC-0057.", "refs": [P78],
                            "facts": [{"kind": "paid", "from": "ACC-0058", "to": "ACC-0057"}]})
    assert not kept and "go from Elm Minerals to Zephyr Pharma" in dropped[0]["reason"]


def test_return_period_end_is_a_date_of_the_return(g):
    """Found by the 4x measure: "the return for the period ending 2025-12-31" cites a return filed 2026-01-15."""
    kept, _ = one(g, {"text": "Its CIT return for the period ending 2025-12-31 was filed on 2026-01-15.",
                      "refs": ["RET-00013"]})
    assert kept
    kept, dropped = one(g, {"text": "Its CIT return for the period ending 2025-11-30.", "refs": ["RET-00013"]})
    assert not kept and dropped[0]["reason"].startswith("says 2025-11-30")


def test_source_row_brings_its_record(g):
    """Found by the 4x measure: citing customs:CUS-00035 (the source row behind the declaration's links) checks the
    amount against declaration CUS-00035 itself."""
    v = g.cards(["CUS-00035"])["CUS-00035"]["values"]["customsValue"]
    kept, _ = one(g, {"text": f"Imported goods worth {v:,.0f} XTS.", "refs": ["customs:CUS-00035"]})
    assert kept
    kept, dropped = one(g, {"text": "Imported goods worth 900,000 XTS.", "refs": ["customs:CUS-00035"]})
    assert not kept and "900,000" in dropped[0]["reason"]


def test_return_payee_amount_and_ledger_totals(g):
    """Found by the 4x measure: a withholding return reports what it paid each payee (on its link), and two ledger
    entries' assessments add up; both were right and both were dropped by the old checker."""
    kept, _ = one(g, {"text": "Its withholding return lists Juno Advisory as a payee for 177,222 XTS.",
                      "refs": ["RET-00482", "FP-junoadvisory"]})
    assert kept
    kept, _ = one(g, {"text": "It has paid its assessed balances of 106,000 XTS in full.", "refs": ["LED-00066", "LED-00067"]})
    assert kept
    kept, dropped = one(g, {"text": "It paid 150,000 XTS.", "refs": ["LED-00066", "LED-00067"]})
    assert not kept and "150,000" in dropped[0]["reason"]


def test_reversed_direction_is_dropped(g):
    kept, dropped = one(g, {"text": "Zephyr paid Elm.", "refs": [P78],
                            "facts": [{"kind": "paid", "from": "NV-T-048", "to": "NV-T-047"}]})
    assert not kept and "go from Elm Minerals to Zephyr Pharma" in dropped[0]["reason"]


def test_wrong_date_is_dropped(g):
    kept, dropped = one(g, {"text": "Elm Minerals paid Zephyr Pharma on 2025-03-01.", "refs": [P78]})
    assert not kept and dropped[0]["reason"] == "says 2025-03-01; the cited records are dated 2025-07-25"


def test_wrong_director_and_uncited_row(g):
    kept, dropped = one(g, {"text": "Rosa Lima owns Elm Minerals.", "refs": [REG],
                            "facts": [{"kind": "owns", "who": "NV-P-047", "firm": "NV-T-047"}]})
    assert not kept and "the cited register rows show Rosa Lima directs Elm Minerals" in dropped[0]["reason"]
    kept, dropped = one(g, {"text": "Rosa Lima directs Elm Minerals.", "refs": [P78],
                            "facts": [{"kind": "directs", "who": "NV-P-047", "firm": "NV-T-047"}]})
    assert not kept and "cites no register row" in dropped[0]["reason"]


def test_wrong_count_is_dropped(g):
    kept, dropped = one(g, {"text": "Six payments.", "refs": [P77, P78],
                            "facts": [{"kind": "count", "n": 6, "of": "payments"}]})
    assert not kept and dropped[0]["reason"] == "says 6 payments; the line cites 2"


def test_text_amounts_parse():
    got = [f["xts"] for f in F.text_facts("paid 1,234 XTS, then 2.5 million XTS and 146.53 XTS a unit; 1.2%")]
    assert got == [1234, 2.5e6, 146.53]
    assert [f["date"] for f in F.text_facts("on 2025-04-15 and 2025-06-10")] == ["2025-04-15", "2025-06-10"]


def test_offline_briefs_pass_by_construction(g):
    firms = sorted({m for h in g.run_checks() for m in h["members"]})
    for tin in firms:
        b = B.offline(g, tin)
        assert not b["dropped"], (tin, b["dropped"])
        c = b["checked"]
        assert c["claims"] == c["kept"] == len(b["findings"]) + len(b["may_say"]) + len(b["ask"])
        assert c["facts"] >= 1, tin       # every check's text states an amount
        assert b["demo"] and b["demo"]["reason"].startswith("says "), tin


def test_r8_cites_the_last_return(g):
    """The date "filed its last return on ..." must rest on a cited record: R8 now cites that return."""
    h = next(h for h in g.run_checks() if h["check"] == "R8")
    cards = g.cards(h["refs"])
    assert any(c["kind"].endswith("Return") for c in cards.values())


def test_live_brief_drops_wrong_facts(g, monkeypatch):
    """The stubbed model answers with one right line and three wrong ones; only the right one reaches the officer."""
    answer = {"summary": "s", "findings": [
        {"text": "Elm Minerals paid Zephyr Pharma 59,643 XTS on 2025-07-25.", "refs": [P78],
         "facts": [{"kind": "paid", "from": "NV-T-047", "to": "NV-T-048"}]},
        {"text": "Elm Minerals paid Zephyr Pharma 900,000 XTS.", "refs": [P78]},
        {"text": "Elm Minerals paid Juno Advisory.", "refs": [P78],
         "facts": [{"kind": "paid", "from": "NV-T-047", "to": "FP-junoadvisory"}]}],
        "may_say": [{"text": "A refund on 2024-01-01.", "refs": [P77]}],
        "ask": [{"question": "What did the 59,643 XTS payment buy?", "documents": ["invoice"], "refs": [P78]}]}
    monkeypatch.setattr(B, "config", lambda: {"key": "k", "base": "b", "model": "m", "queue": [], "tried": []})
    monkeypatch.setattr(B, "chat", lambda messages, cfg, tools=None: {"role": "assistant", "content": json.dumps(answer)})
    b = B.brief(g, "NV-T-047")
    assert b["mode"] == "agent" and len(b["findings"]) == 1 and len(b["ask"]) == 1 and not b["may_say"]
    assert b["checked"] == {"claims": 5, "facts": 7, "kept": 2, "fixed": 0}     # the one fix rewrote no line
    reasons = sorted(d["reason"] for d in b["dropped"])
    assert reasons == ["says 2024-01-01; the cited records are dated 2025-02-02",
                       "says 900,000 XTS; the records show 59,643 XTS",
                       "says Elm Minerals (NV-T-047) paid FP-junoadvisory; the cited payments go from Elm Minerals "
                       "to Zephyr Pharma"]
    assert "facts" in B.SYSTEM and '"kind": "paid"' in B.SYSTEM


# ---------- step 4zt part 5: the amounts come from agent/facts.cypher on Relate ----------

def _old_amounts(cards, floor):
    """The Python rule before 4zt part 5 (Records._amounts), frozen to show the Cypher file gives the same amounts."""
    import json as _json
    num = F.num
    pays = [c for c in cards.values() if c["kind"] == "Payment" and c.get("link")]
    by = lambda kind, key: [v for c in cards.values() if c["kind"] == kind  # noqa: E731
                            and (v := num(c["values"].get(key))) is not None]
    pay = [(c["link"]["from"], c["link"]["to"], num(c["values"].get("amount")) or 0) for c in pays]
    decl, inv = by("Declaration", "customsValue"), by("Invoice", "amount")
    led = [c["values"] for c in cards.values() if c["kind"] == "LedgerEntry"]
    unpaid = [(num(v.get("assessed")) or 0) - (num(v.get("paid")) or 0) for v in led]
    vals = {}

    def add(v, what):
        if v is not None and v > 0:
            vals.setdefault(round(v, 2), what)
    n = len(pay)
    if pay:
        add(sum(a for *_, a in pay), "one cited payment of" if n == 1 else f"the {n} cited payments total")
    if decl:
        add(sum(decl), "the cited customs value is" if len(decl) == 1 else f"the {len(decl)} cited customs declarations total")
    if unpaid and sum(unpaid) > 0:
        add(sum(unpaid), "the cited tax account shows unpaid")
    if inv:
        add(sum(inv), "the cited invoice is for" if len(inv) == 1 else f"the {len(inv)} cited invoices total")
    for _, _, a in pay:
        add(a, "a cited payment of")
    for v in decl + by("Declaration", "unitValue") + inv + unpaid:
        add(v, "a cited record shows")
    for v in led:
        add(num(v.get("assessed")), "a cited tax account entry assesses")
        add(num(v.get("paid")), "a cited tax account entry shows paid")
    if len(led) > 1:
        add(sum(num(v.get("assessed")) or 0 for v in led), f"the {len(led)} cited tax account entries assess")
        add(sum(num(v.get("paid")) or 0 for v in led), f"the {len(led)} cited tax account entries show paid")
    for c in cards.values():
        for v in c.get("reported") or []:
            add(num(v), "the cited return reports")
        if c["kind"] == "Register row":
            add(num(c["values"].get("amount")), "a cited register row shows")
    pairs, into, out = {}, {}, {}
    for f, t, a in pay:
        pairs[(f, t)] = pairs.get((f, t), 0) + a
        pairs[frozenset((f, t))] = pairs.get(frozenset((f, t)), 0) + a
        into[t] = into.get(t, 0) + a
        out[f] = out.get(f, 0) + a
    for v in list(pairs.values()) + list(into.values()) + list(out.values()):
        add(v, "cited payments total")
    for p in set(into) & set(out):
        add(abs(into[p] - out[p]), "the cited payments leave a difference of")
    if pay and decl:
        add(abs(sum(a for *_, a in pay) - sum(decl)), "payments and customs value differ by")
    units = by("Declaration", "units")
    if decl and len(units) == len(decl) and sum(units) > 0:
        add(sum(decl) / sum(units), "the cited customs entries' value per unit is")
    for c in cards.values():
        if c["kind"] == "Setting" and str(c["values"].get("key") or "").startswith("peer-price:"):
            try:
                kept = _json.loads(c["values"].get("value") or "{}")
            except ValueError:
                kept = {}
            add(num(kept.get("median")), f"the office's median value per unit for HS {kept.get('hs')} is")
    add(num(floor), "the checks' money floor is")
    return vals


def _old_cards(g, refs):
    cards = g.cards(refs) if refs else {}
    rets = [i for i, c in cards.items() if c["kind"].endswith("Return")]
    if rets:
        for r in g.rows("UNWIND $ids AS i MATCH (t:Return {id: i})-[x]->() WHERE x.amount IS NOT NULL "
                        "RETURN i AS id, x.amount AS amount", {"ids": rets}):
            cards[r["id"]] = {**cards[r["id"]], "reported": [*cards[r["id"]].get("reported", []), r["amount"]]}
    return {r: cards[r] for r in refs if r in cards}


def _same(g, refs, floor):
    old, new = _old_amounts(_old_cards(g, refs), floor), F.amounts(g, refs, floor)
    assert set(old) == set(new), refs
    assert old == new, refs     # each amount says what it is; the first one words a miss
    assert list(old.items())[:1] == list(new.items())[:1], refs
    return old


def test_amounts_from_relate_match_the_old_rule_on_the_demo(g):
    """Random cited sets of every kind (payments, customs entries and their source rows, invoices, tax account entries,
    returns with reported payees, register rows), one to eight records each, plus none."""
    import random
    ids = lambda q: [r["i"] for r in g.rows(q)]  # noqa: E731
    pool = (ids("MATCH (n:Payment) RETURN n.id AS i") + ids("MATCH (n:Declaration) RETURN n.id AS i")
            + ids("MATCH (n:Invoice) RETURN n.id AS i") + ids("MATCH (n:LedgerEntry) RETURN n.id AS i")
            + ids("MATCH (n:Return)-[x:REPORTS_PAYEE]->() RETURN n.id AS i")
            + ids("MATCH (n:Return) RETURN n.id AS i LIMIT 20")
            + ids("MATCH ()-[x]->() WHERE x.sourcePk IS NOT NULL RETURN DISTINCT x.sourcePk AS i LIMIT 200")
            + ["NV-T-047", "nothing-here"])
    rnd = random.Random(7)
    floor = g.params["floor"]
    _same(g, [], floor)
    for _ in range(150):
        refs = F.within(rnd.sample(pool, rnd.randint(1, 8)))
        _same(g, refs, rnd.choice([floor, None]))
    # payments that go back and forth between two firms, and the customs entries beside them
    pays = ids("MATCH (n:Payment) RETURN n.id AS i")
    for k in range(0, len(pays) - 6, 3):
        _same(g, pays[k:k + 6] + ["CUS-00035"], floor)


def test_amounts_from_relate_edge_cases():
    """Unheld accounts, a payment with no amount, register rows, an office peer price kept as JSON, broken JSON."""
    import relate
    db = relate.connect(":memory:")
    db.execute("""CREATE (a:BankAccount {id: 'A1'}), (b:BankAccount {id: 'A2'}), (c:BankAccount {id: 'A3'}),
        (f:Taxpayer {id: 'T1', label: 'One'})-[:HOLDS]->(a), (h:Taxpayer {id: 'T2', label: 'Two'})-[:HOLDS]->(b),
        (p1:Payment {id: 'P1', amount: 100.0, valueDate: '2025-01-01'})-[:PAID_FROM]->(a), (p1)-[:PAID_TO]->(b),
        (p2:Payment {id: 'P2', amount: 40.5})-[:PAID_FROM]->(b), (p2)-[:PAID_TO]->(a),
        (p3:Payment {id: 'P3', amount: 7.25})-[:PAID_FROM]->(c), (p3)-[:PAID_TO]->(a),
        (p4:Payment {id: 'P4'})-[:PAID_FROM]->(a), (p4)-[:PAID_TO]->(c),
        (p5:Payment {id: 'P5', amount: 9.0})-[:PAID_FROM]->(a),
        (d:Declaration {id: 'D1', customsValue: 300.0, unitValue: 3.0, units: 100}),
        (e:Declaration {id: 'D2', customsValue: 50.0}),
        (l1:LedgerEntry {id: 'L1', assessed: 80.0, paid: 20.0}), (l2:LedgerEntry {id: 'L2', assessed: 10.0}),
        (s:Setting {id: 'S1', key: 'peer-price:8471', value: '{"hs": "8471", "median": 12.5}'}),
        (s2:Setting {id: 'S2', key: 'peer-price:x', value: 'not json'}),
        (f)-[:OWNS {sourcePk: 'reg:1', amount: 55.0, sharePct: 60}]->(h),
        (:GraphMeta {windowFrom: '2025-01-01', windowTo: '2025-12-31', floor: 50000})""")
    from agent.graph import Graph as G
    g = G.on(db)
    every = ["P1", "P2", "P3", "P4", "P5", "D1", "D2", "L1", "L2", "S1", "S2", "reg:1"]
    import itertools
    for n in (1, 2, 3):
        for refs in itertools.combinations(every, n):
            _same(g, list(refs), 500)
    got = _same(g, every, None)
    assert got[12.5].startswith("the office's median value per unit for HS 8471")
    assert got[52.25] == "the cited payments leave a difference of"
