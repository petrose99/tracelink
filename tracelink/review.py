"""The officer decides on the agent's guesses; the agent must listen.

Each guess on a case copy (tracelink/guesses.py) is shown with the records it rests on and a "why not": what in the
copy argues against it (each firm has its own tax number and files its own returns, a different address, a namesake).
The officer accepts or rejects it with a one-line reason. Accept needs every cited record opened first.

Decisions go to an append-only review ledger, `cases/ledger.jsonl`, one JSON line each: who, when, the case, the
guess, the records it rests on with their versions, the decision and the reason. Lines are only ever added.

A rejection is a fact about two records ("NV-T-047 is not NV-T-048", "NV-P-047 does not direct NV-T-052"), never a
flag on a person. It carries to every later case: `rejection()` finds it by the two records' lasting keys and
`guesses.check_guess` refuses the guess in code with the officer's own reason. No prompt line does this.

Before a decision is written, the cited records are read again from the office store. If one changed or is gone
since the copy was made, the decision waits: the page says "records changed since the copy" and offers "Get changes"
(the copy is made again from the office store, its guesses kept).
"""

import datetime as dt
import hashlib
import json
import pathlib
import threading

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


def versions(db, refs):
    """{ref: version or None}: a short fingerprint of each cited record as the store holds it now (a node's values,
    or for a register row the link it stands for: its type, both ends and its values). None = not in the store."""
    refs = list(dict.fromkeys(refs))
    out = {r: None for r in refs}
    for r in _rows(db, "UNWIND $ids AS i MATCH (n {id: i}) RETURN n.id AS id, properties(n) AS p", {"ids": refs}):
        out[r["id"]] = {"p": r["p"]}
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

def _one(db, q, p):
    r = _rows(db, q, p)
    return r[0] if r else {}


def _set(db, q, key):
    return sorted({str(r["x"]) for r in _rows(db, q, {"k": key}) if r["x"] is not None})


def _ls(xs):
    return ", ".join(xs)


def why_not(db, g):
    """Plain lines saying what in the case copy argues against guess g. Reads only. Same wording as the browser's."""
    a, b, an, bn = g["a"], g["b"], g.get("aName") or g["a"], g.get("bName") or g["b"]
    lab = {k: _one(db, "MATCH (n {id: $k}) RETURN labels(n) AS l, n.label AS name, n.sector AS sector, "
                       "n.country AS country", {"k": k}) for k in (a, b)}
    la, lb = set(lab[a].get("l") or []), set(lab[b].get("l") or [])
    out = []
    if g["kind"] == "same":
        if "Taxpayer" in la & lb:
            ra = _one(db, "MATCH (n {id: $k})-[:FILED]->(r) RETURN count(r) AS n", {"k": a}).get("n", 0)
            rb = _one(db, "MATCH (n {id: $k})-[:FILED]->(r) RETURN count(r) AS n", {"k": b}).get("n", 0)
            out.append(f"Each has its own tax number ({a}, {b})" +
                       (f" and files its own returns ({ra} and {rb} in the copy)." if ra and rb else "."))
            for rel, what in (("LOCATED_AT", "Registered at different addresses"), ("HOLDS", "Different bank accounts")):
                q = f"MATCH (n {{id: $k}})-[:{rel}]->(x) RETURN coalesce(x.label, x.id) AS x"
                xa, xb = _set(db, q, a), _set(db, q, b)
                if xa and xb and not set(xa) & set(xb):
                    out.append(f"{what}: {_ls(xa)} / {_ls(xb)}.")
            sa, sb = lab[a].get("sector"), lab[b].get("sector")
            if sa and sb and sa != sb:
                out.append(f"Different trades on the register: {sa} / {sb}.")
        elif "Person" in la & lb:
            out.append(f"The register keeps them as two people ({a}, {b}).")
            q = "MATCH (n {id: $k})-[:DIRECTS]->(t) RETURN t.label AS x"
            xa, xb = _set(db, q, a), _set(db, q, b)
            if xa and xb and not set(xa) & set(xb):
                out.append(f"They direct different firms: {_ls(xa)} / {_ls(xb)}.")
        elif "ForeignParty" in la & lb:
            ca, cb = lab[a].get("country"), lab[b].get("country")
            if ca and cb and ca != cb:
                out.append(f"Different countries: {ca} / {cb}.")
        if an == bn:
            out.append("Same name, different entries: they could be namesakes.")
    else:
        t = g.get("type")
        if t in ("DIRECTS", "OWNS"):
            out.append(f"No register row says {an} {'directs' if t == 'DIRECTS' else 'owns part of'} {bn}.")
            if "Person" in la:
                n = _one(db, "MATCH (p:Person) WHERE p.label = $n AND p.id <> $k RETURN count(p) AS n",
                         {"n": an, "k": a}).get("n", 0)
                if n:
                    out.append(f"{n} other {'person' if n == 1 else 'people'} in the copy {'is' if n == 1 else 'are'} "
                               f"also called {an}: a namesake is possible.")
                q = "MATCH ({id: $k})-[:DIRECTS]->(:Taxpayer)-[:LOCATED_AT]->(x) RETURN x.label AS x"
                xa = _set(db, q, a)
                xb = _set(db, "MATCH ({id: $k})-[:LOCATED_AT]->(x) RETURN x.label AS x", b)
                if xa and xb and not set(xa) & set(xb):
                    out.append(f"{an}'s firms are at other addresses than {bn} ({_ls(xa)} / {_ls(xb)}).")
            if "ForeignParty" in la:
                out.append(f"Selling to a firm is also what an unrelated supplier does"
                           + (f"; {an} is abroad ({lab[a]['country']})." if lab[a].get("country") else "."))
        elif t == "HOLDS":
            h = _set(db, "MATCH (x)-[:HOLDS]->({id: $k}) RETURN x.label AS x", b)
            if h:
                out.append(f"The bank's registry lists {_ls(h)} as the holder of {b}.")
        elif t == "LOCATED_AT":
            h = _set(db, "MATCH ({id: $k})-[:LOCATED_AT]->(x) RETURN x.label AS x", a)
            if h:
                out.append(f"{an} is registered at {_ls(h)}.")
    return out or ["Nothing in the copy argues against it; the records only hint at it."]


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


def rejection(rejected, kind, type_, a, b):
    """The officer's rejection of this same guess (on any case), or None."""
    k = pair(kind, type_, a, b)
    for e in reversed(list(rejected or [])):
        if e.get("decision") == "reject" and pair(e["kind"], e.get("type"), e["a"], e["b"]) == k:
            return e
    return None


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
