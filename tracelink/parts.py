"""One case, two parts: Prepare, then Decide (step pd1, two-part-case-ux.md).

Prepare judges the possible links (record-linkage matches, the agent's suggestions) and hands the case over with one
line: what would show the case is wrong. Decide asks the officer's first question ("Is there a risk to address?"),
then the letter and the close. A case opens in the part its route gives (tracelink/routing.py): Prepare when a check
on it is not yet trusted on its own or record matching lists a pair that changes a finding; Decide otherwise.

The part lives on the case copy's CaseCopy note, so it goes into the seal with the case, and every move between parts
is one line in the review ledger (who, when, from, to, why). Parts are named for the work, not the person: one
person may do both, and on the demo one does.

A copy made before pd1 has no part: nothing about parts is asked of it (it closes as it did before).
"""

import datetime as dt
import json

PROPS = ["partNow", "partRoute", "preparedBy", "preparedAt", "prepareWrong", "prepareLeftOpen", "sentBackBy",
         "sentBackAt", "sentBackReason", "sentBackGuess", "firstLook", "firstLookBy", "firstLookAt", "newLook"]
LINE_MAX = 240
AGENT_REASON = "Asked the AI agent for missing links"


class Refused(ValueError):
    """A move the case's part does not allow, in plain words."""


def now():
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def state(props):
    """The part state from the CaseCopy note's properties: {part, route, prepared, sentBack, firstLook}.
    `part` is None on a copy made before pd1."""
    p = props or {}
    route = p.get("partRoute")
    route = json.loads(route) if isinstance(route, str) else route
    prepared = ({"by": p.get("preparedBy"), "at": p.get("preparedAt"), "wrong": p.get("prepareWrong"),
                 "leftOpen": list(p.get("prepareLeftOpen") or [])} if p.get("preparedAt") else None)
    back = ({"by": p.get("sentBackBy"), "at": p.get("sentBackAt"), "reason": p.get("sentBackReason"),
             "guessId": p.get("sentBackGuess")} if p.get("sentBackAt") else None)
    look = ({"answer": p.get("firstLook"), "by": p.get("firstLookBy"), "at": p.get("firstLookAt")}
            if p.get("firstLook") else None)
    marks = p.get("newLook")
    marks = json.loads(marks) if isinstance(marks, str) else (marks or {})
    return {"part": p.get("partNow"), "route": route, "prepared": prepared, "sentBack": back, "firstLook": look,
            "newLook": marks}


def props(st):
    """The CaseCopy properties for a state (None clears one)."""
    pr, back, look = st.get("prepared") or {}, st.get("sentBack") or {}, st.get("firstLook") or {}
    return {"partNow": st.get("part"), "partRoute": json.dumps(st["route"]) if st.get("route") else None,
            "preparedBy": pr.get("by"), "preparedAt": pr.get("at"), "prepareWrong": pr.get("wrong"),
            "prepareLeftOpen": pr.get("leftOpen") or None,
            "sentBackBy": back.get("by"), "sentBackAt": back.get("at"), "sentBackReason": back.get("reason"),
            "sentBackGuess": back.get("guessId"),
            "firstLook": look.get("answer"), "firstLookBy": look.get("by"), "firstLookAt": look.get("at"),
            "newLook": json.dumps(st["newLook"], sort_keys=True) if st.get("newLook") else None}


def read(db):
    got = [dict(r["c"]) for r in db.execute("MATCH (c:CaseCopy) RETURN properties(c) AS c")]
    return state(got[0] if got else {})


def write(db, st):
    p = props(st)
    db.execute("MATCH (c:CaseCopy) SET " + ", ".join(f"c.{k} = ${k}" for k in PROPS), p)
    db.flush()


def opening(route):
    """The state a new copy starts in: the part its route gives."""
    return {"part": route["part"], "route": route, "prepared": None, "sentBack": None, "firstLook": None, "newLook": {}}


def _line(text, what):
    t = " ".join(str(text or "").split())
    if not t:
        raise Refused(what)
    if len(t) > LINE_MAX:
        raise Refused(f"keep it to one line ({LINE_MAX} characters)")
    return t


def _need(st, part, doing):
    if st.get("part") is None:
        raise Refused("this case copy was made before cases had two parts")
    if st["part"] != part:
        raise Refused(f"the case is in {st['part'].capitalize()}: {doing} is done in {part.capitalize()}")


def handover(st, wrong, officer, left_open=()):
    """Prepare → Decide with the one required line. `left_open`: the suggestions still waiting, each a short text;
    allowed, and listed (they are never drawn, briefed or put in a letter)."""
    _need(st, "prepare", "handing over")
    w = _line(wrong, "write what would show this is wrong")
    at = now()
    new = {**st, "part": "decide", "prepared": {"by": officer, "at": at, "wrong": w, "leftOpen": list(left_open)},
           "firstLook": None, "newLook": {}}      # judged again in Prepare: nothing needs a new look
    return new, {"action": "handover", "from": "prepare", "to": "decide", "wrong": w, "leftOpen": list(left_open),
                 "officer": officer, "at": at}


def send_back(st, reason, officer, guess_id=None):
    """Decide → Prepare, the whole case, with a required reason; naming the judgment when one is sent back."""
    _need(st, "decide", "sending back")
    r = _line(reason, "say why the case goes back")
    at = now()
    new = {**st, "part": "prepare", "sentBack": {"by": officer, "at": at, "reason": r, "guessId": guess_id},
           "firstLook": None}
    return new, {"action": "sendback", "from": "decide", "to": "prepare", "reason": r, "guessId": guess_id,
                 "officer": officer, "at": at}


def ask_agent(st, officer):
    """Asking the agent from Decide returns the case to Prepare, so its suggestions are judged before anyone acts."""
    _need(st, "decide", "returning the case to Prepare")
    at = now()
    new = {**st, "part": "prepare", "sentBack": {"by": officer, "at": at, "reason": AGENT_REASON, "guessId": None},
           "firstLook": None}
    return new, {"action": "agent", "from": "decide", "to": "prepare", "reason": AGENT_REASON, "officer": officer,
                 "at": at}


def mark_new_look(st, guesses, changed, at=None):
    """"Get changes" or "Pull them in" after the hand-over (spec §6): each accepted link whose records changed in the
    office since then needs a new look. Returns the state with {guessId: {"records": [ids], "at": when}} added to
    `newLook`; a judgment whose records did not change is untouched. Only in Decide, after a hand-over: in Prepare the
    links are being judged anyway. A rejection is office-wide and is not marked here."""
    changed = {str(x) for x in changed or ()}
    if st.get("part") != "decide" or not st.get("prepared") or not changed:
        return st
    marks = {k: dict(v) for k, v in (st.get("newLook") or {}).items()}
    for g in guesses:
        if g.get("status") != "accepted":
            continue
        hit = changed & ({str(r) for r in g.get("refs") or []} | {str(g.get("a")), str(g.get("b"))})
        if hit:
            m = marks.setdefault(g["guessId"], {"records": [], "at": at or now()})
            m["records"] = sorted(set(m["records"]) | hit)
    return {**st, "newLook": marks}


def opened_records(seen, refs):
    """The records of the case's findings the officer opened (the first look waits until there is one). With no
    findings on the case, any record opened counts."""
    seen = [x for x in seen if isinstance(x, str)]
    return [x for x in seen if x in set(refs)] if refs else seen


def first_look(st, seen, refs, officer):
    """"Is there a risk to address?" answered yes. Waits until at least one record of the case was opened."""
    _need(st, "decide", "the first look")
    if st.get("firstLook"):
        raise Refused("the first question is already answered")
    if not opened_records(seen, refs):
        raise Refused("open at least one record first")
    at = now()
    new = {**st, "firstLook": {"answer": "yes", "by": officer, "at": at}}
    return new, {"action": "firstlook", "answer": "yes", "officer": officer, "at": at}


def close_ready(st, outcome, seen, refs):
    """Why the case cannot close yet, or None. Only in Decide; after the first look, or by answering it with
    "No risk to address" (which also needs a record opened)."""
    if st.get("part") is None:
        return None
    if st["part"] != "decide":
        return "the case is in Prepare: hand it over to Decide first"
    if st.get("newLook"):
        n = len(st["newLook"])
        return (f"{'1 judgment needs' if n == 1 else f'{n} judgments need'} a new look: its records changed in the "
                "office since the hand-over. Send it back to Prepare")
    if outcome == "no-risk":
        return None if opened_records(seen, refs) else "open at least one record first"
    if not st.get("firstLook"):
        return "answer the first question first: is there a risk to address?"
    return None


def entry(ref, move):
    """The ledger line for one move (decision 'part')."""
    return {"at": move["at"], "case": ref, "decision": "part", **{k: v for k, v in move.items() if k != "at"}}


def opened_entry(ref, st):
    return {"at": now(), "case": ref, "decision": "part", "action": "opened", "to": st["part"],
            "why": [w.get("strip") or w.get("line") for w in st["route"]["why"]], "officer": None}


def seal_part(st, decided_by=None, outcome=None):
    """What the seal keeps: the part the case opened in and why, who prepared it with their line, who decided."""
    if st.get("part") is None:
        return None
    pr = st.get("prepared") or {}
    route = st.get("route") or {}
    return {"opened": route.get("part"), "why": [w.get("strip") or w.get("line") for w in route.get("why", [])],
            "preparedBy": pr.get("by"), "preparedAt": pr.get("at"), "wrong": pr.get("wrong"),
            "decidedBy": decided_by,
            "firstLook": "no" if outcome == "no-risk" else (st.get("firstLook") or {}).get("answer")}


def who_line(sp):
    """"Prepared and decided by X" / "Prepared by X; decided by Y" / "Decided by Y (nothing to prepare)"."""
    if not sp:
        return None
    p, d = sp.get("preparedBy"), sp.get("decidedBy")
    if p and d and p == d:
        return f"Prepared and decided by {d}"
    if p:
        return f"Prepared by {p}; decided by {d or 'nobody yet'}"
    return f"Decided by {d}; opened in Decide, nothing to prepare" if d else None
