"""Every claim's facts checked against the records it cites (step 4w).

A line in the brief may state facts: an amount, a date, who paid whom, who directs or owns which firm, how many records.
Citing real records is not enough: "paid 900,000 XTS" citing a real payment of 114,715 XTS is still wrong. Each fact is
tested against the cards of the line's own cited records (Graph.cards, opened in Relate), and a line with a fact that
does not match is dropped with the reason in plain words ("says 900,000 XTS; the records show 114,715 XTS").

Facts come from two places:
- the agent's structured `facts` on each line (the SYSTEM prompt asks for them):
    {"kind": "amount", "xts": 278721}
    {"kind": "date", "date": "2025-06-10"}
    {"kind": "paid", "from": "NV-T-047", "to": "NV-T-048"}
    {"kind": "directs" | "owns", "who": "NV-P-047", "firm": "NV-T-047", "pct": 60}   (pct only for owns, optional)
    {"kind": "count", "n": 6, "of": "payments"}
- the line's own words: every "N XTS" amount and every YYYY-MM-DD date in the text, so a number the officer reads is
  checked even when the agent declared no fact for it.

An amount matches when it is within 1% (rounding) of a value the cited records give: one record's amount, customs value,
unit value or unpaid tax; the total of the cited payments (all, by payer and payee, into or out of one party, and what
stayed); the total customs value, invoices or unpaid tax; the gap between payments and customs value; or the checks'
money floor. A date matches when a cited record carries it (a return's period counts by its first and last day).

The amounts come from Relate: agent/facts.cypher, run on the line's cited ids (step 4zt part 5). Python keeps reading
numbers and dates out of the line's words, the 1% match, the office's peer prices (JSON in a Setting) and the wording.
"""

import datetime as dt
import json
import pathlib
import re

from checks.findings import text as cypher_text

FACTS = pathlib.Path(__file__).with_name("facts.cypher")   # the amounts the cited records give
TOL = 0.01                  # amounts within 1% count as the same (the agent rounds)
DATE_KEYS = ("valueDate", "dateRegistered", "issueDate", "filedAt", "regDate", "validFrom")

AMOUNT_RE = re.compile(r"(?<![\w.])(\d{1,3}(?:,\d{3})+|\d+)(?:\.(\d+))?\s*(million|m|thousand|k)?\s*XTS\b", re.I)
DATE_RE = re.compile(r"\b(\d{4}-\d{2}-\d{2})\b")
SCALE = {"million": 1e6, "m": 1e6, "thousand": 1e3, "k": 1e3}

KIND_OF = {"payment": "Payment", "declaration": "Declaration", "customs": "Declaration", "invoice": "Invoice",
           "return": "Return", "ledger": "LedgerEntry", "register": "Register row", "row": "Register row"}


def xts(v):
    """234616.13 -> '234,616 XTS'."""
    return f"{int(v):,} XTS" if abs(v) >= 10 else f"{v:,.2f} XTS"


def period_ends(p):
    """A return's period (YYYYMM) as the first and last day of that month: "the return for the period ending
    2025-12-31" names the period, not the day it was filed."""
    try:
        y, m = divmod(int(p), 100)
        first = dt.date(y, m, 1)
    except (TypeError, ValueError):
        return []
    last = (first.replace(day=28) + dt.timedelta(days=4)).replace(day=1) - dt.timedelta(days=1)
    return [first.isoformat(), last.isoformat()]


def text_facts(text):
    """The amounts and dates the officer reads in a line, as facts."""
    out = []
    for m in AMOUNT_RE.finditer(text or ""):
        v = float(m.group(1).replace(",", "") + ("." + m.group(2) if m.group(2) else ""))
        v *= SCALE.get((m.group(3) or "").lower(), 1)
        out.append({"kind": "amount", "xts": v, "said": m.group(0)})
    out += [{"kind": "date", "date": d} for d in DATE_RE.findall(text or "")]
    return out


def num(v):
    try:
        return float(str(v).replace(",", ""))
    except (TypeError, ValueError):
        return None


def amounts(g, ids, floor=None):
    """{amount: what it is}: every amount the cited records give, from agent/facts.cypher run on Relate (step 4zt
    part 5), first mention first. Python only reads the office's peer prices (kept as JSON in a Setting) and drops
    repeats and amounts that are not above zero."""
    vals = {}
    for r in g.rows(cypher_text(FACTS), {"ids": list(ids), "floor": floor}):
        v, what = r["value"], r["what"]
        if r.get("peer"):         # a peer price the office worked out, kept in the case copy (Ask, 4zp)
            try:
                kept = json.loads(r["peer"])
            except ValueError:
                kept = {}
            v, what = num(kept.get("median")), f"the office's median value per unit for HS {kept.get('hs')} is"
        if v is not None and v > 0:
            vals.setdefault(round(v, 2), what)
    return vals


class Records:
    """The cards of one line's cited records, and every amount and date they give."""

    def __init__(self, g, cards, refs, floor=None):
        self.cards = {r: cards[r] for r in refs if r in cards}
        self.kinds = {r: c["kind"] for r, c in self.cards.items()}
        self.pays = [c for c in self.cards.values() if c["kind"] == "Payment" and c.get("link")]
        self.rows = [c for c in self.cards.values() if c["kind"] == "Register row" and c.get("link")]
        self.amounts = amounts(g, refs, floor)
        self.dates = {str(c["values"][k])[:10] for c in self.cards.values() for k in DATE_KEYS if c["values"].get(k)}
        self.dates |= {d for c in self.cards.values() for d in period_ends(c["values"].get("period"))}

    def by(self, kind, key):
        return [v for c in self.cards.values() if c["kind"] == kind and (v := num(c["values"].get(key))) is not None]

    def headline(self):
        """What the records show, for a missed amount: the first total or single value found."""
        if not any(not w.startswith("the checks' money floor") for w in self.amounts.values()):
            return "the cited records carry no amount"
        v, what = next(iter(self.amounts.items()))
        if what.startswith(("one cited", "a cited")):
            return f"the records show {xts(v)}"
        return f"the cited tax account shows {xts(v)} unpaid" if what.endswith("unpaid") else f"{what} {xts(v)}"

    def check(self, f, name_of):
        """None when the fact matches the cited records, else the reason in plain words."""
        k = str(f.get("kind") or "").lower()
        if k == "amount":
            v = num(f.get("xts", f.get("value")))
            if v is None:
                return None
            if any(abs(v - c) <= max(1.0, TOL * c) for c in self.amounts):
                return None
            said = f.get("said") or xts(v)
            return f"says {said}; {self.headline()}"
        if k == "date":
            d = str(f.get("date") or "")[:10]
            if not d or d in self.dates:
                return None
            have = sorted(self.dates)
            return (f"says {d}; the cited records are dated {', '.join(have[:4])}{' …' if len(have) > 4 else ''}"
                    if have else f"says {d}; the cited records carry no date")
        if k == "paid":
            a, b = str(f.get("from") or ""), str(f.get("to") or "")
            # a party may be named by its id, its name or the bank account the payment left or reached
            same = lambda x, *keys: x.lower() in {str(k or "").lower() for k in keys} - {""}  # noqa: E731
            if any(same(a, c["link"]["from"], c["link"]["fromName"], c["link"].get("fromAccount"))
                   and same(b, c["link"]["to"], c["link"]["toName"], c["link"].get("toAccount")) for c in self.pays):
                return None
            if not self.pays:
                return f"says {name_of(a)} paid {name_of(b)}; the line cites no payment"
            seen = list(dict.fromkeys(f"{c['link']['fromName'] or c['link']['from']} to "
                                      f"{c['link']['toName'] or c['link']['to']}" for c in self.pays))
            return f"says {name_of(a)} paid {name_of(b)}; the cited payments go from {' and from '.join(seen[:3])}"
        if k in ("directs", "owns"):
            who, firm = str(f.get("who") or ""), str(f.get("firm") or "")
            hit = [c for c in self.rows if c["link"]["type"] == k.upper()
                   and who in (c["link"]["from"], c["link"]["fromName"]) and firm in (c["link"]["to"], c["link"]["toName"])]
            if not hit:
                rows = [f"{c['link']['fromName'] or c['link']['from']} {c['link']['type'].lower()} "
                        f"{c['link']['toName'] or c['link']['to']}" for c in self.rows]
                return (f"says {name_of(who)} {k} {name_of(firm)}; the cited register rows show "
                        f"{'; '.join(rows[:3])}" if rows else
                        f"says {name_of(who)} {k} {name_of(firm)}; the line cites no register row for it")
            pct = num(f.get("pct"))
            if pct is not None:
                have = [num(c["values"].get("sharePct")) for c in hit]
                if not any(h is not None and abs(h - pct) <= 0.5 for h in have):
                    return (f"says {name_of(who)} owns {pct:g}% of {name_of(firm)}; the register row shows "
                            f"{', '.join(f'{h:g}%' for h in have if h is not None) or 'no share'}")
            return None
        if k == "count":
            n = num(f.get("n"))
            of = str(f.get("of") or "").lower()
            kind = next((v for w, v in KIND_OF.items() if w in of), None)
            if n is None or kind is None:
                return None
            got = sum(1 for x in self.kinds.values() if x == kind or (kind == "Return" and x.endswith("Return")))
            if got == int(n):
                return None
            return f"says {int(n)} {of}; the line cites {got}"
        # a kind the check does not know cannot be checked, so the line is not shown (step 4zp)
        return f"states a fact of a kind the check does not know ({k or 'no kind'}), so it cannot be checked"


def within(refs):
    """The cited ids plus, for a source row such as customs:CUS-00035 (the record behind a link), the record it names,
    so its amounts and dates count too."""
    return list(dict.fromkeys(i for r in refs for i in ([str(r)] + ([str(r).split(":", 1)[1]] if ":" in str(r) else []))))


def check_lines(g, lines, floor=None):
    """Check the facts of every line (dicts with refs, and text or question, and maybe facts). Returns
    (results, n_facts): results[i] is None when line i's facts all match, else the first reason it fails."""
    refs = list(dict.fromkeys(r for x in lines for r in within(x.get("refs") or [])))
    cards = g.cards(refs) if refs else {}
    names = {}
    for c in cards.values():
        if c.get("link"):
            names[c["link"]["from"]] = c["link"]["fromName"]
            names[c["link"]["to"]] = c["link"]["toName"]
    name_of = lambda x: f"{names[x]} ({x})" if names.get(x) else x  # noqa: E731
    results, n = [], 0
    for x in lines:
        recs = Records(g, cards, within(x.get("refs") or []), floor)
        fs = [f for f in x.get("facts") or [] if isinstance(f, dict)]
        said = {round(num(f.get("xts", f.get("value"))) or 0) for f in fs if str(f.get("kind")).lower() == "amount"}
        fs += [f for f in text_facts(x.get("text") or x.get("question") or "")
               if not (f["kind"] == "amount" and round(f["xts"]) in said)]
        n += len(fs)
        results.append(next((why for f in fs if (why := recs.check(f, name_of))), None))
    return results, n


def demonstration(g, lines, floor=None):
    """A made-up claim that cites a real line's records but states the wrong amount, sent through the same check so the
    officer sees a wrong fact removed. Never part of the brief. None when no line cites a record with an amount."""
    refs = list(dict.fromkeys(r for x in lines for r in within(x.get("refs") or [])))
    cards = g.cards(refs) if refs else {}
    for x in lines:
        recs = Records(g, cards, within(x.get("refs") or []), floor)
        money = [r for r in x.get("refs") or [] if cards.get(r, {}).get("kind") in ("Payment", "Declaration",
                                                                                     "Invoice", "LedgerEntry")]
        if money and recs.amounts:
            wrong = round(next(iter(recs.amounts)) * 3.2, -3) or 900000
            kinds = [cards[r]["kind"] for r in money]
            k = max(set(kinds), key=kinds.count)
            n = kinds.count(k)
            text = {"Payment": f"The firms paid {wrong:,.0f} XTS in the {n} bank payment{'s' * (n != 1)} cited here.",
                    "Declaration": f"The goods were declared at {wrong:,.0f} XTS in the {n} customs "
                                   f"declaration{'s' * (n != 1)} cited here.",
                    "LedgerEntry": f"The firm left {wrong:,.0f} XTS of tax unpaid.",
                    "Invoice": f"The invoices cited here are for {wrong:,.0f} XTS."}[k]
            line = {"text": text, "refs": money}
            why = check_lines(g, [line], floor)[0][0]
            return {**line, "section": "findings", "reason": why} if why else None
    return None
