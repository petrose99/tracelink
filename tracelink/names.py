"""One firm, many spellings: find a taxpayer, person or foreign party by name, however a source system wrote it.

The register, customs and the banks each keep their own copy of a name. Customs entries are typed from the entry
form ("ELM MINRALS (PTY)"), banks keep an upper-case, cut-off copy ("ELM MINERALS"), and big registers hold typos
and abbreviations. One Relate full-text index (`names`, built by world/generate.py `write()`) covers every copy:

    CREATE FULLTEXT INDEX names FOR (n:Taxpayer|Person|ForeignParty|ClearingAgent|Declaration|BankAccount)
           ON EACH [n.label, n.importerName, n.holderName]

A spelling is put under a taxpayer only when a record ties it there:
  - the taxpayer register itself (the register name);
  - a customs entry, which quotes the importer's tax number (its IMPORTED_BY link);
  - a bank account the bank lists as the party's (bank records carry no tax number; an account held by
    more than one party ties its spelling to none of them).
Two register entries with the same name are never merged: different tax numbers or person ids are different
taxpayers or people. They come back side by side, each saying who shares its name and what (if anything) they share.

The same steps run in the browser (web/src/relate/explorer.ts `findNames`); tests/test_names.py checks both.
"""

import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from world.generate import NAME_INDEX as INDEX  # noqa: E402,F401

RAW = 60          # index hits read per query
# Words that say what kind of company it is, not which one: a customs "(PTY)" must not stop the register name matching.
STOP = {"pty", "ltd", "limited", "co", "cc", "inc", "plc", "sa", "gmbh", "group", "the", "and", "of", "or", "not",
        "to"}
KIND = {"Taxpayer": "Firm", "Person": "Person", "ForeignParty": "Foreign party", "ClearingAgent": "Clearing agent"}

HITS = """
CALL db.index.fulltext.queryNodes('names', $q) YIELD node, score
WITH node, score LIMIT $raw
OPTIONAL MATCH (node)-[:IMPORTED_BY]->(imp:Taxpayer)
OPTIONAL MATCH (h)-[:HOLDS]->(node)
WITH node, score, imp, collect(h) AS hs
RETURN node.id AS id, labels(node) AS labels, node.label AS label, node.importerName AS importerName,
       node.holderName AS holderName, score, imp.id AS impId, imp.label AS impLabel,
       [x IN hs | {id: x.id, label: x.label, labels: labels(x)}] AS holders"""

SAME_NAME = """
MATCH (p) WHERE p.id IN $ids AND (p:Person OR p:Taxpayer)
MATCH (o) WHERE o.id <> p.id AND labels(o) = labels(p) AND toLower(o.label) = toLower(p.label)
OPTIONAL MATCH (p)-[:DIRECTS|OWNS]->(t:Taxpayer)<-[:DIRECTS|OWNS]-(o)
OPTIONAL MATCH (p)-[:HOLDS]->(b:BankAccount)<-[:HOLDS]-(o)
OPTIONAL MATCH (p)-[:LOCATED_AT]->(a:Address)<-[:LOCATED_AT]-(o)
OPTIONAL MATCH (p)<-[:DIRECTS|OWNS]-(d:Person)-[:DIRECTS|OWNS]->(o)
RETURN p.id AS id, o.id AS other, o.label AS otherLabel, collect(DISTINCT t.id) AS firms,
       collect(DISTINCT b.id) AS accounts, collect(DISTINCT a.id) AS addresses, collect(DISTINCT d.id) AS directors
ORDER BY id, other"""


def words(text):
    return [w for w in re.findall(r"[a-z0-9]+", str(text or "").lower()) if len(w) > 1 and w not in STOP][:6]


def term(w, last):
    """A word as a full-text term: short words and the word still being typed match as a prefix, the rest allow
    a slip of the pen (Relate's fuzzy match, up to two edits)."""
    if len(w) < 4:
        return w + "*"
    return w + "*" if last else w + "~"


def queries(text):
    """The full-text queries for what the officer typed: every word (AND), then any word (OR) if that finds little.
    The last word goes in twice, once as typed so far (prefix) and once allowing a slip (fuzzy)."""
    ws = words(text)
    if not ws:
        return []
    head = [term(w, False) for w in ws[:-1]]
    last = ws[-1]
    lasts = [term(last, True)] + ([term(last, False)] if len(last) >= 4 else [])
    out = [" AND ".join(head + [x]) for x in lasts]
    if len(ws) > 1:
        out.append(" OR ".join(term(w, False) for w in ws))
    return out


def source_of(h):
    """(entity id, entity label, entity labels, spelling, where, record id, why) for one index hit, or None when no
    record ties the spelling to one party."""
    labels = list(h["labels"])
    if "Declaration" in labels:
        if not h.get("impId") or not h.get("importerName"):
            return None
        return (h["impId"], h["impLabel"], ["Taxpayer"], h["importerName"], "customs entry", h["id"],
                f"customs entries quote tax number {h['impId']}")
    if "BankAccount" in labels:
        hs = h.get("holders") or []
        if len(hs) != 1 or not h.get("holderName"):
            return None
        x = hs[0]
        return (x["id"], x["label"], list(x["labels"]), h["holderName"], "bank account", h["id"],
                f"the bank lists {h['id']} as the account of {x['id']}")
    kind = next((k for k in KIND if k in labels), None)
    if not kind:
        return None
    where = {"Taxpayer": "taxpayer register", "Person": "company register"}.get(kind, "register")
    return (h["id"], h["label"], [kind], h["label"], where, h["id"], "the register's own name")


def kind_of(labels):
    return next((k for k in KIND if k in labels), labels[0] if labels else "")


def find(rows, text, limit=10):
    """Parties whose name, in any source, is close to `text`. `rows(cypher, params)` runs read-only Cypher and
    returns a list of dicts. Each result: id, name (register), kind, spellings (each with where it is written,
    the record, how many records and why it belongs to this party), exact (all words matched) and, for a name
    another register entry shares, `sameName` (who, and what they share): kept apart either way."""
    qs = queries(text)
    if not qs:
        return []
    found, order = {}, []
    for i, q in enumerate(qs):
        exact = i < len(qs) - (1 if len(words(text)) > 1 else 0)
        if not exact and len(order) >= 5:
            break
        try:
            hits = rows(HITS, {"q": q, "raw": RAW})
        except Exception:      # a store built before the index: no spelling search, the rest still works
            return []
        for h in hits:
            s = source_of(h)
            if not s:
                continue
            eid, label, labels, spelt, where, rec, why = s
            e = found.get(eid)
            if e is None:
                e = found[eid] = {"id": eid, "name": label, "kind": kind_of(labels), "score": 0.0, "exact": exact,
                                  "spellings": {}}
                order.append(eid)
            e["score"] = max(e["score"], float(h["score"] or 0))
            e["exact"] = e["exact"] or exact
            sp = e["spellings"].setdefault((spelt, where), {"text": spelt, "where": where, "seen": set(), "why": why})
            sp["seen"].add(rec)
    out = sorted(found.values(), key=lambda e: (not e["exact"], -round(e["score"], 6), e["id"]))[:limit]
    same = {}
    ids = [e["id"] for e in out if e["kind"] in ("Taxpayer", "Person")]
    if ids:
        for r in rows(SAME_NAME, {"ids": ids}):
            same.setdefault(r["id"], []).append(apart(r))
    for e in out:
        for sp in e["spellings"].values():
            seen = sorted(sp.pop("seen"))
            sp["records"], sp["count"] = seen[:3], len(seen)
        e["spellings"] = sorted(e["spellings"].values(), key=lambda s: (s["where"] != "taxpayer register" and
                                                                         s["where"] != "company register",
                                                                         -s["count"], s["text"]))
        e["score"] = round(e["score"], 4)
        if e["id"] in same:
            e["sameName"] = same[e["id"]]
    return out


def apart(r):
    """Why two register entries with one name stay two parties, in words."""
    shared = [(r["firms"], "named on firm"), (r["directors"], "director"), (r["accounts"], "bank account"),
              (r["addresses"], "address")]
    has = [f"{w} {', '.join(sorted(v)[:3])}" for v, w in shared if v]
    who = "person" if r["other"].startswith("NV-P") else "taxpayer"
    if has:
        why = (f"Same name as {r['other']}, another {who} on the register. Kept apart: different "
               f"{'person ids' if who == 'person' else 'tax numbers'}, but they share {'; '.join(has)}: "
               "check whether they are one.")
    else:
        why = (f"Same name as {r['other']}, another {who} on the register. Kept apart: different "
               f"{'person ids' if who == 'person' else 'tax numbers'}, and they share no firm, bank account, "
               "address or director.")
    return {"other": r["other"], "otherName": r["otherLabel"], "shares": has, "why": why}


def found_as(e, typed):
    """The spelling to show next to a result: another source's spelling that holds every typed word (as typed so
    far) when the register name does not. None when the register name matches, or nothing matches word for word."""
    ws = words(typed)

    def holds(text):
        have = words(text)
        return bool(ws) and all(any(h.startswith(w) for h in have) for w in ws)

    if holds(e["name"]):
        return None
    other = [s for s in e["spellings"] if s["text"] != e["name"] and holds(s["text"])]
    if not other:
        return None
    s = max(other, key=lambda s: (s["count"], s["text"]))
    return {"text": s["text"], "where": s["where"], "records": s["records"], "count": s["count"], "why": s["why"]}

SPELT = """
MATCH (t {id: $id})
OPTIONAL MATCH (d:Declaration)-[:IMPORTED_BY]->(t)
WITH t, collect(d) AS ds
OPTIONAL MATCH (t)-[:HOLDS]->(b:BankAccount)
WITH t, ds, collect(b) AS bs
RETURN t.label AS label,
       [x IN ds WHERE x.importerName IS NOT NULL | {text: x.importerName, rec: x.id}] AS customs,
       [x IN bs WHERE x.holderName IS NOT NULL | {text: x.holderName, rec: x.id}] AS bank"""


def spellings_of(rows, nid):
    """How other source systems write this party's name, where it differs from the register: each spelling with
    where it is written, how many records, the first three record ids and why it is this party's."""
    try:
        got = rows(SPELT, {"id": nid})
    except Exception:
        return []
    if not got or not got[0]["label"]:
        return []
    r = got[0]
    by = {}
    for where, xs, why in (("customs entry", r["customs"], f"customs entries quote tax number {nid}"),
                           ("bank account", r["bank"], f"the bank lists the account as {nid}'s")):
        for x in xs or []:
            if x["text"].lower() == r["label"].lower():     # the register name in capitals is no other spelling
                continue
            by.setdefault((x["text"], where), {"text": x["text"], "where": where, "seen": set(), "why": why})["seen"].add(x["rec"])
    out = []
    for s in by.values():
        seen = sorted(s.pop("seen"))
        out.append({**s, "records": seen[:3], "count": len(seen)})
    return sorted(out, key=lambda s: (s["where"], -s["count"], s["text"]))
