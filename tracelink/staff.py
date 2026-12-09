"""Two people you can see: the analyst prepares a case, the officer decides it (step ro1).

The demo has two made-up staff members. The page's header switch says which of them is working; every write that
belongs to a part carries that role (`as` in the JSON body, or the `X-Tracelink-As` header), and the server names
the person and role in what it records ("Ana Lind, analyst"). An action sent as the other role is refused with one
plain line (HTTP 403), so the split is not only a rule of the page.

This is a demo switch, not a sign-in: anyone at the computer can pick either person. A real office signs people in
and takes the role from the sign-in (docs/LIMITS.md).

A request that names no role keeps the old behaviour (the `officer` text, or "officer on this computer"), so the
command line, older pages and sealed files made before ro1 still work.
"""

STAFF = {
    "analyst": {"role": "analyst", "name": "Ana Lind", "label": "Ana Lind, analyst", "part": "prepare"},
    "officer": {"role": "officer", "name": "Ben Okoro", "label": "Ben Okoro, officer", "part": "decide"},
}
DEFAULT_ROLE = "analyst"
HEADER = "X-Tracelink-As"

# Which role does each action. Prepare's: judging a match or a suggestion, handing over. Decide's: sending back,
# the first look, Brief me, the letter, closing. Asking the agent for links belongs to the part the case is in.
ACTION_ROLE = {
    "decide": "analyst", "match": "analyst", "handover": "analyst",
    "sendback": "officer", "firstlook": "officer", "brief": "officer", "letter": "officer", "close": "officer",
    "reopen": "officer",
}
DOING = {
    "decide": "judge a link", "match": "judge a link", "handover": "hand the case over",
    "sendback": "send the case back", "firstlook": "answer the first question", "brief": "ask for a case brief",
    "letter": "work on the letter", "close": "close the case", "agent": "ask the agent",
    "reopen": "open a second review",
}


class WrongRole(PermissionError):
    """An action sent as the role that does not do it, in plain words."""


def role_of(body):
    """The role a request names ("analyst" / "officer"), or None when it names none. An unknown role is refused."""
    r = (body or {}).get("as")
    if r is None or r == "":
        return None
    if r not in STAFF:
        raise WrongRole("say who is working: analyst or officer")
    return r


def label(role):
    return STAFF[role]["label"]


def refusal(needed, doing):
    """"This is the officer's part. Switch to Ben Okoro, officer, to close the case.\""""
    s = STAFF[needed]
    return f"This is the {needed}'s part. Switch to {s['label']}, to {doing}."


def check(body, action, part=None):
    """The person to record for `action`, or raise WrongRole. `part`: the case's part, for actions that belong to
    whichever part the case is in ("agent"). Returns None when the request names no role (old behaviour)."""
    r = role_of(body)
    if r is None:
        return None
    needed = ACTION_ROLE.get(action) or ({"prepare": "analyst", "decide": "officer"}.get(part) if part else None)
    if needed and needed != r:
        raise WrongRole(refusal(needed, DOING.get(action, action)))
    return label(r)


def person(body, action, part=None, fallback=None):
    """check() with the old value when no role is named: the `officer` text, else `fallback`."""
    got = check(body, action, part)
    if got is not None:
        return got
    return " ".join(str((body or {}).get("officer") or "").split())[:60] or fallback
