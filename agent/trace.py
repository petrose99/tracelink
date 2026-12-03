"""Each Brief me run, kept as a small graph in the case's own copy (step 4zo).

The procedure (agent/procedures/brief.yaml) says which paths a brief may take; a run records which path it did take
and which records each step read. Written to the case copy (cases/<ref>.rl, the writable working file of step 4i),
never to the office store. No prompts, no model answers' raw text and no keys are stored: only step names, times,
input names, a one-line summary per step and record ids.

    (:Procedure {id, name, version, title})-[:HAS_STEP]->(:Step {id, name, kind, label})
    (:Step)-[:NEXT]->(:Step)                         file order
    (:Step)-[:ROUTES_TO {when}]->(:Step)             a router's route, or a model step's way out when it fails
    (:AgentRun {id, started, model, outcome, ms, case})-[:OF_PROCEDURE]->(:Procedure)
    (:AgentRun)-[:FIRST]->(:StepRun {id, step, seq, ms, inputKeys, summary, read})-[:THEN]->(:StepRun) ...
    (:StepRun)-[:OF_STEP]->(:Step)
    (:StepRun)-[:READ]->(record)                      every record the step read or cited that is in the copy

Every node has an `id` (procedure:brief@1, step:brief@1/gather, run-..., run-.../0), so the case file's export and
seal (tracelink/dump.py, which matches nodes on `id`) carry the runs too. `read` on a StepRun keeps all the ids, including register rows (the source record behind a link, not a node).
The two questions on the trace are plain Cypher files beside the procedure: untaken.cypher (moves the procedure
allows that no run has taken) and run-path.cypher (one run's path).
"""

import json
import pathlib

from agent import runtime as R

HERE = pathlib.Path(__file__).resolve().parent / "procedures"


def query(name):
    """The Cypher of agent/procedures/<name>.cypher, comment lines dropped."""
    text = (HERE / f"{name}.cypher").read_text()
    return "\n".join(ln for ln in text.splitlines() if not ln.lstrip().startswith("//")).strip()


def _key(proc, step):
    return f"step:{proc['procedure']}@{proc['version']}/{step}"


def write_procedure(db, proc):
    """The procedure's steps and moves, once per version (MERGE: writing it again changes nothing)."""
    p = {"name": proc["procedure"], "version": proc["version"]}
    db.execute("MERGE (p:Procedure {id: $pid}) SET p.name = $name, p.version = $version, p.title = $title",
               {**p, "pid": f"procedure:{proc['procedure']}@{proc['version']}",
                "title": proc.get("title") or proc["procedure"]})
    for s in proc["steps"]:
        db.execute("MATCH (p:Procedure {name: $name, version: $version}) "
                   "MERGE (s:Step {id: $key}) SET s.name = $step, s.kind = $kind, s.label = $label "
                   "MERGE (p)-[:HAS_STEP]->(s)",
                   {**p, "key": _key(proc, s["name"]), "step": s["name"], "kind": s["kind"],
                    "label": s.get("label") or s["name"]})
    for a, b, t, when in R.edges(proc):
        rel = "NEXT" if t == "NEXT" else "ROUTES_TO {when: $when}"
        db.execute(f"MATCH (a:Step {{id: $a}}), (b:Step {{id: $b}}) MERGE (a)-[:{rel}]->(b)",
                   {"a": _key(proc, a), "b": _key(proc, b), "when": when})


def write_run(db, proc, run, case=None):
    """One run's path. Returns how many READ links it made (records the step read that are in this copy)."""
    write_procedure(db, proc)
    db.execute("MATCH (p:Procedure {name: $name, version: $version}) "
               "CREATE (r:AgentRun {id: $id, started: $started, model: $model, outcome: $outcome, ms: $ms, "
               "case: $case})-[:OF_PROCEDURE]->(p)",
               {"name": proc["procedure"], "version": proc["version"], "id": run["id"], "started": run["started"],
                "model": run.get("model") or "none", "outcome": run["outcome"], "ms": run["ms"],
                "case": case or ""})
    reads, prev = 0, None
    for i, s in enumerate(run["steps"]):
        sid = f"{run['id']}/{i}"
        db.execute("MATCH (st:Step {id: $key}) CREATE (x:StepRun {id: $id, run: $run, step: $step, seq: $seq, "
                   "ms: $ms, inputKeys: $keys, summary: $summary, read: $read})-[:OF_STEP]->(st)",
                   {"key": _key(proc, s["step"]), "id": sid, "run": run["id"], "step": s["step"], "seq": i,
                    "ms": s["ms"], "keys": s["inputKeys"], "summary": s["summary"], "read": s["read"]})
        if prev is None:
            db.execute("MATCH (r:AgentRun {id: $run}), (x:StepRun {id: $id}) CREATE (r)-[:FIRST]->(x)",
                       {"run": run["id"], "id": sid})
        else:
            db.execute("MATCH (a:StepRun {id: $a}), (b:StepRun {id: $b}) CREATE (a)-[:THEN]->(b)",
                       {"a": prev, "b": sid})
        if s["read"]:
            got = list(db.execute(
                "MATCH (x:StepRun {id: $id}) UNWIND $ids AS i MATCH (n {id: i}) "
                "WHERE NOT n:StepRun AND NOT n:AgentRun AND NOT n:Step AND NOT n:Procedure CREATE (x)-[:READ]->(n) RETURN count(*) AS n",
                {"id": sid, "ids": s["read"]}))
            reads += got[0]["n"] if got else 0
        prev = sid
    db.flush()
    return reads


def read_runs(db):
    """Every run kept in this copy, as the dicts write_run takes (oldest first): for "Get changes", which makes the
    copy again and puts the runs back."""
    runs = []
    for r in db.execute("MATCH (r:AgentRun) RETURN properties(r) AS r ORDER BY r.started, r.id"):
        r = dict(r["r"])
        steps = [dict(x["s"]) for x in db.execute(
            "MATCH (x:StepRun {run: $id}) RETURN properties(x) AS s ORDER BY x.seq", {"id": r["id"]})]
        runs.append({"id": r["id"], "procedure": "brief", "started": r["started"], "model": r["model"],
                     "outcome": r["outcome"], "ms": r["ms"], "case": r.get("case"),
                     "steps": [{"step": s["step"], "kind": None, "ms": s["ms"], "inputKeys": list(s["inputKeys"]),
                                "summary": s["summary"], "read": list(s["read"])} for s in steps]})
    return runs


def run_path(db, run_id):
    return [dict(r) for r in db.execute(query("run-path"), {"run": run_id})]


def untaken(db, name="brief", version=1):
    return [dict(r) for r in db.execute(query("untaken"), {"procedure": name, "version": version})]


def main(argv=None):
    """python -m agent.trace cases/NV-T-047.rl : the runs kept in a case copy and the moves no run has taken."""
    import argparse
    import relate
    ap = argparse.ArgumentParser(description=main.__doc__.split(":")[0])
    ap.add_argument("copy")
    a = ap.parse_args(argv)
    db = relate.connect(a.copy, read_only=True)
    try:
        for r in read_runs(db):
            print(f"{r['id']}  {r['outcome']}  {r['ms']} ms  model {r['model']}")
            for s in run_path(db, r["id"]):
                print(f"   {s['step']:<14} {s['ms']:>6} ms  read {s['records']:>3}  {s['summary']}")
        print("\nMoves no run has taken yet:")
        print(json.dumps(untaken(db), indent=1))
    finally:
        db.close()


if __name__ == "__main__":
    main()
