"""The second and third parts of the offline brief, from the checks that fired on a firm.

"What the firm may say": the lawful explanations a taxpayer could give for each pattern, labelled as possibilities,
each with the records that would bear it out or rule it out. "What to ask the firm": the questions and the documents
to request, ready to go into an information request. Every line cites the hit's own records of the kinds it is about,
so nothing reaches the request without a record.

{others} is the other firms on the hit, by name and id ("Zephyr Pharma (NV-T-048)"), or "the other firm".
"""

# check -> [(explanation, how the records would show it, record kinds to cite)]
MAY_SAY = {
    "R1": [("The payee is an ordinary vendor (software, a franchise, a licence) that many firms pay.",
            "the contracts would name the service, and unrelated firms would pay it too", ("ForeignParty", "Payment")),
           ("The firms belong to a group that was declared elsewhere.",
            "the related-party note behind these returns would name the payee", ("Return",))],
    "R2": [("The ownership stake was recorded after the year end.",
            "the register row's date would fall after the period of the declarations", ("Register row",)),
           ("The goods were bought at arm's length prices.",
            "the same goods from unrelated suppliers would cost about the same", ("Declaration",))],
    "R3": [("The clearing agent specialises in this trade, so unrelated importers use it.",
            "the agent would clear the same goods for many other importers", ("ClearingAgent",)),
           ("The supplier sells to the whole sector at one list price.",
            "the supplier's price list would match the unit prices declared", ("ForeignParty", "Declaration"))],
    "R4": [("The shared director is a professional nominee who sits on many boards and runs neither firm.",
            "the director's appointment letters and other board seats would show it", ("Register row",)),
           ("The firms are a group and leaving {others} off the return was an oversight.",
            "a corrected return would declare {others} as a related party", ("Register row",)),
           ("The payments were for ordinary goods or services at market prices.",
            "invoices and price lists would match the payments", ("Payment",))],
    "R5": [("The address is a shared office park, or their accountant's or agent's address.",
            "the lease or the agent's mandate would show who occupies it", ("Register row",)),
           ("The payments with {others} are ordinary trade between neighbours.",
            "invoices and delivery notes would match the payments", ("Payment",))],
    "R6": [("The payments are a declared group's cash pooling.",
            "a cash-pooling agreement would cover each payment", ("Payment",)),
           ("Goods were returned and the money refunded.",
            "credit notes and return notes would match the payments", ("Payment",))],
    "R7": [("The firm is a commission agent and keeps a fee.",
            "an agency agreement would set the fee kept", ("Payment",)),
           ("The firm is a declared group treasury company.",
            "the group's treasury agreement would name the payer and the payee", ("Payment",))],
    "R8": [("The business was lawfully restructured and the new firm took over the old one's debts.",
            "a transfer agreement would carry the unpaid tax over", ("Register row", "LedgerEntry")),
           ("The business was sold to a new owner at a fair price.",
            "a sale agreement and the price paid would show it", ("Register row",))],
    "R9": [("Freight and insurance were paid to the supplier on top of the customs value.",
            "freight and insurance bills would make up the difference", ("Declaration", "Payment")),
           ("Some payments were for a later shipment, or a part payment.",
            "the invoices quoted would show the dates and the amounts", ("Invoice", "Payment"))],
}

# check -> [(question, documents to request, record kinds to cite)]
ASK = {
    "R1": [("What did each payment to the foreign payee buy, and is the payee related to you or to {others}?",
            ("the contract or agreement with the payee", "the invoices for the payments listed",
             "your list of related parties for the year"), ("ForeignParty", "Payment"))],
    "R2": [("How were the prices of the goods bought from your foreign shareholder set?",
            ("the purchase contract and price list", "transfer-pricing documentation, if any",
             "the related-party note in your financial statements"), ("Declaration", "Register row"))],
    "R3": [("Do you share an owner, director or manager with {others}, and how was the price agreed with the supplier?",
            ("the supplier contract and price quotes", "the clearing agent's mandate",
             "your list of related parties for the year"), ("Declaration", "ClearingAgent"))],
    "R4": [("What is the shared director's role in your firm and in {others}, and what did the payments between you "
            "buy?", ("the contracts and invoices for the payments listed", "the board minutes approving them",
                     "your list of related parties for the year"), ("Register row", "Payment"))],
    "R5": [("Who occupies the address you share with {others}, and what were the payments between you for?",
            ("the lease or occupation agreement for the address", "the invoices for the payments listed",
             "your list of related parties for the year"), ("Register row", "Payment"))],
    "R6": [("What was each payment in the circle with {others} for?",
            ("the contracts and invoices for each payment listed", "any cash-pooling or group treasury agreement"),
           ("Payment",))],
    "R7": [("Who sent the money from abroad, who received it, and what was your part in it?",
            ("the agreements with the payer and the payee", "the invoices and the fee you kept",
             "the bank statements for the period"), ("Payment",))],
    "R8": [("Is your firm carrying on the business of {others}, and who will pay its unpaid tax?",
            ("the sale or transfer agreement for the business", "the list of assets, staff and customers moved",
             "the latest financial statements of {others}"), ("Register row", "LedgerEntry"))],
    "R9": [("What did the amount paid over the customs value buy?",
            ("the supplier invoices listed", "freight and insurance bills", "the payment instructions to the bank"),
           ("Invoice", "Payment", "Declaration"))],
}


def _pick(refs, kinds, cards):
    """The hit's records of these kinds, in the hit's order; all of them if none is of these kinds."""
    got = [r for r in refs if cards.get(r, {}).get("kind") in kinds]
    return got or list(refs)


def parts(g, tin, hits):
    """may_say and ask lines for one firm from the check hits on it. Every line cites records of the hit."""
    refs = [r for h in hits for r in h["refs"]]
    cards = g.cards(refs) if refs else {}
    ids = sorted({m for h in hits for m in h["members"]})
    names = {r["id"]: r["name"] for r in g.rows(
        "UNWIND $ids AS i MATCH (t:Taxpayer {id: i}) RETURN t.id AS id, t.label AS name", {"ids": ids})} if ids else {}
    may_say, ask = [], []
    for h in hits:
        others = [m for m in h["members"] if m != tin]
        who = " and ".join(f"{names.get(m, m)} ({m})" for m in others) or "the other firm"
        for text, test, kinds in MAY_SAY.get(h["check"], []):
            may_say.append({"text": f"{text.format(others=who)} If so, {test.format(others=who)}.",
                            "refs": _pick(h["refs"], kinds, cards), "check": h["check"]})
        for q, docs, kinds in ASK.get(h["check"], []):
            ask.append({"question": q.format(others=who), "documents": [d.format(others=who) for d in docs],
                        "refs": _pick(h["refs"], kinds, cards), "check": h["check"]})
    return may_say, ask


LETTER_BLOCKS = "judges"  # a question that breaks this writing rule stays out of the request (4zs; web/src/letter.ts)


def judged(b):
    """Indexes of the brief's "ask" lines that the writing check in Relate marked as judging the firm."""
    hits = ((b.get("trace") or {}).get("writing") or {}).get("hits") or []
    return {h["index"] for h in hits if h.get("section") == "ask" and h.get("rule") == LETTER_BLOCKS}


def request_text(b, name, tin):
    """The "What to ask the firm" part as plain text for an information request. A question the writing check marked
    as judging the firm is left out: the request leaves the office and stays neutral."""
    out = [f"Information request to {name} ({tin})", "",
           "Please answer the questions below and send the documents listed.", ""]
    off = judged(b)
    keep = [a for i, a in enumerate(b.get("ask") or []) if i not in off]
    for i, a in enumerate(keep, 1):
        out.append(f"{i}. {a['question']}")
        out.append(f"   Records concerned: {', '.join(a['refs'])}")
        for d in a.get("documents") or []:
            out.append(f"   - {d}")
        out.append("")
    return "\n".join(out).rstrip() + "\n"
