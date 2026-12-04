"""The agent works on the case copy: it reads the copy and may propose guesses, through two narrow tools only.

The case copy (tracelink/casecopy.py) is the one place the agent may write, and only guesses (tracelink/guesses.py):
  propose_link            a register link the records hint at (DIRECTS, OWNS, HOLDS, LOCATED_AT);
  propose_same_taxpayer   two register entries that may be one firm, one person or one party abroad.
Its free Cypher on the copy stays read-only: the copy's connection can write, so any query that is not a plain read
is refused before it runs. After each guess the SERVER makes it real in a throwaway in-memory Relate graph, reruns
the nine checks and tells the agent (and later the officer) what changed. What the agent says a check does counts
for nothing. Guesses never become records; the officer decides (step 4ze).

With no model key, a scripted set of guesses for the demo cases (agent/offline_guesses.json) goes through the same
tools, so the page works offline too.

    python -m agent.propose NV-T-043            # make the case copy if needed, then propose on it
"""

import argparse
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from agent import brief as B  # noqa: E402
from agent import style as S  # noqa: E402
from agent.graph import MAX_ROWS, TOOLS, Graph, call, plain  # noqa: E402
from checks import run as checks  # noqa: E402
from tracelink import dump as D  # noqa: E402
from tracelink import guesses as G  # noqa: E402
from tracelink import review as R  # noqa: E402

SCRIPT = ROOT / "agent" / "offline_guesses.json"
MAX_TURNS = 12
MAX_GUESSES = 4

# ---------- read-only on a writable connection ----------
_STRINGS = re.compile(r"'(?:\\.|[^'\\])*'|\"(?:\\.|[^\"\\])*\"|`[^`]*`")
_COMMENTS = re.compile(r"//[^\n]*|/\*.*?\*/", re.S)
_WRITE = re.compile(r"(?<![.\w$])(CREATE|MERGE|SET|DELETE|DETACH|REMOVE|DROP|LOAD|FOREACH|ALTER|INSERT)(?!\w)", re.I)
_PROC = re.compile(r"(?<![.\w$])CALL\s+(?!\{)", re.I)


def not_a_read(query):
    """Why a query is refused on the case copy (None when it is a plain read). Strings and comments are ignored, so
    a name containing 'set' still passes; any write clause or procedure call does not."""
    q = _COMMENTS.sub(" ", _STRINGS.sub("''", query or ""))
    m = _WRITE.search(q)
    if m:
        return (f"{m.group(1).upper()} is refused: on the case copy you may only read; propose a guess with "
                "propose_link or propose_same_taxpayer instead")
    if _PROC.search(q):
        return "procedure calls are refused on the case copy; use plain MATCH ... RETURN"
    return None


class OnThread:
    """A connection-like object for agent/graph.py's tools: each query runs on the case copy's own thread (`run`), and
    comes back as plain values (Relate's objects stay on that thread)."""

    def __init__(self, run):
        self.run = run

    def execute(self, q, p=None):
        return self.run(lambda db: [{k: plain(v) for k, v in dict(r).items()} for r in db.execute(q, p or {})])


class CopyGraph(Graph):
    """agent/graph.py's read tools over the case copy (through OnThread), with the read-only guard on `cypher`."""

    def __init__(self, run):   # noqa: super().__init__ opens a file; here the copy's thread holds it
        self.store = "case copy"
        self.db = OnThread(run)
        self.params = checks.params(self.db)
        self._hits = None

    def cypher(self, query, params=None):
        why = not_a_read(query)
        if why:
            return {"error": why}
        try:
            out = self.rows(query, params or {})
        except Exception as e:      # noqa: BLE001
            return {"error": str(e)[:500]}
        return {"rows": out[:MAX_ROWS], "truncated": len(out) > MAX_ROWS}


class Desk:
    """One case copy as the agent sees it: reads through CopyGraph, guesses through propose()."""

    def __init__(self, run, ref, by, rejected=()):
        self.run, self.ref, self.by = run, ref, by
        self.rejected = list(rejected or [])     # the officers' rejections: carried into the copy, refused in code
        self.carried = False
        self.graph = CopyGraph(run)
        self.made, self.refused = [], []

    def propose(self, kind, a, b, type_=None, refs=(), reason=""):
        """Check, store and work out the effect of one guess, all on the copy's thread. Refused → {'error': why}."""
        if len(self.made) >= MAX_GUESSES:
            return self._no(kind, a, b, type_, f"at most {MAX_GUESSES} guesses per run")

        def work(db):
            if _sealed(db):
                raise G.Refused("this case copy is sealed: nothing more can be added")
            if not self.carried:      # the rejections become links in the copy; check_guess asks Relate for them
                R.carry(db, self.rejected)
                self.carried = True
            g = G.check_guess(db, kind, a, b, type_, refs, reason)
            try:
                g = G.store(db, self.ref, g, self.by)
            except Exception as e:     # noqa: BLE001 - a sealed copy is opened read-only and Relate refuses the write
                if "read" in str(e).lower():
                    raise G.Refused("this case copy is sealed: nothing more can be added") from e
                raise
            w = G.what_if(db, g, self.ref, D.dump(db))
            g["whatIf"], g["says"] = w, G.say(w)
            db.execute("MATCH (x:Guess {guessId: $id}) SET x.whatIf = $w, x.says = $s",
                       {"id": g["guessId"], "w": json.dumps(w, separators=(",", ":")), "s": g["says"]})
            db.flush()
            return g
        try:
            g = self.run(work)
        except G.Refused as e:
            return self._no(kind, a, b, type_, str(e))
        self.made.append(g)
        return {"stored": g["guessId"], "says": g["says"],
                "note": "Stored as a guess on the case copy, not a record. The officer decides."}

    def _no(self, kind, a, b, type_, why):
        self.refused.append({"kind": kind, "type": type_, "a": a, "b": b, "error": why})
        return {"error": why}


def _sealed(db):
    """A sealed copy is opened read-only; a copy marked sealed (static export) is also refused."""
    try:
        return bool([dict(r) for r in db.execute("MATCH (c:CaseCopy) WHERE c.sealed = true RETURN 1 AS x")])
    except Exception:   # noqa: BLE001
        return False


READ_TOOLS = ["taxpayer", "money", "find_name", "run_checks", "record", "cypher"]
PROPOSE = {
    "propose_link": ("Propose a register link the records hint at but the register lacks. Stored as a guess on the "
                     "case copy, never a record; the server then tells you what the nine checks would find with it. "
                     "type: DIRECTS (person to firm), OWNS (person, party abroad or firm to firm), HOLDS (firm to "
                     "bank account), LOCATED_AT (firm to address).",
                     {"a": "id of the person, party or firm the link starts at", "b": "id of the firm, account or "
                      "address it goes to", "type": "DIRECTS, OWNS, HOLDS or LOCATED_AT",
                      "refs": "the record ids the guess rests on", "reason": "one line: why"}),
    "propose_same_taxpayer": ("Propose that two register entries are one and the same (two firms, two people or two "
                              "parties abroad). Stored as a guess, never a record; the server tells you what the "
                              "nine checks would find if it were true.",
                              {"a": "id of the first entry", "b": "id of the second entry",
                               "refs": "the record ids the guess rests on", "reason": "one line: why"}),
}

SYSTEM = """You are a case agent at the Norvale Revenue Office, working on ONE case's own copy of the records (a
Relate graph). Look for links the records hint at but the register does not hold: an owner or director nobody
declared, two register entries that are one firm or one person. You may read with the tools, and you may propose
at most four guesses with propose_link or propose_same_taxpayer.

Rules:
- A guess is a question for the officer, not a finding. Propose one only when records point to it, cite them in
  `refs` (ids a tool returned), and give a one-line reason in plain words.
- In Cypher every node's id is the `id` property; `label` is its name. You can only read: writes are refused.
- After each guess the server tells you what the nine checks would find with it. That is the only word on it.
- Two entries with the same name are not the same by that alone: say what else ties them (tax number, address,
  account, director).
When you are done, reply with JSON only: {"summary": "one or two sentences on what you proposed and why"}.

""" + S.PROMPT


def tool_specs():
    specs = [s for s in B.tool_specs() if s["function"]["name"] in READ_TOOLS]
    for name, (desc, args) in PROPOSE.items():
        props = {k: ({"type": "array", "items": {"type": "string"}} if k == "refs" else {"type": "string"})
                 | {"description": v} for k, v in args.items()}
        specs.append({"type": "function", "function": {"name": name, "description": desc,
                      "parameters": {"type": "object", "properties": props, "required": list(args)}}})
    return specs


def dispatch(desk, name, args):
    if name == "propose_link":
        return desk.propose("link", args.get("a"), args.get("b"), args.get("type"), args.get("refs") or [],
                            args.get("reason"))
    if name == "propose_same_taxpayer":
        return desk.propose("same", args.get("a"), args.get("b"), None, args.get("refs") or [], args.get("reason"))
    if name not in READ_TOOLS:
        return {"error": f"unknown tool {name}"}
    return call(desk.graph, name, args)


EMPTY = "The model gave no suggestions."


def scripted(ref, path=SCRIPT):
    data = json.loads(pathlib.Path(path).read_text())
    return data["by"], data["cases"].get(ref) or []


def investigate(run, ref, cfg=None, log=None, script=SCRIPT, rejected=()):
    """Propose guesses on the case copy of `ref`; `run(fn)` runs fn(connection) on the copy's own thread. With no
    model config the scripted guesses for the demo cases are used. Returns what was stored and what was refused.
    `rejected`: the officers' rejections (review file rows or ledger lines); they are carried into the copy as links
    and a guess an officer ruled out is refused with the officer's reason."""
    cfg = cfg if cfg is not None else B.config()     # False: scripted, whatever the environment says
    steps = []
    if not cfg:
        by, plan = scripted(ref, script)
        desk = Desk(run, ref, by, rejected)
        for p in plan:
            dispatch(desk, p["tool"], p["args"])
            steps.append({"tool": p["tool"], "args": p["args"]})
        summary = (f"{len(desk.made)} scripted suggestion{'s' if len(desk.made) != 1 else ''} for this demo case."
                   if plan else "No scripted suggestions for this case. With a model key the agent looks for its own.")
        return _out(desk, "scripted", None, summary, steps, cfg)
    desk = Desk(run, ref, cfg["model"], rejected)
    specs = tool_specs()
    messages = [{"role": "system", "content": SYSTEM},
                {"role": "user", "content": f"The case is taxpayer {ref}. Look for links the register is missing."}]
    try:
        for _ in range(MAX_TURNS):
            msg = B.ask_model(messages, cfg, specs)
            messages.append({k: v for k, v in msg.items() if k in ("role", "content", "tool_calls")})
            calls = msg.get("tool_calls") or []
            if not calls:
                break
            for c in calls:
                name = c["function"]["name"]
                try:
                    args = json.loads(c["function"].get("arguments") or "{}")
                except ValueError:
                    args = {}
                result = dispatch(desk, name, args)
                steps.append({"tool": name, "args": args})
                if log:
                    log(name, args)
                messages.append({"role": "tool", "tool_call_id": c["id"], "content": json.dumps(result)[:12000]})
        else:
            msg = {"content": ""}
        try:
            summary = str(B.parse_final(msg.get("content")).get("summary") or "")
        except (ValueError, AttributeError):
            summary = ""
        if desk.made or desk.refused:
            return _out(desk, "agent", cfg["model"], summary, steps, cfg)
        why = EMPTY      # the model answered but proposed nothing: never a blank card (step 4zm)
    except B.ModelDown as e:
        why = f"No model answered ({e})."
        if desk.made:
            return {**_out(desk, "agent", cfg["model"], "", steps, cfg), "note": why}
    return {**investigate(run, ref, cfg=False, script=script, rejected=rejected), "tried": cfg.get("tried", []),
            "usage": B.usage(cfg), "fallback": True, "note": why + " These are the scripted guesses for the demo case."}


def _out(desk, mode, model, summary, steps, cfg):
    return {"ref": desk.ref, "mode": mode, "model": model, "summary": summary, "made": [g["guessId"] for g in desk.made],
            "refused": desk.refused, "steps": steps, "tried": (cfg or {}).get("tried", []), "usage": B.usage(cfg)}


def main(argv=None):
    from tracelink import casecopy as CC
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("ref")
    ap.add_argument("--out", default=str(CC.CASES))
    a = ap.parse_args(argv)
    cc = CC.CaseCopy(a.ref, a.out)
    if not cc.exists():
        CC.main([a.ref, "--out", a.out])
    try:
        res = investigate(lambda fn: fn(cc.open()), a.ref, log=lambda n, x: print(f"  · {n} {json.dumps(x)[:120]}"),
                          rejected=R.Ledger(pathlib.Path(a.out) / "ledger.jsonl").rejections())
        print(f"[{res['mode']}{' ' + res['model'] if res['model'] else ''}] {res['summary']}")
        for g in G.listing(cc.open()):
            print(f"{g['guessId']}: {g['kind']} {g.get('type') or ''} {g['a']} {g['b']} — {g['reason']}\n   {g.get('says')}")
        for r in res["refused"]:
            print(f"refused: {r['error']}")
    finally:
        cc.close()


if __name__ == "__main__":
    main()
