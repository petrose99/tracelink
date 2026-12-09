"""Group cases, the worklist, case files and the relationship answers, from the check hits on the Relate store.

One group case per set of members: the hits of every check whose members are exactly that set. A hit on one firm is
that firm's own case (a firm row on the worklist); a hit on two or more is a group case (ref = member refs joined
by +). Grouping and routing run in Relate (checks/findings.py writes the hits as Finding nodes, checks/worklist.cypher reads
the cases): cases ordered by the biggest amount behind them, the first SLOTS asked this month ("slot"), the rest wait
("queued"). Each case is asked of one member, the addressee: the one with the most money on the pattern.
"""

import pathlib

from checks import findings as F
from checks import run as C

from . import records as R

MATCH_DEMO = (pathlib.Path(__file__).with_name("match_demo.cypher")).read_text()

SLOTS = 5
STATUS_LABEL = {"slot": "Contact this month", "queued": "Waits for a slot"}

# Why each pattern matters and what to rule out first (shown with the check's name on the case page).
ASKS = {
    "R1": ("Firms paying the same foreign party may share an owner without saying so. Is the payee related to them, "
           "and what is each payment for?",
           ["a common software, franchise or licence vendor", "a shared foreign supplier paid through its own account",
            "a declared group"]),
    "R2": ("A foreign party owns the importer and ships it goods, yet its income tax return declares no related party. "
           "Are the import prices set at arm's length?",
           ["an ownership stake recorded after the year end", "a declared group"]),
    "R3": ("Importers buying the same goods from one supplier, through one agent, at nearly one price may be one "
           "business or related. Are they?",
           ["an agent who specialises in one trade", "one supplier serving a whole sector"]),
    "R4": ("One person directs firms that trade with each other, and neither declares the other. Are their prices set "
           "at arm's length?",
           ["a professional nominee director (weak alone)", "a declared group"]),
    "R5": ("Firms that trade with each other share an address or a bank account. Are they one business or related?",
           ["a shared office park", "an accountant's or agent's address", "a declared group"]),
    "R6": ("Money went round in a circle back to where it started. What was each leg for?",
           ["declared group cash pooling", "a genuine return of goods"]),
    "R7": ("Money came in from abroad and went straight out again, with little kept. What is the firm's part in it, "
           "and for whom?",
           ["a commission agent", "a declared treasury company"]),
    "R8": ("A new firm took over from one that stopped filing and left tax unpaid. Is it the same business carrying on?",
           ["a lawful restructuring", "a sale of the business to a new owner"]),
    "R9": ("The bank paid far more than the customs value of the same goods. What was the extra paid for?",
           ["freight and insurance", "timing between shipment and payment", "a part payment"]),
}

# The sources each check reads (all held in this world): the data-gap list.
NEEDS = {
    "R1": [("bank", "bank payments"), ("returns", "withholding and company income tax returns")],
    "R2": [("register", "company register (owners)"), ("customs", "customs declarations"),
           ("returns", "company income tax returns")],
    "R3": [("customs", "customs declarations (importer, supplier, clearing agent)")],
    "R4": [("register", "company register (directors)"), ("bank", "bank payments"),
           ("returns", "company income tax returns")],
    "R5": [("register", "taxpayer register (addresses) and bank account register"), ("bank", "bank payments")],
    "R6": [("bank", "bank payments")],
    "R7": [("bank", "bank payments")],
    "R8": [("register", "company register (directors, registration dates)"), ("returns", "tax returns"),
           ("ledger", "taxpayer account")],
    "R9": [("customs", "customs declarations"), ("invoice", "invoices"), ("bank", "bank payments")],
}



class Cases:
    def __init__(self, db, hits, check_ids):
        self.db = db
        self.hits = hits
        self.names = {}
        for h in hits:
            self.names.setdefault(h["check"], h["title"])
        for iid, title in check_ids.items():
            self.names.setdefault(iid, title)
        self.taxpayers = {r["id"]: r for r in (dict(x) for x in db.execute(
            "MATCH (t:Taxpayer) RETURN t.id AS id, t.label AS name, t.sector AS sector, t.status AS status"))}
        self.rec = R.lookup(db, [x for h in hits for x in h["refs"]])
        # Each party's name as the drawing shows it (its label in the store), so the case page says "Corvid Industrial",
        # not "FP-corvidindustrial".
        self.party_names = {r["id"]: r["name"] for r in (dict(x) for x in db.execute(
            "MATCH (n) WHERE (n:Taxpayer OR n:ForeignParty OR n:ClearingAgent OR n:Person) AND n.label IS NOT NULL "
            "RETURN n.id AS id, n.label AS name"))}
        self.params = C.params(db)
        self.groups = self._groups()
        self.by_key = {g["key"]: g for g in self.groups}
        self.cases = self._cases()
        self.rows = self._rows()
        self.meta = self._meta()

    # ---------- group cases ----------
    def _groups(self):
        """The cases, grouped and ordered by Relate: the hits go in as Finding nodes (checks/findings.py) and
        checks/worklist.cypher returns one row per case in queue order. Only the reason's wording is made here."""
        self.findings = F.graph(self.hits, self.rec)
        by_id = {F.fid(h): h for h in self.hits}
        out = []
        for r in F.worklist(self.findings, SLOTS):
            hs = [by_id[x] for x in r["findings"]]
            out.append({"key": r["key"], "members": [m["id"] for m in r["members"]],
                        "amount": {m["id"]: m["amount"] for m in r["members"]}, "addressee": r["addressee"],
                        "hits": hs, "lead": r["lead"], "value": r["value"], "position": r["position"],
                        "status": r["status"], "part": r["part"], "prepare": list(r["prepare"])})
        for g in out:
            i = g["position"]
            names = ", ".join(f"{h['check']} ({self.names[h['check']]})" for h in g["hits"])
            g["reason"] = (f"Case on {names}: queue position {i}, "
                           + (f"within this month's {SLOTS} relationship slots." if g["status"] == "slot"
                              else f"beyond this month's {SLOTS} relationship slots: waits for next month."))
        return out

    def proof(self, h):
        return {"claim": f"{self.names[h['check']]}: {', '.join(h['members'])}", "calc": h["why"],
                "records": len(h["refs"]), "value": h["value"],
                "sources": [R.rel_source(self.rec[x]) for x in h["refs"]]}

    def group_answer(self, g, full=True):
        """The API's RelGroup."""
        out = {"key": g["key"], "checks": [{"id": h["check"], "name": self.names[h["check"]]} for h in g["hits"]],
               "lead": g["lead"], "addressee": g["addressee"], "nMembers": len(g["members"]),
               "members": [{"id": m, "amount": g["amount"][m], "addressee": m == g["addressee"]} for m in g["members"]],
               "status": g["status"], "statusLabel": STATUS_LABEL[g["status"]], "slot": g["status"] == "slot",
               "drawn": False, "position": g["position"], "reason": g["reason"]}
        if full:
            for c, h in zip(out["checks"], g["hits"]):
                c["proof"] = self.proof(h)
            out["outcomes"] = []
        return out

    def groups_of(self, tin):
        return [g for g in self.groups if tin in g["members"]]

    def case_of(self, tin):
        """The worklist case a firm is on (its first, in worklist order), or None."""
        return next((g["key"] for g in self.groups if tin in g["members"]), None)

    def fired(self, tin):
        return sorted({h["check"] for h in self.hits if tin in h["members"]}, key=lambda i: int(i[1:]))

    def data_gaps(self):
        return [{"id": iid, "name": self.names[iid], "checkable": True,
                 "needs": [{"source": s, "label": lab, "held": True} for s, lab in NEEDS.get(iid, [])]}
                for iid in sorted(self.names, key=lambda i: int(i[1:]))]

    def relationships(self, tin):
        return {"ref": tin, "groups": [self.group_answer(g) for g in self.groups_of(tin)], "questions": [],
                "matches": [], "dataGaps": self.data_gaps()}

    # ---------- the export ----------
    def hit(self, h):
        return {"id": h["check"], "value": h["value"], "atStake": 0, "detail": h["why"], "lawful": None, "note": None,
                "claim": f"{self.names[h['check']]}: {', '.join(h['members'])}", "calc": h["why"],
                "refsTotal": len(h["refs"]), "refs": [R.proof_ref(self.rec[x]) for x in h["refs"]],
                "cypher": C.cypher_of(h["check"], self.params, h["members"])}

    def names_of(self, c):
        """{id: name} for the case's firms and every party its records name (payer, payee, holder)."""
        ids = {m["ref"] for m in c.get("members") or []} | set(c["ref"].split("+"))
        for h in c["hits"]:
            for r in h["refs"]:
                ids |= {v for k, _, v in r["c"] if k in ("party", "paid to", "holder") and isinstance(v, str)}
        return {i: self.party_names[i] for i in sorted(ids) if i in self.party_names}

    @staticmethod
    def _base(ref, sector):
        return {"ref": ref, "rank": None, "isic": "", "sector": sector or "Not recorded", "fmcg": False,
                "atStake": 0, "lever": "info_request", "leverBase": None, "demo": None, "problems": [],
                "lane": "group", "auditEligible": False, "group": None, "side": [], "clear": [], "clearNotes": [],
                "notCheckable": []}

    def _cases(self):
        cases = {}
        for g in self.groups:
            if len(g["members"]) < 2:
                continue
            c = self._base(g["key"], None)
            c.update({"top": g["lead"], "why": g["reason"], "kind": "group", "rel": [h["check"] for h in g["hits"]],
                      "members": [{"ref": m, "amount": g["amount"][m], "addressee": m == g["addressee"]}
                                  for m in g["members"]],
                      "addressee": g["addressee"], "relStatus": g["status"], "relPos": g["position"],
                      "relPart": g["part"], "relPrepare": g["prepare"], "hits": [self.hit(h) for h in g["hits"]]})
            cases[c["ref"]] = c
        for tin in sorted({m for g in self.groups for m in g["members"]}):
            gs = self.groups_of(tin)
            own = next((g for g in gs if g["members"] == [tin]), None)
            hs = sorted((h for g in gs for h in g["hits"]), key=lambda h: (-h["value"], h["check"]))
            c = self._base(tin, self.taxpayers.get(tin, {}).get("sector"))
            c.update({"top": hs[0]["check"] if own else None, "why": " ".join(g["reason"] for g in gs),
                      "kind": "firm", "rel": sorted({h["check"] for h in hs}, key=lambda i: int(i[1:])),
                      "groups": [g["key"] for g in gs if len(g["members"]) > 1],
                      "hits": [self.hit(h) for h in hs]})
            prep = sorted({x for g in gs for x in g["prepare"]}, key=lambda i: int(i[1:]))
            c.update({"relPart": "prepare" if prep else "decide", "relPrepare": prep})
            if own:
                c.update({"addressee": tin, "relStatus": own["status"], "relPos": own["position"]})
            cases[tin] = c
        ordinary = self.ordinary()
        if ordinary:
            c = self._base(ordinary, self.taxpayers[ordinary].get("sector"))
            c.update({"lever": "no_action", "lane": None, "top": None, "demo": "ordinary",
                      "why": "no relationship check fired on this firm", "kind": "firm", "rel": [], "hits": []})
            cases[ordinary] = c
        lk = self.linkage_demo()
        if lk and lk["firm"] not in cases:
            c = self._base(lk["firm"], self.taxpayers[lk["firm"]].get("sector"))
            c.update({"lever": "no_action", "lane": None, "top": None, "demo": "linkage",
                      "why": "no relationship check fired on this firm; record linkage suggests two register entries "
                             "may be one person", "kind": "firm", "rel": [], "hits": []})
            cases[lk["firm"]] = c
        for c in cases.values():
            c["names"] = self.names_of(c)
            if c["kind"] == "firm":
                c["name"] = self.party_names.get(c["ref"])
        return cases

    def linkage_demo(self):
        """The firm to open for the record-linkage demo (tracelink/match_demo.cypher), or None without linkage."""
        if not hasattr(self, "_linkage_demo"):
            try:
                r = [dict(x) for x in self.db.execute(MATCH_DEMO)]
            except Exception:   # noqa: BLE001 - a store without record linkage
                r = []
            self._linkage_demo = r[0] if r and r[0]["firm"] in self.taxpayers else None
        return self._linkage_demo

    def ordinary(self):
        """The first active firm no check fired on and no other firm shares a director, address or account with."""
        hit = {m for h in self.hits for m in h["members"]}
        linked = {r["id"] for r in (dict(x) for x in self.db.execute(
            "MATCH (t:Taxpayer)-[:SHARES_DIRECTOR|SHARES_ADDRESS|SHARES_ACCOUNT]-() RETURN DISTINCT t.id AS id"))}
        return next((t for t in sorted(self.taxpayers) if t not in hit and t not in linked
                     and self.taxpayers[t].get("status") == "active"), None)

    def _rows(self):
        rows = []
        for g in self.groups:
            group = len(g["members"]) > 1
            ref = g["key"]
            sector = None if group else self.taxpayers.get(ref, {}).get("sector")
            r = {"ref": ref, "rank": None, "isic": "", "sector": sector or "Not recorded", "fmcg": False,
                 "atStake": 0, "lever": "info_request", "lane": "group", "auditEligible": False, "demo": None,
                 "problems": [], "checks": [], "lawful": [], "group": False, "top": g["lead"],
                 "topDetail": g["hits"][0]["why"], "dataFix": False, "side": [], "q": {},
                 "kind": "group" if group else "firm", "rel": [h["check"] for h in g["hits"]],
                 "relStatus": g["status"], "relPos": g["position"], "relPart": g["part"], "relPrepare": g["prepare"]}
            if group:
                r.update({"members": g["members"], "addressee": g["addressee"]})
            rows.append(r)
        return rows

    def _meta(self):
        rel = {}
        for iid in sorted(self.names, key=lambda i: int(i[1:])):
            asks, rule_out = ASKS.get(iid, (None, []))
            gs = [g for g in self.groups if any(h["check"] == iid for h in g["hits"])]
            firms = {m for g in gs for m in g["members"]}
            rel[iid] = {"name": self.names[iid], "asks": asks, "ruleOut": rule_out, "checkable": True, "needs": None,
                        "filers": len(firms), "groups": len(gs), "onCases": len(gs)}
        status = {}
        for g in self.groups:
            status[g["status"]] = status.get(g["status"], 0) + 1
        ordinary = self.ordinary()
        return {
            "source": "synthetic", "build": "relate",
            "label": "Norvale, a made-up country. Every firm (NV-), person and amount (XTS) is invented; not real data.",
            "filers": len(self.taxpayers), "cases": len(self.cases),
            "demo": {**({"ordinary": ordinary} if ordinary else {}),
                     **({"linkage": self.linkage_demo()["firm"]} if self.linkage_demo() else {})},
            "linkageDemo": self.linkage_demo(),
            "relChecks": rel,
            "groups": {"cases": len(self.groups), "firms": len({m for g in self.groups for m in g["members"]}),
                       "status": status},
        }
