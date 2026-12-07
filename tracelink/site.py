"""Build the no-install demo: the front-end, its case export and Relate itself, as plain files for any static host.

    python -m tracelink.site                    # -> site/ (from web/dist and data/demo.rl)
    python -m http.server -d site 8090          # try it: http://127.0.0.1:8090

Relate runs in the visitor's browser (WebAssembly, `@relate/relate-wasm`). It cannot open a .rl file, so this
writes the store as a load script (tracelink/dump.py) that the page loads into Relate in a Web Worker. There the
nine checks run again from checks/R*.cypher, and the Graph page's search, expand and Cypher box run on it.

What the site holds, all read from the store through read-only connections (server.World):

  data/meta.json, worklist.json, cases/<ref>.json   the worklist and case files (same as server.py's)
  data/api/...                                       the case API's answers for every firm and case, as files
  data/api/brief/<ref>.json                          the offline brief per firm (the page says there is no model)
  data/graph.json                                    the store as a load script for Relate in the browser
  data/checks.json                                   the nine checks as written, their titles and the export's hits:
                                                     the page compares its own live hits with these, and the
                                                     case copy's queries (a case copy is an in-memory Relate graph)
  data/demo-state.json, data/demo/<ref>.json|.seal.json  the demo's starting state (sh1, showcase-ux.md §6): the build
                                                     runs tracelink/demo_state.py on a throwaway cases folder, the same
                                                     setup server.py runs on a fresh start, and ships its result
                                                     read-only: the closed cases' copy status, seal, letter, close and
                                                     re-check lines, and each sealed plain export with its seal, so
                                                     "Check this case again" can check the export in the browser.
                                                     The open copy with a change waiting stays server-only.

A '+' in a group reference becomes '_' in file names (static hosts differ on '+' in paths).
It never reads data/planted.json.
"""

import argparse
import json
import pathlib
import shutil
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from agent import brief as A  # noqa: E402
from agent import style as S  # noqa: E402
from checks import run as checks  # noqa: E402
from tracelink import dump as dumpmod  # noqa: E402

MARK = ".tracelink-site"
META = '<meta name="tracelink-site" content="static">'


def fname(ref):
    return ref.replace("+", "_")


def checks_file(world):
    """The nine checks as written and the export's hits (members and value), for the page's own comparison."""
    files = [{"id": i, "title": checks.load(i)[0], "cypher": checks.load(i)[2]} for i in checks.IDS]
    hits = [{"check": h["check"], "members": h["members"], "value": h["value"]} for h in world.cases.hits]
    return {"dataAsAt": world.loaded, "files": files, "hits": hits, "copy": copy_queries(), "guess": guess_conf(),
            "explain": explain_conf(), "writing": S.conf(), "routes": route_conf(world.cases.hits)}


def route_conf(hits):
    """Routes (step 4zy) for the browser's worker: the query, the words, and each hit's records and why line, so the
    route's closing block is built from the same findings as on the server."""
    from tracelink import routes as R
    return {**R.conf(), "checkNames": {i: checks.load(i)[0] for i in checks.IDS},
            "hits": [{"check": h["check"], "members": h["members"], "refs": h["refs"], "why": h["why"]} for h in hits]}


def explain_conf():
    """The explanations catalogue (tracelink/explanations.json: read queries, words, which apply) for the browser's
    worker, so the static site tests the same explanations on its own in-memory copies (step 4zi)."""
    from tracelink import explain as X
    return {**X.CAT, "ratio": X.RATIO}


def guess_conf():
    """The guesses' rules and the scripted guesses for the demo cases (tracelink/guesses.py, agent/offline_guesses.json),
    so the browser stores and tests a guess the same way the server does."""
    from checks import findings as F
    from tracelink import guesses as GS
    from tracelink import review as RV
    from world.generate import DERIVE
    script = json.loads((ROOT / "agent" / "offline_guesses.json").read_text())
    return {"derive": list(DERIVE.values()), "derivedTypes": list(DERIVE), "same": sorted(GS.SAME),
            "links": {t: [sorted(a), sorted(b)] for t, (a, b) in GS.LINKS.items()}, "reasonMax": GS.REASON_MAX,
            "script": {"by": script["by"], "cases": script["cases"]},
            "whatIf": F.text(F.WHATIF), "whatIfWrite": F.SIDES.strip(),
            "ruledOut": F.text(RV.RULED_OUT), "carry": F.text(RV.CARRY),
            "whyNot": {"files": RV.why_not_files(), "nothing": RV.NOTHING},
            "matches": {"query": GS.MATCHES, "ruled": GS.RULED, "by": GS.LINKAGE_BY, "whatIfs": GS.WHAT_IFS}}


def copy_queries():
    """The case copy's queries (tracelink/casecopy.py), so the browser copies a case the same way the server does."""
    from tracelink import casecopy as CC
    return {"register": CC.Q_REGISTER, "paid": CC.Q_PAID, "step1": CC.Q_STEP1, "step2Records": CC.Q_STEP2_RECORDS,
            "step2Parties": CC.Q_STEP2_PARTIES, "farEnd": CC.Q_FAR_END, "derived": CC.DERIVED,
            "entities": CC.Q_ENTITIES, "entries": CC.Q_ENTRIES, "matched": CC.Q_MATCHED, "farFirm": CC.Q_FAR_FIRM,
            "records": sorted(CC.RECORDS)}


def build(out, dist=ROOT / "web" / "dist", store=ROOT / "data" / "demo.rl", log=print):
    import server  # the same World the local server answers from

    out, dist = pathlib.Path(out), pathlib.Path(dist)
    if not (dist / "index.html").exists():
        raise SystemExit(f"{dist}/index.html is missing: run npm run build in web/ first")
    if out.exists():
        if not (out / MARK).exists():
            raise SystemExit(f"{out} exists and was not made by this script; not touching it")
        shutil.rmtree(out)
    shutil.copytree(dist, out)
    (out / MARK).write_text("built by python -m tracelink.site\n")
    html = (out / "index.html").read_text()
    if META not in html:
        html = html.replace("</head>", f"  {META}\n  </head>", 1)
    (out / "index.html").write_text(html)

    tmp = tempfile.TemporaryDirectory(prefix="tracelink-site-cases-")
    # The office store is off: the site is built from the demo file alone, whatever runs on this machine.
    world = server.World(store, "off", pathlib.Path(tmp.name) / "cases")
    data = out / "data"

    def put(rel, obj):
        p = data / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(obj, separators=(",", ":"), default=str))

    put("meta.json", world.cases.meta)
    put("worklist.json", world.cases.rows)
    for ref, case in world.cases.cases.items():
        put(f"cases/{fname(ref)}.json", case)

    firms = sorted(world.cases.taxpayers)
    for ref in firms:
        for name, fn in (("", world.case), ("/relationships", world.relationships), ("/drawing", world.drawing)):
            code, body = fn(ref)
            if code == 200:
                put(f"api/case/{ref}{name}.json", {**world.stamp(), **body})
    code, body = world.groups()
    put("api/groups.json", {**world.stamp(), **body})
    for g in world.cases.groups:
        code, body = world.group(g["key"])
        if code == 200:
            put(f"api/group/{fname(g['key'])}.json", {**world.stamp(), **body})
        if len(g["members"]) > 1:      # a group case's one drawing (4zk); a one-firm case uses the firm's own
            code, body = world.drawing(g["key"])
            if code == 200:
                put(f"api/case/{fname(g['key'])}/drawing.json", {**world.stamp(), **body})

    def offline(ref):
        b = A.walk_brief(world.agent_graph, ref, None)     # the procedure with no model: its offline route (4zo)
        b["run"]["texts"] = S.texts(b)                     # the browser checks their wording in its Relate (4zs)
        refs = [r for k in ("findings", "may_say", "ask") for f in b.get(k) or [] for r in f["refs"]]
        refs += [r for s in b["run"]["steps"] for r in s["read"]]
        return {"ref": ref, "name": world.cases.taxpayers[ref]["name"], "question": None, **b,
                "records": world.agent_graph.cards(refs), "seconds": 0, "kept": False}
    for ref in firms:
        put(f"api/brief/{ref}.json", world.agent_pool.submit(offline, ref).result())

    d = world.pool.submit(dumpmod.dump, world.db).result()
    put("graph.json", d)
    put("checks.json", checks_file(world))
    demo = demo_state(world, put, data)
    size = sum(p.stat().st_size for p in out.rglob("*") if p.is_file())
    log(f"{out}: {len(firms)} firms, {len(world.cases.cases)} case files, graph {d['nodes']} nodes / "
        f"{d['relationships']} links, {size / 1e6:.1f} MB in all; demo state: "
        + ", ".join(f"{k} {v}" for k, v in demo.items()))
    world.close()
    tmp.cleanup()
    return out


def demo_state(world, put, data):
    """Run the demo setup (tracelink/demo_state.py) on the world's throwaway cases folder and ship what a visitor reads
    of it: every sealed case's copy status, letter and closed row (close line + re-check), and its sealed plain export
    and seal as files. Nothing here is made up for the site: it is what the server's own code wrote."""
    import server
    from tracelink import casecopy as CC
    from tracelink import demo_state as DS

    state = DS.run(world, say=lambda *_: None)
    closed = world.closed()[1]["closed"]
    folder = world.cases_dir
    copies, letters, shown = {}, {}, {}
    for ref in sorted(closed):
        if not server.FIRM.match(ref):
            continue
        code, st = world.copy_status(ref)
        if code != 200 or st.get("state") != "sealed":
            continue
        seal = json.loads((folder / f"{ref}.seal.json").read_text())
        (data / "demo").mkdir(parents=True, exist_ok=True)
        shutil.copyfile(folder / seal["export"], data / "demo" / f"{ref}.json")
        shutil.copyfile(folder / f"{ref}.seal.json", data / "demo" / f"{ref}.seal.json")
        # the case files live on the build machine, not here: the page reads data/demo/<ref>.json and its seal
        copies[ref] = {**st, "file": None, "shipped": True}
        letters[ref] = world.letter(ref)[1]
        pn = getattr(world.cases, "party_names", {}) or {}
        found = [{"check": h.get("check"), "title": h.get("title", ""), "members": h.get("members", []),
                  "value": h.get("value")} for h in seal.get("result", [])]
        shown[ref] = {"export": f"demo/{ref}.json", "seal": f"demo/{ref}.seal.json",
                      "exportSha256": seal["exportSha256"], "found": found,
                      "names": {m: pn[m] for h in found for m in h["members"] if m in pn},
                      # the browser runs data/checks.json; it can only stand for the officer's checks if they are these
                      "sameChecks": seal["checks"]["sha256"] == CC.checks_version()["sha256"]}
    put("demo-state.json", {"madeBy": state["madeBy"], "at": state["at"], "commit": state["commit"],
                            "batchDated": state["batchDated"], "steps": state["steps"],
                            "closed": {k: v for k, v in closed.items() if k in copies},
                            "copies": copies, "letters": letters, "sealed": shown})
    return {k: ("still holds" if v["holds"] else "no longer holds") for k, v in state["rechecked"].items()}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", default=str(ROOT / "site"))
    ap.add_argument("--dist", default=str(ROOT / "web" / "dist"))
    ap.add_argument("--store", default=str(ROOT / "data" / "demo.rl"))
    a = ap.parse_args(argv)
    build(a.out, a.dist, a.store)


if __name__ == "__main__":
    main()
