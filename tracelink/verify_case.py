"""Check a sealed case file again, without access to the office's systems.

A case file is what the office keeps when a case closes (tracelink/casecopy.py, `seal`): the case's Relate file,
its plain JSON export, and the seal beside them (<ref>.seal.json): both fingerprints, the checks' version, the
Relate version, the officer's result (what the nine checks found for the case on the copy), the review ledger's
decisions on the case, how the officer closed it (outcome and reason, step 4zv) and the date, with a fingerprint
over all of that.

Anyone reviewing the decision (the taxpayer's side, an appeals reviewer, an auditor of the office) can open the
exact records the officer saw and run the checks again:

    python -m tracelink.verify_case examples/case-file/NV-T-047/NV-T-047.seal.json
    python -m tracelink.verify_case cases/NV-T-047.seal.json --expect <the seal fingerprint in the closing letter>

It checks, in order: the seal's own fingerprint (and the one you were given, with --expect); the Relate file's and
the export's fingerprints; which version of the checks to run (checks/ here if its fingerprint matches, else the
sealed commit from git); then it opens a copy of the Relate file with Relate, checks that the model Relate keeps in
it (db.ontology, tracelink/ontology.py) is the sealed one, rebuilds the graph from the export in memory, runs the same nine checks on each and compares with the officer's result (checks/recheck.cypher,
run on Relate); and that each decision in
the seal is on the file's guess too. It prints "same result as the officer's" or exactly what differs. Nothing is
written to the case file; exit code 0 = same, 1 = something differs.
"""

import argparse
import json
import pathlib
import shutil
import subprocess
import sys
import tempfile

import relate

from checks import findings as F
from checks import run as checks
from tracelink import casecopy as C
from tracelink import letter as L
from tracelink import parts as PT
from tracelink import ontology as MODEL

ROOT = C.ROOT
DEMO = ROOT / "examples" / "case-file"

# The demo case file's information request, as the case page builds it from the case brief (web/src/letterStage.ts).
DEMO_LETTER = """Norvale Revenue Office
Reference: NV-T-047
Subject: Request for information

Dear Elm Minerals,

Why we are writing
The company register lists Rosa Lima as a director of Elm Minerals since 17 February 2012 and of Zephyr Pharma since 19 July 2011. Your bank account shows 6 payments between Elm Minerals and Zephyr Pharma in 2025, 278,721.75 XTS in all. A director in common can make two firms related parties. This is a question, not a finding: there may be a lawful reason, and we would like to hear it.

What we would like to know
1. What is the shared director's role in your firm and in Zephyr Pharma, and what did the payments between you buy?
   Company register: Rosa Lima, director of Elm Minerals, since 17 February 2012
   Company register: Rosa Lima, director of Zephyr Pharma, since 19 July 2011
   29 January 2025, from Zephyr Pharma, 34,332.81 XTS
   1 February 2025, to Zephyr Pharma, 55,071.36 XTS
   2 February 2025, from Zephyr Pharma, 42,177.50 XTS
   26 March 2025, from Zephyr Pharma, 58,624.34 XTS
   25 July 2025, to Zephyr Pharma, 59,643.37 XTS
   5 November 2025, from Zephyr Pharma, 28,872.37 XTS

What to send
- the contracts and invoices for the payments listed
- the board minutes approving them
- your list of related parties for the year

If there is a lawful reason
- If the shared director is a professional nominee who sits on many boards and runs neither firm, the director's appointment letters and other board seats would show it.
- If the firms are a group and leaving Zephyr Pharma off the return was an oversight, a corrected return would declare Zephyr Pharma as a related party.
- If the payments were for ordinary goods or services at market prices, invoices and price lists would match the payments.

Please answer by
{28 days after it is sent}

What happens next
When we have your answer, we will tell you in writing whether we need anything else. If we do not hear from you by that date, we will decide on the records we already hold, and we may write to you again.

Yours faithfully,
Demo officer
Made-up case: not for sending
"""


def find_seal(path):
    """The seal for a seal file, a case's .rl or .json, or a folder holding one case file."""
    p = pathlib.Path(path)
    if p.is_dir():
        seals = sorted(p.glob("*.seal.json"))
        if len(seals) != 1:
            raise SystemExit(f"{p}: expected one *.seal.json, found {len(seals)}")
        return seals[0]
    if p.name.endswith(".seal.json"):
        if not p.is_file():
            raise SystemExit(f"no such case file: {p}")
        return p
    q = p.with_name(p.name.split(".")[0] + ".seal.json")
    if q.is_file():
        return q
    raise SystemExit(f"no seal beside {p} (looked for {q.name})")


def _name(h):
    return f"{h['check']} {h.get('title', '')} ({', '.join(h['members'])})"


def compare(officer, now):
    """[plain line] for each difference between the officer's result and this run's (empty = the same). Which findings
    differ, and how, is checks/recheck.cypher run on Relate (checks/findings.py recheck); this only words it."""
    out = []
    for d in F.recheck(officer, now):
        if d["what"] == "gone":
            out.append(f"in the officer's result, not found now: {_name(d['officer'])}")
        elif d["what"] == "new":
            out.append(f"found now, not in the officer's result: {_name(d['now'])}")
        else:
            x, y = d["officer"], d["now"]
            for f in d["fields"]:
                out.append(f"{_name(x)}: {f} was {x[f]!r}, now {y[f]!r}")
            if d["uncited"] or d["cited"]:
                out.append(f"{_name(x)}: records cited differ"
                           + (f"; no longer cited: {', '.join(d['uncited'])}" if d["uncited"] else "")
                           + (f"; newly cited: {', '.join(d['cited'])}" if d["cited"] else ""))
    return out


def contents(db):
    """Every record (by its lasting key) and link (from, type, to) in a graph, as plain strings."""
    nodes = {f"record {r['id']}" for r in db.execute("MATCH (n) WHERE n.id IS NOT NULL RETURN n.id AS id")}
    links = {f"{r['a']} {r['t']} {r['b']}" for r in db.execute(
        "MATCH (a)-[x]->(b) RETURN a.id AS a, type(x) AS t, b.id AS b")}
    return nodes | links


def checks_folder(want, tmp):
    """(folder, how) holding the nine check files whose fingerprint is want['sha256'], or (None, why not)."""
    if C.checks_sha256(checks.HERE) == want["sha256"]:
        return checks.HERE, "the nine checks here are the ones the officer ran"
    if want.get("commit"):
        d = pathlib.Path(tmp) / "checks"
        d.mkdir()
        try:
            for iid in checks.IDS:
                out = subprocess.run(["git", "-C", str(ROOT), "show", f"{want['commit']}:checks/{iid}.cypher"],
                                     capture_output=True, timeout=10)
                if out.returncode != 0:
                    raise OSError(out.stderr.decode().strip())
                (d / f"{iid}.cypher").write_bytes(out.stdout)
        except (OSError, subprocess.SubprocessError) as e:
            return None, f"checks/ here differ and commit {want['commit'][:7]} could not be read from git ({e})"
        if C.checks_sha256(d) == want["sha256"]:
            return d, f"the nine checks the officer ran, taken from git (commit {want['commit'][:7]}); the ones here have changed since"
        return None, f"commit {want['commit'][:7]} does not hold the sealed checks either"
    return None, "checks/ here differ and the seal names no git commit"


def verify(seal_path, expect=None):
    """{ok, lines, problems, ...}: every check in order, each a plain line; problems = what differs."""
    seal_path = pathlib.Path(seal_path)
    folder = seal_path.parent
    try:
        seal = json.loads(seal_path.read_text())
        seal["file"], seal["export"], seal["sha256"], seal["exportSha256"], seal["checks"]["sha256"]
    except (ValueError, KeyError, TypeError) as e:
        raise SystemExit(f"{seal_path}: this seal file is damaged or incomplete ({type(e).__name__}: {e}); "
                         "it is not the office's seal")
    lines, problems = [], []

    def line(ok, what, detail):
        lines.append(("matches    " if ok else "DIFFERENT  ") + what + ": " + detail)
        if not ok:
            problems.append(what + ": " + detail)

    ref = seal.get("case")
    lines.append(f"case file {ref}, sealed {seal.get('sealedAt', '?').replace('T', ' ').replace('Z', ' UTC')}, "
                 f"{seal.get('nodes')} items and {seal.get('relationships')} links in its graph")
    if "sealSha256" not in seal or "result" not in seal:
        raise SystemExit(f"{seal_path}: an older seal without the officer's result; it cannot be checked again")
    own = C.seal_sha256(seal)
    line(own == seal["sealSha256"], "seal", f"fingerprint {own}" + ("" if own == seal["sealSha256"] else
         f" but the seal says {seal['sealSha256']} (the seal was edited after sealing)"))
    if expect:
        line(expect.strip().lower() == own, "fingerprint you were given",
             "matches" if expect.strip().lower() == own else f"{expect.strip()} is not this file's {own}")

    rl, export = folder / seal["file"], folder / seal["export"]
    for what, path, want in (("Relate file", rl, seal["sha256"]), ("plain export", export, seal["exportSha256"])):
        if not path.is_file():
            line(False, what, f"{path.name} is missing")
            continue
        got = C.sha256(path)
        line(got == want, what, f"{path.name}, fingerprint (sha256) {got}" + ("" if got == want else
             f", but the seal says {want}"))

    officer = seal["result"]
    lines.append(f"the officer's result: {len(officer)} finding{'s' * (len(officer) != 1)} for {ref}"
                 + (" (" + "; ".join(_name(h) for h in officer) + ")" if officer else ""))
    if relate.__version__ != seal.get("relate"):
        lines.append(f"note: sealed with Relate {seal.get('relate')}, checked with Relate {relate.__version__}")
    runs = {}
    with tempfile.TemporaryDirectory(prefix="verify-case-") as tmp:
        cf, how = checks_folder(seal["checks"], tmp)
        line(cf is not None, "checks version", how)
        if cf is not None:
            if rl.is_file():
                # Relate opens a copy: the case file itself is never opened (a server holding it locks it).
                work = pathlib.Path(tmp) / rl.name
                shutil.copyfile(rl, work)
                db = relate.connect(str(work), read_only=True)
                try:
                    runs["Relate file"] = C.case_hits(checks.run(db, folder=cf), ref)
                    in_file = contents(db)
                    guesses = {r["id"]: r["s"] for r in db.execute(
                        "MATCH (g:Guess) RETURN g.guessId AS id, g.status AS s")}
                    closed = [dict(r) for r in db.execute(
                        "MATCH (c:CaseCopy) RETURN c.outcome AS outcome, c.closeReason AS reason, c.closedBy AS officer")]
                    on_file = L.read(db)
                    part_on_file = PT.read(db)
                finally:
                    db.close()
                if "model" in seal:     # tm1: the model the file carries in Relate's db.ontology, as sealed
                    try:
                        doc = MODEL.stored(work)
                        got = doc["version"] if doc else None
                    except (RuntimeError, OSError, subprocess.SubprocessError, ValueError) as e:
                        got = f"unreadable ({e})"
                    want = seal["model"]
                    line(got == want, "the model in the Relate file",
                         (f"Tracelink model {got}, kept in the file by Relate (db.ontology), as sealed" if got
                          else "no model in the file, as sealed") if got == want
                         else f"the seal says {want or 'none'}, the Relate file holds {got or 'none'}")
                    if want and want != MODEL.written()["version"]:
                        lines.append(f"note: sealed under model {want}; this code's model is {MODEL.written()['version']}")
                else:
                    lines.append("note: this seal records no model (sealed before the model was kept in the file)")
                for e in seal.get("decisions", []):
                    if e.get("decision") not in ("accept", "reject"):
                        continue     # the letter's steps are checked below, with the letter
                    want = {"accept": "accepted", "reject": "rejected"}.get(e.get("decision"))
                    got = guesses.get(e.get("guessId"))
                    line(got == want, "officer's decision on " + str(e.get("guessId")),
                         f"{e.get('decision')} ({e.get('reason')!r}) is recorded in the Relate file too" if got == want
                         else f"the seal says {e.get('decision')}, the Relate file says {got or 'nothing'}")
                out = seal.get("outcome")
                if out:      # step 4zv: how the officer closed the case, in the seal and on the file's own note
                    got = closed[0] if closed else {}
                    same = all(got.get(k) == out.get(k) for k in ("outcome", "reason", "officer"))
                    line(same, "how the case closed",
                         f"{out.get('outcomeLabel')} ({out.get('reason')!r}), by {out.get('officer')} on "
                         f"{str(out.get('at'))[:10]}, is recorded in the Relate file too" if same
                         else f"the seal says {out.get('outcome')}, the Relate file says {got.get('outcome') or 'nothing'}")
                sp = seal.get("parts")
                if sp:      # step pd1: who prepared the case (and their line) and who decided it
                    pr = part_on_file.get("prepared") or {}
                    same = pr.get("by") == sp.get("preparedBy") and pr.get("wrong") == sp.get("wrong")
                    line(same, "who prepared and who decided",
                         f"{PT.who_line(sp)}; opened in {str(sp.get('opened')).capitalize()}"
                         + (f"; what would show it wrong: {sp.get('wrong')!r}" if sp.get("wrong") else "")
                         + ", recorded in the Relate file too" if same
                         else f"the seal says prepared by {sp.get('preparedBy') or 'nobody'}, the Relate file says "
                              f"{pr.get('by') or 'nobody'}")
                lt = seal.get("letter")
                if lt:      # step 4zv: the information request as signed off, in the seal and on the file's note
                    look = {k: on_file.get(k) for k in L.LOOK if on_file.get(k) not in (None, "")}
                    same = (on_file.get("sha") == lt.get("sha") == L.sha(lt.get("text") or "")
                            and on_file.get("state") == lt.get("state") and look == (lt.get("look") or {}))
                    line(same, "the information request", lt.get("line", "") + f", fingerprint {str(lt.get('sha'))[:8]}; "
                         "the letter's text in the Relate file hashes to it too" if same
                         else f"the seal's letter has fingerprint {str(lt.get('sha'))[:8]}, the Relate file's "
                              f"{str(on_file.get('sha') or 'none')[:8]}")
            if export.is_file():
                try:
                    script = json.loads(export.read_text())
                    mem = relate.connect(":memory:")
                    try:
                        C.load(mem, script)
                        runs["plain export"] = C.case_hits(checks.run(mem, folder=cf), ref)
                        in_export = contents(mem)
                    finally:
                        mem.close()
                except Exception as e:  # noqa: BLE001 - a broken export is a finding, not a crash
                    line(False, "nine checks on the plain export", f"it does not load into Relate ({e})")
    if "Relate file" in runs and "plain export" in runs:
        diff = [f"in the Relate file, not in the export: {x}" for x in sorted(in_file - in_export)]
        diff += [f"in the export, not in the Relate file: {x}" for x in sorted(in_export - in_file)]
        line(not diff, "records", "the Relate file and the export hold the same records and links" if not diff
             else "; ".join(diff[:10]) + (f"; and {len(diff) - 10} more" if len(diff) > 10 else ""))
    if runs:
        lines.append("the officer's result and each run are compared on Relate by checks/recheck.cypher")
    for what, hits in runs.items():
        diff = compare(officer, hits)
        line(not diff, f"nine checks again on the {what}",
             "same result as the officer's" if not diff else "; ".join(diff))
    return {"ok": not problems, "case": ref, "seal": own, "lines": lines, "problems": problems,
            "runs": {k: len(v) for k, v in runs.items()}}


def make_demo(out=DEMO, store=ROOT / "data" / "demo.rl", ref="NV-T-047"):
    """The case file shipped in the repo: NV-T-047 copied from data/demo.rl, the agent's scripted guess ("one firm
    under two names") rejected by the officer, closed with an outcome and sealed; plus a deliberately altered copy for the demonstration (one
    register row taken out of its export: the director link to NV-T-048)."""
    from tracelink import guesses as G
    from tracelink import review as R

    out = pathlib.Path(out)
    src = relate.connect(str(store), read_only=True)
    with tempfile.TemporaryDirectory(prefix="case-file-") as tmp:
        try:
            hits = checks.run(src)
            cc = C.CaseCopy(ref, tmp)
            cc.make(src, "demo file", hits)
            cc.note(check=cc.check(hits))
            ledger = R.Ledger(pathlib.Path(tmp) / "ledger.jsonl")
            # The guess the demo file was first made with (the agent no longer proposes same-firm guesses since
            # step 4zu: record linkage does), stored as it was, so the officer's rejection has something to rest on.
            g = G.store(cc.open(), ref, G.check_guess(
                cc.open(), "same", ref, "NV-T-048", refs=["company-register:NV-T-047:NV-P-047",
                                                          "company-register:NV-T-048:NV-P-047", "PAY-00077"],
                reason="Rosa Lima is on the register of both firms and they pay each other; they may be one "
                       "business under two names."), "scripted demo (no model)")
            reason, officer = R.check_decision(g, "reject", "Different tax numbers, addresses and bank accounts",
                                               g["refs"], None)
            e = ledger.append(R.entry(ref, g, "reject", reason, officer, R.versions(src, g["refs"])))
            R.mark(cc.open(), g["guessId"], "reject", reason, officer, e["at"])
            cc.open().flush()
            # Closed as the case page closes it (step 4zv): the outcome on the copy's note and in the seal.
            # The information request signed off and marked sent first (4zv letter stage), as the page does it.
            lt = L.state({})
            for b in ({"action": "signoff", "text": DEMO_LETTER, "officer": "Demo officer"},
                      {"action": "sent", "officer": "Demo officer"}):
                lt, f = L.act(lt, b)
                ledger.append(L.entry(ref, f))
            L.write(cc.open(), lt)
            c = R.close_entry(ref, R.check_close({"outcome": "request-sent",
                                                  "reason": "Asked for the agreement behind the payments to NV-T-048"},
                                                 [], letter=lt))
            R.mark_closed(cc.open(), c)
            seal = cc.seal(ledger.entries(), c, L.seal_part(lt))
        finally:
            src.close()
        good = out / ref
        if good.exists():
            shutil.rmtree(good)
        good.mkdir(parents=True)
        for p in (cc.path, cc.export, cc.seal_path):
            shutil.copyfile(p, good / p.name)
    bad = out / f"{ref}-altered"
    if bad.exists():
        shutil.rmtree(bad)
    shutil.copytree(good, bad)
    script = json.loads((bad / f"{ref}.json").read_text())
    dropped = 0
    for b in script["batches"]:
        if ":DIRECTS" in b["cypher"] and b["rows"]:
            keep = [r for r in b["rows"] if not (r["s"] == "NV-P-047" and r["e"] == "NV-T-048")]
            dropped += len(b["rows"]) - len(keep)
            b["rows"] = keep
    if dropped != 1:
        raise SystemExit(f"demo alteration expected to drop one register row, dropped {dropped}")
    script["relationships"] -= 1
    (bad / f"{ref}.json").write_text(json.dumps(script, separators=(",", ":"), sort_keys=True))
    (bad / "ALTERED.md").write_text(
        f"# A deliberately altered case file (a demonstration)\n\n"
        f"This is a copy of `../{ref}/` with one record taken out of its plain export, `{ref}.json`: the register row\n"
        f"saying NV-P-047 directs NV-T-048. The seal is unchanged. Run\n\n"
        f"    python -m tracelink.verify_case examples/case-file/{ref}-altered/{ref}.seal.json\n\n"
        f"and it says the export's fingerprint is not the sealed one, and that the nine checks on it no longer give\n"
        f"the officer's result (the common-director finding is gone).\n")
    return seal, good, bad


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("file", nargs="?", help="the seal (<ref>.seal.json), the case's .rl or .json, or its folder")
    ap.add_argument("--expect", help="the seal fingerprint you were given (e.g. in the closing letter)")
    ap.add_argument("--json", action="store_true", help="print the result as JSON")
    ap.add_argument("--make-demo", action="store_true", help="(re)build the demo case files in examples/case-file/")
    a = ap.parse_args(argv)
    if a.make_demo:
        seal, good, bad = make_demo()
        print(f"{good}: sealed, fingerprint {seal['sealSha256']}\n{bad}: the same with one register row taken out")
        return 0
    if not a.file:
        ap.error("give a case file (its .seal.json)")
    r = verify(find_seal(a.file), a.expect)
    if a.json:
        print(json.dumps(r, indent=1))
    else:
        print("\n".join(r["lines"]))
        print()
        if r["ok"]:
            print(f"SAME RESULT AS THE OFFICER'S. Seal fingerprint {r['seal']}")
            if not a.expect:
                print("This shows the files match their own seal. To know it is the office's seal, run it again with "
                      "--expect and the fingerprint the office gave you (e.g. in the closing letter).")
        else:
            n = len(r["problems"])
            print(f"NOT THE OFFICER'S CASE FILE AS SEALED: {n} thing{'s' * (n != 1)} differ{'s' * (n == 1)}.")
    return 0 if r["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
