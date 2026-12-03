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
