"""The officer decides on the agent's guesses; the agent must listen.

Each guess on a case copy (tracelink/guesses.py) is shown with the records it rests on and a "why not": what in the
copy argues against it (each firm has its own tax number and files its own returns, a different address, a namesake).
The officer accepts or rejects it with a one-line reason. Accept needs every cited record opened first.

Decisions go to an append-only review ledger, `cases/ledger.jsonl`, one JSON line each: who, when, the case, the
guess, the records it rests on with their versions, the decision and the reason. Lines are only ever added.

A rejection is a fact about two records ("NV-T-047 is not NV-T-048", "NV-P-047 does not direct NV-T-052"), never a
flag on a person, and it is kept in Relate as a link between them: (a)-[:NOT_SAME]->(b) or (a)-[:NOT_LINKED {type}]->(b),
with who, when, the case and the reason on the link (step 4zt part 3). The office's review file, cases/review.rl, holds
every rejection (`ReviewGraph`, one thread owns it); `carry()` copies them into a case copy, and
`guesses.check_guess` asks the copy with review/ruled-out.cypher before a guess is stored: a row means the guess is
refused in code with the officer's own reason. No prompt line does this. cases/ledger.jsonl stays as the audit log.

Before a decision is written, the cited records are read again from the office store. If one changed or is gone
since the copy was made, the decision waits: the page says "records changed since the copy" and offers "Get changes"
(the copy is made again from the office store, its guesses kept).
"""

import datetime as dt
import hashlib
import json
import pathlib
import threading
from concurrent.futures import ThreadPoolExecutor

import relate

from checks.findings import text as cypher_text

from world.generate import DERIVE

REASON_MAX = 240
OFFICER_MAX = 60
DEFAULT_OFFICER = "officer on this computer"


def _rows(db, q, p=None):
    return [dict(r) for r in db.execute(q, p or {})]


def _plain(v):
    """A value as text the same way on every engine (dates, numbers, lists), for a record's version."""
    if isinstance(v, (list, tuple)):
        return [_plain(x) for x in v]
    if isinstance(v, bool) or v is None or isinstance(v, str):
        return v
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v)


PULL_STAMPS = ("pulledFrom", "pulledAt", "pulledSha256")


def versions(db, refs):
    """{ref: version or None}: a short fingerprint of each cited record as the store holds it now (a node's values,
    or for a register row the link it stands for: its type, both ends and its values). None = not in the store.
    The stamps a copy puts on a record it pulled in (pulledFrom, pulledAt, pulledSha256) are left out: they say where
    the copy got the record, not what the record says, so a pulled record matches the office's own."""
    refs = list(dict.fromkeys(refs))
    out = {r: None for r in refs}
    for r in _rows(db, "UNWIND $ids AS i MATCH (n {id: i}) RETURN n.id AS id, properties(n) AS p", {"ids": refs}):
        out[r["id"]] = {"p": {k: v for k, v in dict(r["p"]).items() if k not in PULL_STAMPS}}
    rest = [i for i in refs if out[i] is None]
    if rest:
        for r in _rows(db, "UNWIND $ids AS i MATCH (a)-[x]->(b) WHERE x.sourcePk = i AND NOT type(x) IN $d "
                           "RETURN x.sourcePk AS id, type(x) AS t, a.id AS a, b.id AS b, properties(x) AS p",
                       {"ids": rest, "d": list(DERIVE)}):
            out[r["id"]] = {**(out[r["id"]] or {}), r["t"] + ":" + str(r["a"]) + ">" + str(r["b"]): r["p"]}
    for k, v in out.items():
        if v is not None:
            plain = {kk: ({x: _plain(y) for x, y in dict(vv).items()} if isinstance(vv, dict) else _plain(vv))
                     for kk, vv in v.items()}
            out[k] = hashlib.sha256(json.dumps(plain, sort_keys=True, separators=(",", ":")).encode()).hexdigest()[:16]
    return out


def cards(db, refs):
    """{ref: {kind, values} or {kind: 'Register row', link: {...}}}: what the officer opens before deciding."""
    refs = list(dict.fromkeys(refs))
    out = {}
    for r in _rows(db, "UNWIND $ids AS i MATCH (n {id: i}) RETURN n.id AS id, labels(n) AS l, properties(n) AS p",
                   {"ids": refs}):
        out[r["id"]] = {"kind": (r["l"] or ["Record"])[-1] if len(r["l"] or []) > 1 else (r["l"] or ["Record"])[0],
                        "values": {k: _plain(v) for k, v in sorted(dict(r["p"]).items()) if k != "id"}}
    rest = [i for i in refs if i not in out]
    if rest:
        for r in _rows(db, "UNWIND $ids AS i MATCH (a)-[x]->(b) WHERE x.sourcePk = i RETURN x.sourcePk AS id, "
                           "type(x) AS t, a.id AS a, a.label AS an, b.id AS b, b.label AS bn", {"ids": rest}):
            out.setdefault(r["id"], {"kind": "Register row", "values": {}, "links": []})["links"].append(
                {"type": r["t"], "from": r["a"], "fromName": r["an"], "to": r["b"], "toName": r["bn"]})
    for c in out.values():
        if "links" in c:
            c["links"].sort(key=lambda x: (x["type"], str(x["from"]), str(x["to"])))
    return {i: out[i] for i in refs if i in out}


# ---------- why not: what in the copy argues against a guess ----------

WHY_NOT = pathlib.Path(__file__).resolve().parent.parent / "review" / "why-not"   # one .cypher file per reason
NOTHING = "Nothing in the copy argues against it; the records only hint at it."


def why_not_files():
    """The reasons, in the order the officer reads them: [(name, query)], same list as the browser gets."""
    return [(f.stem, cypher_text(f)) for f in sorted(WHY_NOT.glob("*.cypher"))]


def why_not_params(g):
    return {"kind": g["kind"], "type": g.get("type") if g["kind"] == "link" else None, "a": g["a"], "b": g["b"],
            "an": g.get("aName") or g["a"], "bn": g.get("bName") or g["b"]}


def why_not_lines(db, g):
    """[(file name, line)]: each file in review/why-not/ run on the case copy (step 4zt part 4); a row is a line.
    Reads only. The browser runs the same files (web/src/relate/review.ts)."""
    p = why_not_params(g)
    return [(n, r["line"]) for n, q in why_not_files() for r in _rows(db, q, p) if r.get("line")]


def why_not(db, g):
    """Plain lines saying what in the case copy argues against guess g, or one line saying nothing does."""
    return [x for _, x in why_not_lines(db, g)] or [NOTHING]


def why_not_shown(db, gs):
    """Fill each guess's whyNot and whyNotFrom (the files its lines came from) and return {file: query} for those
    files, for "Show the Cypher" on the case page."""
    used = set()
    for g in gs:
        got = why_not_lines(db, g)
        g["whyNot"] = [x for _, x in got] or [NOTHING]
        g["whyNotFrom"] = list(dict.fromkeys(n for n, _ in got))
        used.update(g["whyNotFrom"])
    return {n: q for n, q in why_not_files() if n in used}


# ---------- the ledger ----------

def pair(kind, type_, a, b):
    """The two records a decision is about, as a key: unordered for 'same', ordered with the type for a link."""
    return ("same", None, *sorted((a, b))) if kind == "same" else ("link", type_, a, b)


def ruling(e):
    """A rejection in words, as a fact about two records."""
    if e["kind"] == "same":
        return f"{e['a']} is not {e['b']}"
    verb = {"DIRECTS": "does not direct", "OWNS": "does not own part of", "HOLDS": "does not hold",
            "LOCATED_AT": "is not at"}.get(e.get("type"), "is not linked to")
    return f"{e['a']} {verb} {e['b']}"


class Ledger:
    """cases/ledger.jsonl: one decision per line, appended only. Safe across the server's threads."""

    def __init__(self, path):
        self.path = pathlib.Path(path)
        self.lock = threading.Lock()

    def entries(self):
        if not self.path.is_file():
            return []
        with self.lock:
            text = self.path.read_text()
        return [json.loads(x) for x in text.splitlines() if x.strip()]

    def rejections(self):
        return [e for e in self.entries() if e.get("decision") == "reject"]

    def append(self, entry):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.lock, self.path.open("a") as f:
            f.write(json.dumps(entry, sort_keys=True, separators=(",", ":")) + "\n")
        return entry


# ---------- rejections as links in Relate (step 4zt part 3) ----------

HERE = pathlib.Path(__file__).resolve().parent.parent / "review"
RULED_OUT = HERE / "ruled-out.cypher"      # the propose tools' block, run on the case copy
CARRY = HERE / "carry.cypher"              # rejections into a case copy, between its own records
RULE_OUT = HERE / "rule-out.cypher"        # a rejection into the office's review file
REJECTIONS = HERE / "rejections.cypher"    # every rejection in the review file, oldest first


def carry_rows(rejected):
    """The rejections among ledger lines (or review-file rows) as the rows the write queries take, in their order."""
    out = []
    for e in rejected or []:
        if e.get("decision", "reject") != "reject":
            continue
        out.append({"kind": e["kind"], "type": e.get("type") if e["kind"] == "link" else None, "a": e["a"],
                    "b": e["b"], "case": e.get("case"), "at": e.get("at") or "", "reason": e.get("reason"),
                    "officer": e.get("officer"), "guessId": e.get("guessId") or f"{e.get('case')}:{e['a']}:{e['b']}",
                    "seq": e.get("seq", len(out))})
    return out


def carry(db, rejected):
    """Copy the rejections into a case copy, as links between its records (both ends must be in the copy)."""
    rows = carry_rows(rejected)
    if rows:
        db.execute(cypher_text(CARRY), {"rows": rows})
        db.flush()
    return len(rows)


def ruled_out(db, kind, type_, a, b):
    """The officer's rejection of this same guess, read from the links in the case copy, or None."""
    got = _rows(db, cypher_text(RULED_OUT), {"kind": kind, "type": type_ if kind == "link" else None, "a": a, "b": b})
    return got[0] if got else None


class ReviewGraph:
    """cases/review.rl: every officer rejection, on any case, as a NOT_SAME or NOT_LINKED link between two records
    kept by id. One thread owns the file (Relate allows one writer). It is made again from the ledger when the two
    disagree (the ledger is the audit log; a missing or older review file is rebuilt when first opened). Opened on
    first use, so a server that never decides or proposes (the static-site build) leaves the file alone."""

    def __init__(self, path, ledger):
        self.path, self.ledger = pathlib.Path(path), ledger
        self.pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="relate-review")
        self._db = None

    @property
    def db(self):       # only ever called on the review thread
        if self._db is None:
            self._db = self._open()
        return self._db

    def _open(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        db = relate.connect(str(self.path))
        want = carry_rows(self.ledger.rejections())
        have = _rows(db, "MATCH ()-[r:NOT_SAME|NOT_LINKED]->() RETURN count(r) AS n")[0]["n"]
        if have != len(want):
            db.execute("MATCH (n) DETACH DELETE n")
            if want:
                db.execute(cypher_text(RULE_OUT), {"rows": want})
            db.flush()
        return db

    def add(self, entry):
        """Write one rejection (a ledger line) into the review file."""
        def go():
            n = _rows(self.db, "MATCH ()-[r:NOT_SAME|NOT_LINKED]->() RETURN count(r) AS n")[0]["n"]
            self.db.execute(cypher_text(RULE_OUT), {"rows": [{**carry_rows([entry])[0], "seq": n}]})
            self.db.flush()
        if entry.get("decision") == "reject":
            self.pool.submit(go).result()

    def rejections(self):
        return self.pool.submit(lambda: _rows(self.db, cypher_text(REJECTIONS))).result()

    def close(self):
        if self._db is not None:
            self.pool.submit(self._db.close).result()
            self._db = None
        self.pool.shutdown()


def refusal(e):
    """What the propose tool returns when an officer has already ruled the guess out."""
    return (f"an officer ruled this out on case {e['case']} ({e['at'][:10]}): {ruling(e)}. "
            f"Their reason: {e['reason']}")


def check_decision(guess, decision, reason, seen, officer):
    """The decision as it would be written, or ValueError in plain words."""
    if decision not in ("accept", "reject"):
        raise ValueError("decide accept or reject")
    reason = " ".join(str(reason or "").split())
    if not reason:
        raise ValueError("give a one-line reason")
    if len(reason) > REASON_MAX:
        raise ValueError(f"keep the reason to one line ({REASON_MAX} characters)")
    officer = " ".join(str(officer or "").split())[:OFFICER_MAX] or DEFAULT_OFFICER
    if guess.get("status") != "proposed":
        raise ValueError(f"this guess was already decided ({guess.get('status')})")
    if decision == "accept":
        unseen = [r for r in guess["refs"] if r not in set(seen or [])]
        if unseen:
            raise ValueError(f"open every record it rests on before accepting ({len(unseen)} not opened yet)")
    return reason, officer


def entry(case, guess, decision, reason, officer, vers):
    return {"at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "officer": officer,
            "case": case, "guessId": guess["guessId"], "kind": guess["kind"], "type": guess.get("type"),
            "a": guess["a"], "b": guess["b"], "aName": guess.get("aName"), "bName": guess.get("bName"),
            "agentReason": guess["reason"], "by": guess.get("by"),
            "records": [{"id": r, "version": vers.get(r)} for r in guess["refs"]],
            "decision": decision, "reason": reason}


def mark(db, guess_id, decision, reason, officer, at):
    """Set the guess's status on the copy (it stays a guess; the office store is never written)."""
    db.execute("MATCH (x:Guess {guessId: $id}) SET x.status = $s, x.decisionReason = $r, x.decidedBy = $o, "
               "x.decidedAt = $at", {"id": guess_id, "s": "accepted" if decision == "accept" else "rejected",
                                     "r": reason, "o": officer, "at": at})
    db.flush()


# ---------- closing a case (step 4zv) ----------
# The officer closes a case from Next step: an outcome, a one-line reason, whether the letter went out, and a note on
# any suggestion still open. That one action writes a "close" line to the ledger, puts the outcome on the copy's
# CaseCopy note and seals the copy, so the outcome is inside the seal's fingerprint. An audit is one outcome among
# others and never the default: the office cannot audit every case.

OUTCOMES = {
    "request-sent": "Information request sent",
    "explained": "Explained by records, no further action",
    "no-risk": "No risk to address",
    "review": "Passed on for review",
    "audit": "Passed on for an audit",
}
NOTE_MAX = REASON_MAX


def check_close(body, open_guesses, brief_needed=False, briefed=True, letter=None):
    """The close as it would be written: {outcome, outcomeLabel, reason, officer, letterSent, leftOpen}, or
    ValueError in plain words. `open_guesses`: the copy's suggestions still waiting for a decision (status
    'proposed'); each needs a note in body['notes'] ({guessId: text}) to be left open. `letter`: the case's
    information request (tracelink/letter.py state), None when the case has none to send; "Information request
    sent" needs it marked sent, and whether it went out is read from it, not from the body."""
    if not isinstance(body, dict):
        raise ValueError("send a JSON object")
    outcome = body.get("outcome")
    if outcome not in OUTCOMES:
        raise ValueError("pick how the case ended: " + "; ".join(OUTCOMES.values()))
    reason = " ".join(str(body.get("reason") or "").split())
    if not reason:
        raise ValueError("give a one-line reason")
    if len(reason) > REASON_MAX:
        raise ValueError(f"keep the reason to one line ({REASON_MAX} characters)")
    if brief_needed and not briefed:
        raise ValueError("read the case brief first (Brief me)")
    notes = body.get("notes") or {}
    if not isinstance(notes, dict):
        raise ValueError("notes must be {suggestion id: note}")
    left = []
    for g in open_guesses:
        note = " ".join(str(notes.get(g["guessId"]) or "").split())
        if not note:
            raise ValueError(f"decide every open suggestion or leave a note on it ({g['guessId']} has neither)")
        if len(note) > NOTE_MAX:
            raise ValueError(f"keep each note to one line ({NOTE_MAX} characters)")
        left.append({"guessId": g["guessId"], "a": g["a"], "b": g["b"], "note": note})
    sent = bool(letter) and letter.get("state") == "sent"
    if outcome == "request-sent" and not sent:
        raise ValueError("mark the information request as sent first (Next step, the letter)" if letter
                         else "this case has no information request to send; pick another outcome")
    officer = " ".join(str(body.get("officer") or "").split())[:OFFICER_MAX] or DEFAULT_OFFICER
    return {"outcome": outcome, "outcomeLabel": OUTCOMES[outcome], "reason": reason, "officer": officer,
            "letterSent": sent, "leftOpen": left}


def close_entry(case, c):
    """The ledger line for a closed case (decision 'close')."""
    return {"at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "case": case,
            "decision": "close", **c}


def closings(entries):
    """{case: its close line} from ledger lines, for cases closed now: a sealed case cannot close twice, and a case
    reopened for a second review after its close (step ro2) is open again until that review closes."""
    out = {}
    for e in entries:
        if e.get("decision") == "close":
            out[e["case"]] = e
        elif e.get("decision") == "reopen":
            out.pop(e["case"], None)
    return out


def reopen_entry(ref, review, officer, recheck, seal):
    """The ledger line for a second review (step ro2): who opened it, when, why (the re-check line) and the seal of
    the review it follows, which stays as it was."""
    return {"at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "case": ref, "decision": "reopen",
            "review": review, "officer": officer, "why": recheck.get("line"),
            "amendments": recheck.get("amendments") or [], "follows": seal.get("sealSha256"),
            "followsFile": seal.get("file")}


def mark_closed(db, e):
    """The outcome on the copy's CaseCopy note, before the seal, so the file and its export carry it."""
    db.execute("MATCH (c:CaseCopy) SET c.outcome = $o, c.outcomeLabel = $l, c.closeReason = $r, c.closedBy = $by, "
               "c.closedAt = $at, c.letterSent = $sent, c.leftOpen = $left",
               {"o": e["outcome"], "l": e["outcomeLabel"], "r": e["reason"], "by": e["officer"], "at": e["at"],
                "sent": e["letterSent"], "left": [f"{x['guessId']}: {x['note']}" for x in e["leftOpen"]]})
    db.flush()
