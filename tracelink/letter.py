"""The information request's life on a case (step 4zv, letter stage): drafted on the case page, signed off, marked
sent. The page builds the letter from the case brief (web/src/letterStage.ts) and runs the four sign-off checks there;
this module keeps what the office must be able to rely on: a signed letter has its six headed parts, each with text;
its fingerprint is the SHA-256 of the text as signed; it can be changed only before it is sent, and changing it clears
the sign-off; the answer date is 28 days from the day it is marked sent and is a stamp, not part of the fingerprint.

The letter's state lives on the case copy's CaseCopy note (letter* properties), so the sealed file carries the letter
as signed, and each step is a ledger line (decision "letter"). Same rules in the browser: web/src/letterStage.ts.
"""
import datetime as dt
import hashlib

# The six parts, in this order (letter-stage-ux.md §2). The officer edits the text under a heading, never the heading.
HEADINGS = ("Why we are writing", "What we would like to know", "What to send", "If there is a lawful reason",
            "Please answer by", "What happens next")
ANSWER_DAYS = 28
DUE_SLOT = "{28 days after it is sent}"     # the answer date in a letter not yet sent
TEXT_MAX = 24_000
OFFICER_MAX = 60
DEFAULT_OFFICER = "officer on this computer"
PROPS = ("letterState", "letterText", "letterSha", "letterSignedBy", "letterSignedAt", "letterSentBy",
         "letterSentAt", "letterDue")


def now():
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def sha(text):
    return hashlib.sha256(text.encode()).hexdigest()


def missing_parts(text):
    """Headings that are absent, out of order, or have no text under them. Each heading stands on a line of its own."""
    lines = [x.strip() for x in str(text or "").splitlines()]
    at, bad = [], []
    for h in HEADINGS:
        try:
            at.append(lines.index(h))
        except ValueError:
            at.append(None)
    for i, h in enumerate(HEADINGS):
        if at[i] is None or (i and at[i - 1] is not None and at[i] < at[i - 1]):
            bad.append(h)
            continue
        nxt = [a for a in at[i + 1:] if a is not None and a > at[i]]
        body = lines[at[i] + 1: min(nxt) if nxt else len(lines)]
        if not any(body):
            bad.append(h)
    return bad


def due(sent_at):
    """The answer date: 28 days after the day the letter was marked sent (ISO date)."""
    d = dt.datetime.strptime(sent_at[:10], "%Y-%m-%d").date()
    return (d + dt.timedelta(days=ANSWER_DAYS)).isoformat()


def _officer(body):
    return " ".join(str(body.get("officer") or "").split())[:OFFICER_MAX] or DEFAULT_OFFICER


def state(props):
    """The letter on a case from the CaseCopy note's properties: {state: draft|signed|sent, ...}."""
    p = props or {}
    st = p.get("letterState") or "draft"
    if st == "draft":
        return {"state": "draft"}
    out = {"state": st, "text": p.get("letterText"), "sha": p.get("letterSha"), "signedBy": p.get("letterSignedBy"),
           "signedAt": p.get("letterSignedAt")}
    if st == "sent":
        out.update({"sentBy": p.get("letterSentBy"), "sentAt": p.get("letterSentAt"), "due": p.get("letterDue")})
    return out


def act(cur, body, briefed=True):
    """One step on the letter. `cur`: state() now. Returns (new state, ledger fields) or ValueError in plain words.
    body: {action: signoff|change|sent, text (signoff), officer?}."""
    if not isinstance(body, dict):
        raise ValueError("send a JSON object")
    a = body.get("action")
    who = _officer(body)
    at = now()
    if a == "signoff":
        if cur["state"] != "draft":
            raise ValueError("this letter is already signed off; change it first")
        if not briefed:
            raise ValueError("make the case brief first (Brief me): the letter is built from it")
        text = str(body.get("text") or "")
        if not text.strip() or len(text) > TEXT_MAX:
            raise ValueError(f"send the letter's text (1 to {TEXT_MAX} characters)")
        gone = missing_parts(text)
        if gone:
            raise ValueError("the letter has no " + ", ".join(f'"{h}"' for h in gone) +
                             " part, or it is empty. Put the heading back with its text")
        if DUE_SLOT not in text:
            raise ValueError("the answer date is filled in when the letter is marked sent; leave " + DUE_SLOT)
        s = sha(text)
        new = {"state": "signed", "text": text, "sha": s, "signedBy": who, "signedAt": at}
        return new, {"step": "signoff", "officer": who, "at": at, "letterSha": s,
                     "line": f"Letter signed off by {who}, {at[:10]} · fingerprint {s[:8]}"}
    if a == "change":
        if cur["state"] != "signed":
            raise ValueError("only a signed letter that is not sent yet can be changed" if cur["state"] == "sent"
                             else "this letter is still a draft; edit it on the page")
        return {"state": "draft"}, {"step": "change", "officer": who, "at": at, "letterSha": cur["sha"],
                                    "line": f"Letter opened for a change by {who}, {at[:10]}; the sign-off is cleared"}
    if a == "sent":
        if cur["state"] != "signed":
            raise ValueError("sign off the letter before marking it sent" if cur["state"] == "draft"
                             else "this letter is already marked sent")
        d = due(at)
        new = {**cur, "state": "sent", "sentBy": who, "sentAt": at, "due": d}
        return new, {"step": "sent", "officer": who, "at": at, "letterSha": cur["sha"], "due": d,
                     "line": f"Letter marked sent by {who}, {at[:10]} · answer by {d}"}
    raise ValueError("action must be signoff, change or sent")


def props(st):
    """The CaseCopy note's letter properties for a state (None clears a property)."""
    keys = {"state": "letterState", "text": "letterText", "sha": "letterSha", "signedBy": "letterSignedBy",
            "signedAt": "letterSignedAt", "sentBy": "letterSentBy", "sentAt": "letterSentAt", "due": "letterDue"}
    return {p: (st.get(k) if st.get("state") != "draft" or k == "state" else None) for k, p in keys.items()}


def write(db, st):
    """The letter's state on the case copy's note."""
    db.execute("MATCH (c:CaseCopy) SET " + ", ".join(f"c.{p} = ${p}" for p in PROPS), props(st))
    db.flush()


def read(db):
    got = [dict(r["c"]) for r in db.execute("MATCH (c:CaseCopy) RETURN properties(c) AS c")]
    return state(got[0] if got else {})


def seal_part(st):
    """What the seal says about the letter (letter-stage-ux.md §5), or None when no letter was signed off. The second
    look is not built yet, so a signed letter reads "no second look asked for"."""
    if st["state"] == "draft":
        return None
    out = {"state": st["state"], "text": st["text"], "sha": st["sha"], "signedBy": st["signedBy"], "signedAt": st["signedAt"],
           "line": f"Letter: signed off by {st['signedBy']}; no second look asked for"}
    if st["state"] == "sent":
        out.update({"sentAt": st["sentAt"], "due": st["due"]})
        out["line"] += f"; sent {st['sentAt'][:10]}, answer by {st['due']}"
    return out


def entry(case, f):
    """The ledger line for one step on the letter."""
    return {"at": f["at"], "case": case, "decision": "letter", **f}
