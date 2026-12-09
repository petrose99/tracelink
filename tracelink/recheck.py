"""Sealed cases that check themselves again when a record they rested on is amended (step rc1).

A sealed case file holds every record the officer's decision rested on (tracelink/casecopy.py, `seal`). When the office
store receives an amendment that supersedes one of those records (world/corrections.py: an amended return, a reversed
invoice, a corrected director record, a moved bank account), the case runs its checks again: on a throwaway graph made
from the sealed export with the amendment applied, never on the sealed file itself. The result is compared with the
officer's sealed result by checks/recheck.cypher (as `verify_case` does) and kept as a new line in the review ledger:

  "Still holds"       the same findings, citing the same records (the amended ones in their new version);
  "No longer holds"   a finding is gone, changed, or new: the line says what changed, on which date, and which
                      finding it touched, and the case goes back to the officer.

Cases whose records no amendment touches are not opened at all. Which amendments touch which sealed case is one
Cypher over the office store (review/amended.cypher), so the same code serves the demo and a real office store.

    python -m tracelink.recheck                       # re-check every sealed case in cases/ against the amendments
    python -m tracelink.recheck --apply-all           # the corrections stage's amendments for seed 7, then re-check
    python -m tracelink.recheck --demo                # one amendment that answers a sealed case's question, then
                                                      # re-check: that case (and its partner) come back, the rest stay quiet
    python -m tracelink.recheck --office ...          # amendments into / from the office graph server over Bolt

Without --office the amendments are kept in cases/office-amendments.rl, a Relate file standing in for the office
store's later batch (data/demo.rl itself stays read-only).
"""

import argparse
import datetime as dt
import json
import pathlib
import sys
import tempfile

import relate

ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from checks import findings as F  # noqa: E402
from checks import run as checks  # noqa: E402
from tracelink import casecopy as C  # noqa: E402
from tracelink import dump as D  # noqa: E402
from tracelink import review as R  # noqa: E402
from world import corrections as K  # noqa: E402

AMENDED = ROOT / "review" / "amended.cypher"
STORE_NAME = "office-amendments.rl"


def rows_of(db, q, p=None):
    return [dict(r) for r in db.execute(q, p or {})]


def graph_rows(db):
    """(nodes, links) of a graph as tracelink/dump.py's rows."""
    nodes = [{"labels": list(r["n"].labels), "props": dict(r["n"].properties)} for r in db.execute("MATCH (n) RETURN n")]
    links = [{"s": r["s"], "al": list(r["al"]), "type": r["r"].type, "props": dict(r["r"].properties), "e": r["e"],
              "bl": list(r["bl"])}
             for r in db.execute("MATCH (a)-[r]->(b) RETURN a.id AS s, labels(a) AS al, r, b.id AS e, labels(b) AS bl")]
    return nodes, links


def keys_of(script):
    """Every record a case file holds, by the key an amendment names: node ids and register rows' sourcePk."""
    out = set()
    for b in script["batches"]:
        for r in b["rows"] or ():
            if "p" in r and r["p"].get("id") is not None and "s" not in r:
                out.add(r["p"]["id"])
            elif "s" in r and r["p"].get("sourcePk"):
                out.add(r["p"]["sourcePk"])
    return out


def sealed(folder):
    """[(seal, its folder)] for every sealed case file in `folder` (cases/, or a folder of case-file folders). A
    review that a later review follows (step ro2) is left out: it was answered by opening the next one."""
    folder = pathlib.Path(folder)
    out = []
    for p in sorted(folder.glob("*.seal.json")) + sorted(folder.glob("*/*.seal.json")):
        ref, n = C.split_stem(p.name[: -len(".seal.json")])
        if C.current_review(p.parent, ref) != n:
            continue
        try:
            s = json.loads(p.read_text())
            s["result"], s["export"]
        except (ValueError, KeyError):
            continue
        if (p.parent / s["export"]).is_file():
            out.append((s, p.parent))
    return out


def amendments_for(db, keys):
    """The amendments in the office store that supersede any of `keys` (review/amended.cypher)."""
    return [K.from_row(r) for r in rows_of(db, AMENDED.read_text(), {"keys": sorted(keys)})]


def _back(h, swaps):
    """A finding found on the amended graph, with each new record named as the record it replaced (the same record,
    corrected), so it compares with the officer's."""
    why = h.get("why") or ""
    for new, old in swaps.items():
        why = why.replace(new, old)
    return {**h, "why": why, "refs": [swaps.get(x, x) for x in h.get("refs") or []]}


def _day(iso):
    d = dt.date.fromisoformat(str(iso)[:10])
    return f"{d.day} {d.strftime('%B %Y')}"


def _finding(h, names, ref):
    others = [names.get(m, m) for m in h["members"] if m != ref]
    return f"\u201c{h.get('title') or h['check']}\u201d" + (f" with {' and '.join(others)}" if others else "")


def _when_what(a):
    return f"{a['what']} ({_day(a['on'])})"


def recheck_case(seal, folder, amendments, checks_folder=checks.HERE):
    """Re-check one sealed case with `amendments` applied to a throwaway graph made from its sealed export. Returns
    {case, holds, line, amendments, changes, differences, seal}. When it no longer holds, the line names the
    amendments that change the result on their own (each tried alone), else all of them."""
    from tracelink import verify_case as V

    ref = seal["case"]
    script = json.loads((pathlib.Path(folder) / seal["export"]).read_text())
    base = relate.connect(":memory:")
    try:
        C.load(base, script)
        nodes, links = graph_rows(base)
    finally:
        base.close()
    names = {n["props"].get("id"): n["props"].get("label") for n in nodes if "Taxpayer" in n["labels"]}
    with tempfile.TemporaryDirectory(prefix="recheck-") as tmp:
        cf, _ = V.checks_folder(seal["checks"], tmp)

        def diffs_after(amds):
            ns, ls, applied = K.apply_all(nodes, links, amds)
            mem = relate.connect(":memory:")
            try:
                C.load(mem, D.build(ns, ls))
                now = C.case_hits(checks.run(mem, folder=cf or checks_folder), ref)
            finally:
                mem.close()
            swaps = {a["replacement"]: a["supersedes"] for a in amds if a["id"] in applied}
            return F.recheck(seal["result"], [_back(h, swaps) for h in now]), applied

        diffs, applied = diffs_after(amendments)
        used = [a for a in amendments if a["id"] in applied]
        cause = used
        if diffs and len(used) > 1:
            cause = [a for a in used if diffs_after([a])[0]] or used
    parts = []
    for d in diffs:
        if d["what"] == "gone":
            parts.append(f"the finding {_finding(d['officer'], names, ref)} is gone")
        elif d["what"] == "new":
            parts.append(f"there is a new finding, {_finding(d['now'], names, ref)}")
        else:
            parts.append(f"the finding {_finding(d['officer'], names, ref)} changed")
    holds = not diffs
    if holds:
        line = "Still holds after " + "; ".join(_when_what(a) for a in used) + "."
    else:
        line = ("No longer holds: " + "; ".join(_when_what(a) for a in cause) + ", so " + "; ".join(parts) + ".")
    return {"case": ref, "holds": holds, "line": line, "amendments": [a["id"] for a in used],
            "changes": [{"id": a["id"], "on": a["on"], "what": a["what"], "cause": a in cause and not holds,
                         "supersedes": a.get("supersedes"), "replacement": a.get("replacement"),
                         "source": a.get("source"), "label": a.get("label")}
                        for a in used],
            "differences": [{"what": d["what"], "finding": _finding(d["officer"] or d["now"], names, ref),
                             "check": (d["officer"] or d["now"]).get("check"),
                             "members": (d["officer"] or d["now"]).get("members")}
                            for d in diffs],
            "seal": seal.get("sealSha256")}


def entry(r):
    """The review ledger's line for one re-check: a new entry; the sealed original is never changed."""
    return {"decision": "recheck", "case": r["case"], "holds": r["holds"], "line": r["line"],
            "amendments": r["amendments"], "changes": r["changes"], "differences": r["differences"],
            "sealSha256": r["seal"], "officer": "re-checked by itself",
            "at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}


def latest(entries):
    """{case: its latest re-check line} from the ledger."""
    out = {}
    for e in entries:
        if e.get("decision") == "recheck":
            out[e["case"]] = e
    return out


def run(folder, store, ledger=None):
    """Re-check every sealed case in `folder` whose records an amendment in `store` supersedes. One Cypher over the
    store finds them; a case already re-checked against the same amendments is not run again. Returns
    {checked: [result], quiet: [refs not touched], skipped: [refs already re-checked]}."""
    cases = sealed(folder)
    keys = {}
    for seal, where in cases:
        keys[seal["case"]] = keys_of(json.loads((where / seal["export"]).read_text()))
    every = set().union(*keys.values()) if keys else set()
    found = amendments_for(store, every) if every else []
    done = latest(ledger.entries()) if ledger else {}
    out = {"checked": [], "quiet": [], "skipped": [], "amendments": len(found)}
    for seal, where in cases:
        ref = seal["case"]
        mine = [a for a in found if a["supersedes"] in keys[ref]]
        if not mine:
            out["quiet"].append(ref)
            continue
        if ref in done and sorted(done[ref].get("amendments", [])) == sorted(a["id"] for a in mine) \
                and done[ref].get("sealSha256") == seal.get("sealSha256"):
            out["skipped"].append(ref)
            continue
        r = recheck_case(seal, where, mine)
        if ledger:
            ledger.append(entry(r))
        out["checked"].append(r)
    return out


def demo_amendment(folder, seed=7):
    """The amendment the demo path applies: the first sealed case (by reference) with a common-director finding (R4) gets
    its company tax return amended to declare the other firm as a related party, the answer an information request
    hopes for. Built from the sealed export alone (any world). None if no sealed case has such a finding."""
    for seal, where in sorted(sealed(folder), key=lambda x: x[0]["case"]):
        ref = seal["case"]
        pair = [h for h in seal["result"] if len(h["members"]) == 2 and h["check"] == "R4"]
        if not pair:
            continue
        other = next(m for m in pair[0]["members"] if m != ref)
        mem = relate.connect(":memory:")
        try:
            C.load(mem, json.loads((where / seal["export"]).read_text()))
            r = rows_of(mem, "MATCH (t:Taxpayer {id: $a})-[:FILED]->(c:CitReturn), (o:Taxpayer {id: $b}) "
                             "RETURN t.label AS firm, c.id AS ret, o.label AS other ORDER BY c.period DESC LIMIT 1",
                        {"a": ref, "b": other})
        finally:
            mem.close()
        if r:
            return {**K.disclosure(r[0]["ret"], r[0]["firm"], other, r[0]["other"], "2026-02-16", seed=seed),
                    "case": ref}
    return None


def open_store(folder=None, office=False, uri=None):
    """The store amendments are written to and read from: the office graph server (writable) with `office`, else
    cases/office-amendments.rl."""
    if office:
        from tracelink import office as O

        db = O.connect(read_only=False, uri=uri)
        if db is None:
            raise SystemExit("No office store answers: start it with `docker compose up -d office`")
        return db
    path = pathlib.Path(folder or C.CASES) / STORE_NAME
    path.parent.mkdir(parents=True, exist_ok=True)
    db = relate.connect(str(path))
    db.execute("CREATE INDEX amendment_id IF NOT EXISTS FOR (a:Amendment) ON (a.id)")
    return db


def write(db, amendments):
    n = K.write(db, amendments)
    if hasattr(db, "flush"):
        db.flush()
    return n


def main(argv=None):
    from world.generate import build

    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--cases", default=str(C.CASES), help="the folder of sealed case files (default cases/)")
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--apply-all", action="store_true", help="write the corrections stage's amendments first")
    ap.add_argument("--demo", action="store_true", help="write the demo amendment first (see demo_amendment)")
    ap.add_argument("--office", action="store_true", help="amendments in the office graph server over Bolt")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    folder = pathlib.Path(a.cases)
    db = open_store(folder, a.office)
    try:
        if a.apply_all:
            print(f"wrote {write(db, K.corrections(build(a.seed, registers=True), a.seed))} amendments "
                  f"(corrections stage, seed {a.seed})")
        if a.demo:
            d = demo_amendment(folder, a.seed)
            if d is None:
                print("no sealed case with a common-director finding: close one first (Next step, Close the case)")
            else:
                write(db, [d])
                print(f"wrote {d['id']}: {d['what']} ({_day(d['on'])})")
        out = run(folder, db, R.Ledger(folder / "ledger.jsonl"))
    finally:
        db.close()
    if a.json:
        print(json.dumps(out, indent=1))
        return 0
    n = len(out["checked"]) + len(out["quiet"]) + len(out["skipped"])
    print(f"{n} sealed case{'s' * (n != 1)}; {out['amendments']} amendment{'s' * (out['amendments'] != 1)} touch them")
    for r in out["checked"]:
        print(f"  {r['case']}: {r['line']}")
    for ref in out["skipped"]:
        print(f"  {ref}: already re-checked against the same amendments")
    if out["quiet"]:
        print(f"  quiet (no record they rest on changed): {', '.join(out['quiet'])}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
