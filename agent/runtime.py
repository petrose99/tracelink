"""A small runtime that walks a procedure file (agent/procedures/*.yaml) step by step (step 4zo).

The procedure says which steps a task may take and in which order; the runtime keeps a cursor on it and refuses
anything else:
- steps run in file order; only a router changes the order, and only to a step its routes name;
- a step runs at most once per run (so a fix happens at most once and nothing loops);
- each step is handed only the values it declares under `inputs`, and may set only those under `outputs`;
- a model step that fails (an error, a timeout, an empty or unreadable answer: StepFailed) goes to its `on_error`.

The YAML only seeds the procedure: the walk writes it into a Relate graph and asks Relate for the steps and for
every move (Moves, agent/procedures/steps.cypher and next-step.cypher, step 4zt).

The run's state is one JSON-able dict. Every step leaves a line in the run's trace: its name and kind, how long it
took, which inputs it was given, a one-line summary of its result, the records it read, and where a router sent it.
agent/trace.py keeps the trace as a small graph in the case copy.
"""

import datetime as dt
import pathlib
import secrets
import time

HERE = pathlib.Path(__file__).resolve().parent / "procedures"
KINDS = {"script", "model", "router", "end"}


class StepFailed(Exception):
    """A model step got no usable answer (the model was down, timed out, or gave nothing in the form asked)."""


class ProcedureError(Exception):
    """The procedure file or a step broke the runtime's rules (a bug, never a model problem)."""


# ---------- the procedure file: a small YAML subset (mappings, lists, [a, b] lists, plain words) ----------

def _scalar(s):
    s = s.strip()
    if s.startswith("[") and s.endswith("]"):
        return [_scalar(x) for x in s[1:-1].split(",") if x.strip()]
    if len(s) >= 2 and s[0] == s[-1] and s[0] in "'\"":
        return s[1:-1]
    if s.lstrip("-").isdigit():
        return int(s)
    return s


def _lines(text):
    out = []
    for raw in text.splitlines():
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        out.append((len(raw) - len(raw.lstrip(" ")), raw.strip()))
    return out


def _block(lines, i, indent):
    """Parse the block starting at lines[i] (all at `indent`): a list if it starts with '- ', else a mapping."""
    if lines[i][1].startswith("- "):
        items = []
        while i < len(lines) and lines[i][0] == indent and lines[i][1].startswith("- "):
            # "- key: value" opens a mapping whose further keys sit two spaces in
            first = lines[i][1][2:]
            sub = [(indent + 2, first)]
            j = i + 1
            while j < len(lines) and lines[j][0] > indent:
                sub.append(lines[j])
                j += 1
            if ":" in first:
                val, _ = _block(sub, 0, indent + 2)
            else:
                val = _scalar(first)
            items.append(val)
            i = j
        return items, i
    obj = {}
    while i < len(lines) and lines[i][0] == indent:
        key, _, rest = lines[i][1].partition(":")
        if rest.strip():
            obj[key.strip()] = _scalar(rest)
            i += 1
        else:
            if i + 1 >= len(lines) or lines[i + 1][0] <= indent:
                raise ProcedureError(f"'{key}' has no value")
            obj[key.strip()], i = _block(lines, i + 1, lines[i + 1][0])
    return obj, i


def parse(text):
    lines = _lines(text)
    obj, i = _block(lines, 0, 0)
    if i != len(lines):
        raise ProcedureError(f"cannot read the procedure file near: {lines[i][1]}")
    return obj


def load(name="brief"):
    """The procedure, checked: names unique, kinds known, every route and on_error goes to a step in the file."""
    p = parse((HERE / f"{name}.yaml").read_text())
    names = [s["name"] for s in p["steps"]]
    if len(set(names)) != len(names):
        raise ProcedureError("step names repeat")
    for s in p["steps"]:
        if s.get("kind") not in KINDS:
            raise ProcedureError(f"{s['name']}: unknown kind {s.get('kind')}")
        s.setdefault("inputs", [])
        if s["kind"] == "router":
            if not s.get("on") or not s.get("routes"):
                raise ProcedureError(f"{s['name']}: a router needs `on` and `routes`")
            s["inputs"] = [s["on"]]
        s.setdefault("outputs", [])
        targets = [r["to"] for r in s.get("routes") or []] + ([s["on_error"]] if s.get("on_error") else [])
        for t in targets:
            if t not in names:
                raise ProcedureError(f"{s['name']} goes to {t}, which is not a step")
    return p


def edges(proc):
    """Every move the procedure allows: (from, to, kind, when). NEXT is file order (not after a router or an end);
    ROUTES_TO is a router's route or a model step's on_error."""
    out = []
    steps = proc["steps"]
    for i, s in enumerate(steps):
        if s["kind"] == "router":
            out += [(s["name"], r["to"], "ROUTES_TO", str(r["when"])) for r in s["routes"]]
            continue
        if s["kind"] != "end" and i + 1 < len(steps):
            out.append((s["name"], steps[i + 1]["name"], "NEXT", None))
        if s.get("on_error"):
            out.append((s["name"], s["on_error"], "ROUTES_TO", "model failed"))
    return out


# ---------- the walk ----------

def run_id():
    return f"run-{dt.datetime.now(dt.timezone.utc):%Y%m%dT%H%M%S}-{secrets.token_hex(3)}"


class Moves:
    """The procedure as a graph in Relate, asked which step may come next (step 4zt). The YAML file only seeds it
    (agent/trace.py write_procedure); the steps come back from steps.cypher and every move from next-step.cypher.
    By default a throwaway in-memory Relate graph, opened and closed by the walk on its own thread; `db` lets a caller
    (a test) hand in a graph it has already written, or changed."""

    def __init__(self, proc, db=None):
        from agent import trace as T        # trace imports this module
        self.T, self.own = T, db is None
        if db is None:
            import relate
            db = relate.connect(":memory:")
            T.write_procedure(db, proc)
        self.db, self.pid = db, f"procedure:{proc['procedure']}@{proc['version']}"
        self.asked = 0

    def steps(self):
        rows = [dict(r) for r in self.db.execute(self.T.query("steps"), {"procedure": self.pid})]
        if not rows:
            raise ProcedureError(f"{self.pid} has no steps in Relate")
        for r in rows:
            r["inputs"], r["outputs"] = list(r["inputs"] or []), list(r["outputs"] or [])
        return rows

    def next(self, step, failed=False, value=None):
        """(to, when) for the move the graph allows, or None when it allows none."""
        self.asked += 1
        rows = list(self.db.execute(self.T.query("next-step"),
                                    {"procedure": self.pid, "step": step, "failed": failed, "value": value}))
        return (rows[0]["to"], rows[0]["when"]) if rows else None

    def close(self):
        if self.own:
            self.db.close()


def walk(proc, handlers, state, model=lambda: None, clock=time.perf_counter, db=None):
    """Walk the procedure from its first step, asking Relate for every move (Moves). handlers[name](inputs) -> dict of
    outputs, plus optional '_read' (record ids the step read or cited), '_summary' (one line), '_office' (ids it read
    from the office store that are not in the case copy) and '_pulled' (cited ids pulled into the copy). A model step's
    handler raises StepFailed when the model gave nothing usable. Returns (state, run): run is the trace (see
    agent/trace.py); run["movesAsked"] counts the next-step queries."""
    mv = Moves(proc, db)
    try:
        return _walk(mv, proc, handlers, state, model, clock)
    finally:
        mv.close()


def _walk(mv, proc, handlers, state, model, clock):
    rows = mv.steps()
    steps = {s["name"]: s for s in rows}
    started = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    t_run = clock()
    trace, seen, cur = [], set(), rows[0]["name"]
    while cur is not None:
        if cur in seen:
            raise ProcedureError(f"{cur} would run twice in one run")
        seen.add(cur)
        s = steps[cur]
        missing = [k for k in s["inputs"] if k not in state]
        if missing:
            raise ProcedureError(f"{cur} needs {', '.join(missing)}, which no step before it set")
        given = {k: state[k] for k in s["inputs"]}
        line = {"step": cur, "kind": s["kind"], "inputKeys": list(s["inputs"]), "read": [], "summary": ""}
        t0 = clock()
        nxt = None
        if s["kind"] == "router":
            val = str(given[s["on"]])
            got = mv.next(cur, value=val)
            if got is None:
                raise ProcedureError(f"{cur} has no route for '{val}'")
            nxt, when = got
            line["summary"] = f"{val} → {nxt}"
            line["route"] = {"when": when, "to": nxt}
        else:
            try:
                out = handlers[cur](given) or {}
            except StepFailed as e:
                got = mv.next(cur, failed=True)
                if got is None:
                    raise ProcedureError(f"{cur} failed and has no on_error") from e
                nxt = got[0]
                state = {**state, "failure": str(e)}
                line["summary"] = f"no usable answer ({e}) → {nxt}"
                line["route"] = {"when": "model failed", "to": nxt}
                out = None
            if out is not None:
                line["read"] = list(dict.fromkeys(str(r) for r in out.pop("_read", []) or []))
                line["summary"] = str(out.pop("_summary", "") or "")
                office = [str(r) for r in out.pop("_office", []) or []]   # read from the office, not in the copy
                pulled = [str(r) for r in out.pop("_pulled", []) or []]   # cited, pulled into the copy (4zr)
                if office:
                    line["office"] = office
                if pulled:
                    line["pulled"] = pulled
                extra = [k for k in out if k not in s["outputs"]]
                if extra:
                    raise ProcedureError(f"{cur} set {', '.join(extra)}, which it does not declare")
                state = {**state, **out}
                if s["kind"] != "end":
                    got = mv.next(cur)
                    nxt = got[0] if got else None
        line["ms"] = round((clock() - t0) * 1000)
        trace.append(line)
        if s["kind"] == "end":
            break
        cur = nxt
    last = trace[-1]["step"]
    if steps[last]["kind"] != "end":
        raise ProcedureError(f"the run stopped at {last}, which is not an end step")
    run = {"id": run_id(), "procedure": proc["procedure"], "version": proc["version"], "started": started,
           "model": model(), "outcome": last, "ms": round((clock() - t_run) * 1000), "steps": trace,
           "movesAsked": mv.asked}
    return state, run


def outline(proc):
    """The steps and moves the page draws (labels in plain words; routers fold into the step before them)."""
    return {"name": proc["procedure"], "version": proc["version"], "title": proc.get("title"),
            "steps": [{k: s.get(k) for k in ("name", "kind", "label", "does")} for s in proc["steps"]],
            "moves": [{"from": a, "to": b, "type": t, "when": w} for a, b, t, w in edges(proc)],
            "query": _next_query()}


def _next_query():
    """The Cypher the walk asks after every step (shown under "How the agent worked")."""
    from agent import trace as T
    return T.query("next-step")
