"""The information request's life on a case (step 4zv, letter stage): drafted on the case page, signed off, marked
sent. The page builds the letter from the case brief (web/src/letterStage.ts) and runs the four sign-off checks there;
this module keeps what the office must be able to rely on: a signed letter has its six headed parts, each with text;
its fingerprint is the SHA-256 of the text as signed; it can be changed only before it is sent, and changing it clears
the sign-off; the answer date is 28 days from the day it is marked sent and is a stamp, not part of the fingerprint.

A second look (letter-stage-ux.md §4–§6): the rule asks for one when the letter rests on a match or link the signer
accepted themselves on this case. Asked for, recorded, never required: the officer asks a named colleague, or writes
"No second look: {reason}". The colleague agrees, asks for a change, or stops the letter; a change or a stop is passed
only by changing the letter, and a letter changed after a look needs a new look. Mark as sent waits while a look is
asked for and not given. There is no sign-in, so names are typed and recorded as typed; the reviewer's name must
differ from the signer's.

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
LETTER_PROPS = ("letterState", "letterText", "letterSha", "letterSignedBy", "letterSignedAt", "letterSentBy",
                "letterSentAt", "letterDue")
# The second look on the CaseCopy note. They outlive a change of the letter, so a re-signed letter knows it had a look.
LOOK = {"look": "lookState", "lookRule": "lookRule", "lookRuleKind": "lookRuleKind", "lookOf": "lookOf",
        "lookAskedBy": "lookAskedBy", "lookAskedAt": "lookAskedAt", "lookBy": "lookBy", "lookAt": "lookAt",
        "lookLine": "lookLine", "lookSha": "lookSha", "noLook": "noLook", "noLookBy": "noLookBy", "noLookAt": "noLookAt"}
PROPS = LETTER_PROPS + tuple(LOOK.values())
LINE_MAX = 200
LOOK_STATES = ("none", "asked", "agreed", "change", "stopped", "stale", "waived")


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


def _words(v, most):
    return " ".join(str(v or "").split())[:most]


def same_person(a, b):
    """Typed names, compared without case or extra spaces (there is no sign-in)."""
    return _words(a, OFFICER_MAX).casefold() == _words(b, OFFICER_MAX).casefold()


def look_rule(guesses, signer):
    """Why the rule asks for a second look, or None: the letter rests on a match ('same') or link the signer
    accepted themselves on this case. Returns {lookRule: '<a> and <b>, <date>', lookRuleKind: match|link}."""
    mine = [g for g in guesses or () if g.get("status") == "accepted" and same_person(g.get("decidedBy"), signer)]
    if not mine:
        return None
    g = mine[0]
    what = f"{g.get('aName') or g.get('a')} and {g.get('bName') or g.get('b')}, {str(g.get('decidedAt') or '')[:10]}"
    return {"lookRule": what.rstrip(", "), "lookRuleKind": "match" if g.get("kind") == "same" else "link"}


def _look(p):
    """The second look's fields present on the note (none at all on a letter that never had one)."""
    return {k: p.get(v) for k, v in LOOK.items() if p.get(v) not in (None, "")}


def state(props):
    """The letter on a case from the CaseCopy note's properties: {state: draft|signed|sent, ...}."""
    p = props or {}
    st = p.get("letterState") or "draft"
    if st == "draft":
        return {"state": "draft", **_look(p)}
    out = {"state": st, "text": p.get("letterText"), "sha": p.get("letterSha"), "signedBy": p.get("letterSignedBy"),
           "signedAt": p.get("letterSignedAt")}
    if st == "sent":
        out.update({"sentBy": p.get("letterSentBy"), "sentAt": p.get("letterSentAt"), "due": p.get("letterDue")})
    return {**out, **_look(p)}


def waiting(cur):
    """Why Mark as sent waits on the second look, in plain words, or None."""
    lk = cur.get("look") or "none"
    if lk == "asked":
        return f"wait for {cur.get('lookOf')}'s second look, or write why no one else can look"
    if lk == "change":
        return f"{cur.get('lookBy')} asked for a change; change the letter first"
    if lk == "stopped":
        return f"{cur.get('lookBy')} stopped the letter; change it, or close the case with another outcome"
    if lk == "stale":
        return "the letter changed after the second look; it needs a new look, or a line on why there is none"
    if cur.get("lookRule") and lk not in ("agreed", "waived"):
        return "a second look is asked for: ask a colleague, or write why no one else can look"
    return None


def act(cur, body, briefed=True, guesses=()):
    """One step on the letter. `cur`: state() now. Returns (new state, ledger fields) or ValueError in plain words.
    body: {action: signoff|change|sent|ask|look|nolook, text (signoff), reviewer (ask, look), result + line (look:
    agree|change|stop), reason (nolook), officer?}. `guesses`: the case's suggestions, for the second-look rule."""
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
        new.update(look_rule(guesses, who) or {})
        before = cur.get("look") or "none"
        if before == "asked":          # the colleague asked has not looked yet: they look at the new text
            new.update({k: cur.get(k) for k in ("look", "lookOf", "lookAskedBy", "lookAskedAt")})
        elif before in ("agreed", "change", "stopped") and cur.get("lookSha") == s:
            # signed again with the very text the colleague looked at: their result stands (a stop stays a stop)
            new.update({k: cur.get(k) for k in ("look", "lookOf", "lookBy", "lookAt", "lookLine", "lookSha",
                                                 "lookAskedBy", "lookAskedAt")})
        elif before in ("agreed", "change", "stopped", "stale"):
            new.update({"look": "stale", **{k: cur.get(k) for k in ("lookOf", "lookBy", "lookAt", "lookLine",
                                                                     "lookSha", "lookAskedBy", "lookAskedAt")}})
        f = {"step": "signoff", "officer": who, "at": at, "letterSha": s,
             "line": f"Letter signed off by {who}, {at[:10]} · fingerprint {s[:8]}"}
        if new.get("look") == "stale":
            f["line"] += f" · changed after {new.get('lookBy')}'s second look; needs a new look"
        return _clean(new), f
    if a == "change":
        if cur["state"] != "signed":
            raise ValueError("only a signed letter that is not sent yet can be changed" if cur["state"] == "sent"
                             else "this letter is still a draft; edit it on the page")
        keep = {k: v for k, v in cur.items() if k in LOOK and not k.startswith("noLook") and k not in ("lookRule", "lookRuleKind")}
        if keep.get("look") == "waived":
            keep = {}
        return _clean({"state": "draft", **keep}), {"step": "change", "officer": who, "at": at, "letterSha": cur["sha"],
                                    "line": f"Letter opened for a change by {who}, {at[:10]}; the sign-off is cleared"}
    if a == "sent":
        if cur["state"] != "signed":
            raise ValueError("sign off the letter before marking it sent" if cur["state"] == "draft"
                             else "this letter is already marked sent")
        why = waiting(cur)
        if why:
            raise ValueError(why)
        d = due(at)
        new = {**cur, "state": "sent", "sentBy": who, "sentAt": at, "due": d}
        return new, {"step": "sent", "officer": who, "at": at, "letterSha": cur["sha"], "due": d,
                     "line": f"Letter marked sent by {who}, {at[:10]} · answer by {d}"}
    if a in ("ask", "look", "nolook"):
        if cur["state"] != "signed":
            raise ValueError("sign off the letter first" if cur["state"] == "draft"
                             else "this letter is already marked sent")
        lk = cur.get("look") or "none"
        if a == "ask":
            of = _words(body.get("reviewer"), OFFICER_MAX)
            if not of:
                raise ValueError("type the name of the colleague who will look")
            if same_person(of, cur.get("signedBy")):
                raise ValueError(f"{of} signed off this letter. A second look needs someone else")
            if lk in ("agreed", "change", "stopped"):
                raise ValueError("this letter has had its second look" if lk == "agreed"
                                 else "change the letter first; then ask for a new look")
            new = _clean({**{k: v for k, v in cur.items() if not k.startswith("noLook") and k not in
                             ("lookBy", "lookAt", "lookLine", "lookSha")},
                          "look": "asked", "lookOf": of, "lookAskedBy": who, "lookAskedAt": at})
            why = (f"rule: rests on the signer's own {cur['lookRuleKind']}" if cur.get("lookRule")
                   else "asked without the rule")
            return new, {"step": "ask", "officer": who, "at": at, "letterSha": cur["sha"], "reviewer": of,
                         "line": f"Second look asked of {of} by {who}, {at[:10]} · {why}"}
        if a == "look":
            by = _words(body.get("reviewer"), OFFICER_MAX)
            res = body.get("result")
            line = _words(body.get("line"), LINE_MAX)
            if lk != "asked":
                raise ValueError("no second look is asked for on this letter")
            if not by:
                raise ValueError("type your own name")
            if same_person(by, cur.get("signedBy")):
                raise ValueError(f"{by} signed off this letter. A second look needs someone else")
            if res not in ("agree", "change", "stop"):
                raise ValueError("result must be agree, change or stop")
            if res != "agree" and not line:
                raise ValueError("write one line on what should change" if res == "change"
                                 else "write one line on why the letter should stop")
            state_ = {"agree": "agreed", "change": "change", "stop": "stopped"}[res]
            new = {**cur, "look": state_, "lookBy": by, "lookAt": at, "lookLine": line if res != "agree" else None,
                   "lookSha": cur["sha"]}
            said = {"agree": f"agreed · fingerprint {cur['sha'][:8]}", "change": f'change asked: "{line}"',
                    "stop": f'stopped: "{line}"'}[res]
            return _clean(new), {"step": "look", "officer": by, "at": at, "letterSha": cur["sha"], "result": res,
                                 **({"reason": line} if line and res != "agree" else {}),
                                 "line": f"Second look by {by}, {at[:10]}: {said}"}
        reason = _words(body.get("reason"), LINE_MAX)
        if lk == "stopped":
            raise ValueError("a stopped letter is passed only by changing it")
        if lk in ("change", "agreed"):
            raise ValueError("change the letter first" if lk == "change" else "this letter has had its second look")
        if not reason:
            raise ValueError("write one line on why no one else can look")
        word = "No new look" if lk == "stale" else "No second look"
        new = _clean({**{k: v for k, v in cur.items() if k not in ("lookOf", "lookAskedBy", "lookAskedAt")},
                      "look": "waived", "noLook": reason, "noLookBy": who, "noLookAt": at})
        return new, {"step": "nolook", "officer": who, "at": at, "letterSha": cur["sha"], "reason": reason,
                     "line": f'{word}: "{reason}" · {who}, {at[:10]}'}
    raise ValueError("action must be signoff, change, sent, ask, look or nolook")


def _clean(st):
    return {k: v for k, v in st.items() if v is not None}


def props(st):
    """The CaseCopy note's letter properties for a state (None clears a property)."""
    keys = {"state": "letterState", "text": "letterText", "sha": "letterSha", "signedBy": "letterSignedBy",
            "signedAt": "letterSignedAt", "sentBy": "letterSentBy", "sentAt": "letterSentAt", "due": "letterDue"}
    out = {p: (st.get(k) if st.get("state") != "draft" or k == "state" else None) for k, p in keys.items()}
    return {**out, **{p: st.get(k) for k, p in LOOK.items()}}


def write(db, st):
    """The letter's state on the case copy's note."""
    db.execute("MATCH (c:CaseCopy) SET " + ", ".join(f"c.{p} = ${p}" for p in PROPS), props(st))
    db.flush()


def read(db):
    got = [dict(r["c"]) for r in db.execute("MATCH (c:CaseCopy) RETURN properties(c) AS c")]
    return state(got[0] if got else {})


def look_words(st):
    """The second look as the seal says it (letter-stage-ux.md §5)."""
    lk = st.get("look") or "none"
    if lk == "agreed":
        return f"second look by {st.get('lookBy')}, {str(st.get('lookAt'))[:10]}, agreed"
    if lk == "waived":
        return f'no second look: "{st.get("noLook")}"'
    if lk == "asked":
        return f"second look asked of {st.get('lookOf')}, not given"
    if lk in ("change", "stopped"):
        said = "asked for a change" if lk == "change" else "stopped the letter"
        return f'second look by {st.get("lookBy")}, {str(st.get("lookAt"))[:10]}, {said}: "{st.get("lookLine")}"'
    if lk == "stale":
        return f"changed after {st.get('lookBy')}'s second look, no new look"
    if st.get("lookRule"):
        return f"a second look was asked for (rests on the signer's own {st.get('lookRuleKind')}), not given"
    return "no second look asked for"


def seal_part(st):
    """What the seal says about the letter (letter-stage-ux.md §5), or None when no letter was signed off. A letter
    that never had a second look or a rule asking for one keeps the seal's earlier shape exactly."""
    if st["state"] == "draft":
        return None
    out = {"state": st["state"], "text": st["text"], "sha": st["sha"], "signedBy": st["signedBy"], "signedAt": st["signedAt"],
           "line": f"Letter: signed off by {st['signedBy']}; {look_words(st)}"}
    look = {k: st[k] for k in LOOK if st.get(k) not in (None, "")}
    if look:
        out["look"] = look
    if st["state"] == "sent":
        out.update({"sentAt": st["sentAt"], "due": st["due"]})
        out["line"] += f"; sent {st['sentAt'][:10]}, answer by {st['due']}"
    return out


def entry(case, f):
    """The ledger line for one step on the letter."""
    return {"at": f["at"], "case": case, "decision": "letter", **f}
