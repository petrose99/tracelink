"""The agent's guesses on a case copy, and what the nine checks would say if one were true.

The agent may write to one place only: the case's own copy (tracelink/casecopy.py), and only through two narrow
tools. Each stores a guess, never a record:

  propose_link(a, b, type, refs, reason)        a register link the records hint at but the register lacks:
                                                a person or party DIRECTS / OWNS a firm, a firm HOLDS an account,
                                                a firm is LOCATED_AT an address;
  propose_same_taxpayer(a, b, refs, reason)     two register entries (two firms, two people, two parties abroad)
                                                are one and the same.

A guess is a `:Guess` node with its own `guessId`, the two lasting keys it is about (`a`, `b`), the records it rests on
(`refs`, each must be in the copy), the agent's one-line `reason`, who proposed it and when. It has no `id` and no
link to any record, so no check, search, record card or citation ever meets it: the nine checks match records by
label and keys by `id` only. It goes into the sealed export with the rest of the copy.

What a guess would change is worked out by the server, never taken from the agent: the copy is loaded into a
throwaway in-memory Relate graph, the guess is made real there (the link created, or the second entry's links moved
to the first and the entry removed), the shared-director/address/account/agent links are worked out again the way
the world writes them, and the nine checks run. Findings that appear or go, against the copy as it is, are the
guess's effect ("with this guess, R4 also raises Zephyr Pharma").
"""

import datetime as dt
import json
import pathlib
import re

import relate

from checks import findings as F
from checks import run as checks
from tracelink import dump as D
from tracelink import review as R
from world.generate import DERIVE

LINKS = {   # type -> (labels allowed at a, labels allowed at b)
    "DIRECTS": ({"Person"}, {"Taxpayer"}),
    "OWNS": ({"Person", "ForeignParty", "Taxpayer"}, {"Taxpayer"}),
    "HOLDS": ({"Taxpayer"}, {"BankAccount"}),
    "LOCATED_AT": ({"Taxpayer"}, {"Address"}),
}
SAME = {"Taxpayer", "Person", "ForeignParty"}
TYPE = re.compile(r"^[A-Z][A-Z_]{0,40}\Z")
REASON_MAX = 240


class Refused(ValueError):
    """A guess the copy will not take; the message is shown to the agent (and the officer) as it is."""


def _rows(db, q, p=None):
    return [dict(r) for r in db.execute(q, p or {})]


def _kind(db, key):
    """The record's labels and name, or None when no record in the copy has this lasting key."""
    r = _rows(db, "MATCH (n {id: $id}) RETURN labels(n) AS labels, n.label AS name", {"id": key})
    return r[0] if r else None


def _missing(db, refs):
    """The refs that name neither a record nor the register row behind a link in the copy."""
    refs = list(dict.fromkeys(refs))
    found = {r["id"] for r in _rows(db, "UNWIND $ids AS i MATCH (n {id: i}) RETURN n.id AS id", {"ids": refs})}
    rest = [i for i in refs if i not in found]
    if rest:
        found |= {r["id"] for r in _rows(db, "UNWIND $ids AS i MATCH ()-[r]->() WHERE r.sourcePk = i "
                                             "RETURN DISTINCT r.sourcePk AS id", {"ids": rest})}
    return [i for i in refs if i not in found]


def listing(db):
    """Every guess on the copy, oldest first, as plain dicts."""
    out = []
    for r in _rows(db, "MATCH (g:Guess) RETURN properties(g) AS g"):
        g = dict(r["g"])
        g["refs"] = list(g.get("refs") or [])
        if isinstance(g.get("whatIf"), str):
            g["whatIf"] = json.loads(g["whatIf"])
        if isinstance(g.get("matchReasons"), str):
            g["matchReasons"] = json.loads(g["matchReasons"])
        out.append(g)
    return sorted(out, key=lambda g: int(g["guessId"].rsplit("-", 1)[1]))


def check_guess(db, kind, a, b, type_=None, refs=(), reason=""):
    """The guess as it would be stored, or Refused with the reason in plain words. Reads only.

    A guess an officer has ruled out, on any case, is refused here in code with the officer's own reason: the
    rejections are links in the copy (tracelink/review.py carry) and review/ruled-out.cypher finds them."""
    a, b, reason = str(a or "").strip(), str(b or "").strip(), " ".join(str(reason or "").split())
    refs = [str(x).strip() for x in (refs or []) if str(x).strip()]
    if kind not in ("link", "same"):
        raise Refused(f"unknown kind of guess {kind!r}")
    if not a or not b or a == b:
        raise Refused("a guess is about two different records: give both ids")
    ruled = R.ruled_out(db, kind, str(type_ or "").strip().upper() if kind == "link" else None, a, b)
    if ruled:
        raise Refused(R.refusal(ruled))
    if not reason:
        raise Refused("give a one-line reason")
    if len(reason) > REASON_MAX:
        raise Refused(f"keep the reason to one line ({REASON_MAX} characters)")
    if not refs:
        raise Refused("cite the records the guess rests on (refs)")
    ka, kb = _kind(db, a), _kind(db, b)
    for key, k in ((a, ka), (b, kb)):
        if k is None:
            raise Refused(f"{key} is not in this case's copy")
    la, lb = set(ka["labels"]), set(kb["labels"])
    if kind == "link":
        type_ = str(type_ or "").strip().upper()
        if type_ not in LINKS:
            raise Refused(f"a proposed link is one of {', '.join(LINKS)}")
        ok_a, ok_b = LINKS[type_]
        if not (la & ok_a) or not (lb & ok_b):
            raise Refused(f"{type_} goes from a {' or '.join(sorted(ok_a))} to a {' or '.join(sorted(ok_b))}")
        if _rows(db, f"MATCH ({{id: $a}})-[:{type_}]->({{id: $b}}) RETURN 1 AS x", {"a": a, "b": b}):
            raise Refused(f"the register already has {a} {type_} {b}")
    else:
        type_ = None
        common = la & lb & SAME
        if not common:
            raise Refused("two entries can be the same only if both are firms, both people or both parties abroad")
    bad = _missing(db, refs)
    if bad:
        raise Refused(f"{', '.join(bad[:6])} {'is' if len(bad) == 1 else 'are'} not in this case's copy")
    for g in listing(db):
        if g["kind"] == kind and g.get("type") == type_ and {g["a"], g["b"]} == {a, b} and \
                (kind == "same" or g["a"] == a):
            raise Refused(f"already proposed as {g['guessId']}")
    return {"kind": kind, "type": type_, "a": a, "b": b, "aName": ka["name"], "bName": kb["name"],
            "refs": refs, "reason": reason}


def store(db, case, guess, by):
    """Write a checked guess into the copy as a :Guess node (no `id`, no links). Returns it with its guessId."""
    n = len(_rows(db, "MATCH (g:Guess) RETURN 1 AS x"))
    g = {**guess, "guessId": f"G-{case}-{n + 1}", "case": case, "by": by, "status": "proposed",
         "at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}
    db.execute("CREATE (x:Guess) SET x = $g", {"g": {k: v for k, v in g.items() if v is not None}})
    return g


# ---------- what a guess would change (the server works it out; the agent's word counts for nothing) ----------

def _names(db, ids):
    return {r["id"]: r["name"] for r in _rows(db, "UNWIND $ids AS i MATCH (t:Taxpayer {id: i}) "
                                                  "RETURN t.id AS id, t.label AS name", {"ids": list(ids)})}


def apply(db, g):
    """Make the guess real in a throwaway graph `db` (never the copy): the link, or the merge. Then derive again."""
    if g["kind"] == "link":
        if not TYPE.match(g["type"]):
            raise Refused("bad link type")
        p = checks.params(db)
        props = {"sourcePk": f"guess:{g['guessId']}", "status": "guess"}
        if g["type"] in ("DIRECTS", "OWNS"):
            db.execute(f"MATCH (a {{id: $a}}), (b {{id: $b}}) CREATE (a)-[r:{g['type']}]->(b) SET r = $p, "
                       "r.validFrom = date($f)" + (", r.sharePct = 50.0" if g["type"] == "OWNS" else ""),
                       {"a": g["a"], "b": g["b"], "p": props, "f": p["from"]})
        else:
            db.execute(f"MATCH (a {{id: $a}}), (b {{id: $b}}) CREATE (a)-[r:{g['type']}]->(b) SET r = $p",
                       {"a": g["a"], "b": g["b"], "p": props})
    else:
        derived = list(DERIVE)
        out = _rows(db, "MATCH (b {id: $b})-[r]->(x) WHERE NOT type(r) IN $d "
                        "RETURN type(r) AS t, properties(r) AS p, x.id AS x", {"b": g["b"], "d": derived})
        inn = _rows(db, "MATCH (x)-[r]->(b {id: $b}) WHERE NOT type(r) IN $d "
                        "RETURN type(r) AS t, properties(r) AS p, x.id AS x", {"b": g["b"], "d": derived})
        for rows, q in ((out, "MATCH (a {id: $a}), (x {id: $x}) CREATE (a)-[r:%s]->(x) SET r = $p"),
                        (inn, "MATCH (a {id: $a}), (x {id: $x}) CREATE (x)-[r:%s]->(a) SET r = $p")):
            for r in rows:
                if r["x"] is None or r["x"] == g["a"] or not TYPE.match(r["t"]):
                    continue
                db.execute(q % r["t"], {"a": g["a"], "x": r["x"], "p": {k: v for k, v in dict(r["p"]).items()
                                                                        if v is not None}})
        db.execute("MATCH (b {id: $b}) DETACH DELETE b", {"b": g["b"]})
    for t in DERIVE:
        db.execute(f"MATCH ()-[r:{t}]->() DELETE r")
    for q in DERIVE.values():
        db.execute(q)


def what_if(copy_db, g, ref=None, script=None):
    """What the nine checks find on the copy with guess `g` made real, against the copy as it is.

    {"added": [finding...], "gone": [finding...], "caseFirm": {"before": n, "after": n}, "ms": ...}; each finding has
    check, title, members, names, why and refs. `script` (the copy's dump) may be passed to save dumping it again."""
    import time
    t0 = time.perf_counter()
    script = script or D.dump(copy_db)
    before = checks.run(copy_db)
    scratch = relate.connect(":memory:")
    try:
        for b in script["batches"]:
            scratch.execute(b["cypher"], {"rows": b["rows"]} if b["rows"] is not None else None)
        scratch.execute("MATCH (x:Guess) DETACH DELETE x")
        apply(scratch, g)
        after = checks.run(scratch)
        diff = F.compare(scratch, before, after, ref)      # checks/whatif.cypher, in the throwaway graph
    finally:
        scratch.close()
    added, gone = diff["added"], diff["gone"]
    names = _names(copy_db, {m for h in added + gone for m in h["members"]})

    def show(h):
        return {"check": h["check"], "title": h["title"], "members": h["members"],
                "names": [names.get(m, m) for m in h["members"]], "why": h["why"], "refs": h["refs"]}
    return {"added": [show(h) for h in added], "gone": [show(h) for h in gone],
            "caseFirm": {"before": diff["before"], "after": diff["after"]},
            "ms": round((time.perf_counter() - t0) * 1000)}


def say(w):
    """The what-if in one plain line, for the agent and the page."""
    if not w["added"] and not w["gone"]:
        return "With this guess the nine checks find the same as without it."
    parts = [f"{h['check']} would also raise {' and '.join(h['names'])}" for h in w["added"]]
    parts += [f"{h['check']} would no longer raise {' and '.join(h['names'])}" for h in w["gone"]]
    return "With this guess, " + "; ".join(parts) + "."


# ---------- suggestions from record linkage (step 4zu part 4) ----------
# Two register entries that may be one person, firm or party abroad are suggested from the record-linkage matches
# stored in the copy (MAY_BE_SAME, written by world/linkage.py), not by a model: the match carries its weight and what
# each field added. The officer's cutoff is a Cypher parameter; changing it changes the list, never a record.
MATCHES = (pathlib.Path(__file__).with_name("matches.cypher")).read_text()
LINKAGE_BY = "record linkage"


def linkage_run(db):
    """The copy's LinkageRun (settings, cutoff, floor), or None when the store has no record linkage."""
    r = _rows(db, "MATCH (l:LinkageRun) RETURN l.settings AS settings, l.cutoff AS cutoff, l.floor AS floor, "
                  "l.method AS method LIMIT 1")
    return r[0] if r else None


def cutoff_of(run, asked=None):
    """The cutoff to list matches at: the officer's (clamped to the run's floor and 30), else the run's own."""
    if run is None:
        return None
    try:
        c = float(asked)
    except (TypeError, ValueError):
        return float(run["cutoff"])
    if c != c:      # NaN
        return float(run["cutoff"])
    return round(min(max(c, float(run["floor"])), 30.0), 2)


def reasons(m):
    """A match's field-by-field reasons: [{field, level, weight}] plus the starting weight (how rare a second entry
    is before any field is compared), so the parts add up to the match weight."""
    rows = [{"field": f, "level": lv, "weight": round(float(w), 2)}
            for f, lv, w in zip(m.get("fields") or [], m.get("levels") or [], m.get("fieldWeights") or [])]
    start = round(float(m["weight"]) - sum(r["weight"] for r in rows), 2)
    return rows, start


def match_reason(m, cutoff):
    """The plain one-line reason stored with a match suggestion (no model: a template from the match's fields)."""
    said = "; ".join(r["level"] for r in reasons(m)[0])
    line = (f"Record linkage: “{m['aWritten'] or m['aName']}” and “{m['bWritten'] or m['bName']}”, "
            f"{said}. Weight {m['weight']:.2f}, cutoff {cutoff:.2f}.")
    return line if len(line) <= REASON_MAX else line[:REASON_MAX - 1] + "…"


RULED = (pathlib.Path(__file__).with_name("matches-ruled.cypher")).read_text()
WHAT_IFS = 5        # matches listed with what they would change before anyone presses; later ones wait for a press


def _written(m, side):
    return m.get(f"{side}Written") or m.get(f"{side}Name") or m[side]


def matches(db, cutoff=None, ref=None, what_ifs=WHAT_IFS):
    """The record-linkage matches in the copy at or above the cutoff, with reasons and the guess each became, if any.

    Each row carries `refs` (the two entries and the records the match rests on), `whyNot` (review/why-not/ run on
    the pair, as for a stored guess) and, for a stored row or one of the first `what_ifs` unstored rows, `whatIf`:
    what the nine checks would find if the two entries were one, worked out on a throwaway graph (nothing is written
    to the copy; the suggestion is stored only when the officer decides). `ruled`: pairs an officer has ruled out.

    {"settings", "method", "cutoff", "default", "floor", "rows": [...], "ruled": [...]} or None without a linkage run."""
    run = linkage_run(db)
    if run is None:
        return None
    c = cutoff_of(run, cutoff)
    gs = {frozenset((g["a"], g["b"])): g for g in listing(db) if g["kind"] == "same"}
    rows, script, done = [], None, 0
    for m in _rows(db, MATCHES, {"cutoff": c}):
        rs, start = reasons(m)
        g = gs.get(frozenset((m["a"], m["b"])))
        row = {**m, "reasons": rs, "start": start, "guessId": g["guessId"] if g else None,
               "refs": list(dict.fromkeys([m["a"], m["b"], *(m.get("evidenceIds") or [])]))}
        got = R.why_not_lines(db, {"kind": "same", "a": m["a"], "b": m["b"], "aName": _written(m, "a"),
                                   "bName": _written(m, "b")})
        row["whyNot"], row["whyNotFrom"] = [x for _, x in got], list(dict.fromkeys(n for n, _ in got))
        if g is not None:
            row["whatIf"] = g.get("whatIf")
        elif done < what_ifs:
            script = script or D.dump(db)
            row["whatIf"] = what_if(db, {"kind": "same", "a": m["a"], "b": m["b"], "guessId": "listing"}, ref, script)
            done += 1
        rows.append(row)
    ruled = [dict(r) for r in _rows(db, RULED)]
    return {"settings": run["settings"], "method": run["method"], "cutoff": c, "default": float(run["cutoff"]),
            "floor": float(run["floor"]), "rows": rows, "ruled": ruled}


def match_row(db, a, b, cutoff=None):
    """The one listed match for the pair a, b (no what-if), or Refused; for the server to word a reason off-thread."""
    ms = matches(db, cutoff, what_ifs=0)
    if ms is None:
        raise Refused("this case copy has no record linkage")
    ruled = R.ruled_out(db, "same", None, a, b)
    if ruled:
        raise Refused(R.refusal(ruled))
    m = next((r for r in ms["rows"] if {r["a"], r["b"]} == {a, b}), None)
    if m is None:
        raise Refused(f"{a} and {b} are not a match at or above the cutoff {ms['cutoff']:.2f}")
    if m["guessId"]:
        raise Refused(f"already a suggestion: {m['guessId']}")
    return m


_NOT_PLAIN = re.compile(r"\d|NV-|[\r\n]")


def plain_reason(line):
    """A model-written one-line reason, kept only if it is one line of plain words: no figures, no record ids, at most
    REASON_MAX characters. None otherwise (the template is used)."""
    line = str(line or "").strip().strip('"“”').strip()
    if not line or len(line) > REASON_MAX or _NOT_PLAIN.search(line):
        return None
    return line


def match_guess(db, a, b, cutoff=None, reason=None):
    """The guess a listed match becomes when the officer weighs it: kind 'same', the two entries as refs, a one-line
    reason (the model's when one wrote a plain line, else the template) and the match's fields kept with it. Refused
    when the pair is not a listed match at this cutoff."""
    m = match_row(db, a, b, cutoff)
    c = cutoff_of(linkage_run(db), cutoff)
    said = plain_reason(reason)
    g = check_guess(db, "same", m["a"], m["b"], None, m["refs"], said or match_reason(m, c))
    g.update({"source": "linkage", "matchWeight": m["weight"], "matchCutoff": c,
              "matchSettings": linkage_run(db)["settings"], "reasonBy": "model" if said else "template",
              "matchReasons": json.dumps({"reasons": m["reasons"], "start": m["start"]}, separators=(",", ":"))})
    return g


def add_match(db, case, a, b, cutoff=None, reason=None):
    """Store one listed match as a suggestion on the copy and work out what the nine checks would find with it (the
    same path as the agent's guesses: check, store, what-if). Run on the copy's own thread. Refused → Refused."""
    if _rows(db, "MATCH (c:CaseCopy) WHERE c.sealed = true RETURN 1 AS x"):
        raise Refused("this case copy is sealed: nothing more can be added")
    g = match_guess(db, a, b, cutoff, reason)
    try:
        g = store(db, case, g, f"{LINKAGE_BY} ({g['matchSettings']})")
    except Exception as e:     # noqa: BLE001 - a sealed copy is opened read-only and Relate refuses the write
        if "read" in str(e).lower():
            raise Refused("this case copy is sealed: nothing more can be added") from e
        raise
    w = what_if(db, g, case, D.dump(db))
    g["whatIf"], g["says"] = w, say(w)
    db.execute("MATCH (x:Guess {guessId: $id}) SET x.whatIf = $w, x.says = $s",
               {"id": g["guessId"], "w": json.dumps(w, separators=(",", ":")), "s": g["says"]})
    db.flush()
    g["matchReasons"] = json.loads(g["matchReasons"])
    return g
