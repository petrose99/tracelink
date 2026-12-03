"""Brief me, old free loop vs the procedure (step 4zo), with the live model on the demo cases.

One firm per check that fired on the demo world (the first member of its first hit: nine firms). For each firm the
procedure (agent/procedures/brief.yaml) runs once; the old free tool-using loop (agent.brief.llm_run, up to 14 turns)
runs on the same firms while the call budget lasts. Recorded per run: model calls, seconds, which model answered,
whether the brief came back empty or fell back to the offline brief, lines checked and lines the facts check removed.
The key is read from .env and never printed or written; no prompt or answer text is stored.

    python -m agent.measure_procedure                 # writes results/brief-procedure.json
    python -m agent.measure_procedure --budget 60 --wait 4
"""

import argparse
import json
import pathlib
import statistics
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from agent import brief as B  # noqa: E402
from agent.graph import Graph  # noqa: E402

OUT = ROOT / "results" / "brief-procedure.json"


def firms(g):
    seen, out = set(), []
    for h in g.run_checks():
        if h["check"] not in seen:
            seen.add(h["check"])
            out.append((h["check"], h["members"][0]))
    return sorted(out, key=lambda x: int(x[0][1:]))


class Counter:
    """Counts chat() calls (every attempt, fallbacks included)."""

    def __init__(self):
        self.n = 0
        self.real = B.chat

    def __call__(self, messages, cfg, tools=None):
        self.n += 1
        return self.real(messages, cfg, tools) if tools is not None else self.real(messages, cfg)


def lines(b):
    return sum(len(b.get(k) or []) for k in ("findings", "may_say", "ask"))


def one(g, tin, how, counter):
    cfg = B.config()
    n0, t0 = counter.n, time.perf_counter()
    err = None
    try:
        if how == "procedure":
            b = B.walk_brief(g, tin, cfg)
        else:
            b = B.llm_run(g, f"Brief me on taxpayer {tin}.", cfg)
    except Exception as e:      # noqa: BLE001 - the old loop raises on a bad answer; that is a finding
        b, err = None, f"{type(e).__name__}"
    r = {"firm": tin, "how": how, "modelCalls": counter.n - n0, "seconds": round(time.perf_counter() - t0, 1)}
    if b is None:
        return {**r, "outcome": "error", "error": err, "empty": True}
    r |= {"outcome": "agent" if b["mode"] == "agent" else "offline", "model": b.get("model"),
          "notAnswering": [t["model"] for t in b.get("tried") or []], "lines": lines(b),
          "empty": b["mode"] == "agent" and not b["findings"],
          "checked": (b.get("checked") or {}).get("claims", 0), "removed": len(b.get("dropped") or [])}
    if how == "procedure":
        run = b["run"]
        r |= {"path": [s["step"] for s in run["steps"]], "fixed": (b.get("checked") or {}).get("fixed", 0),
              "why": next((s["summary"] for s in run["steps"] if s.get("route", {}).get("when") == "model failed"), None)}
    else:
        r["toolCalls"] = len(b.get("steps") or [])
    return r


def summary(rows, how):
    rs = [r for r in rows if r["how"] == how]
    if not rs:
        return {"runs": 0}
    return {"runs": len(rs), "modelCalls": sum(r["modelCalls"] for r in rs),
            "callsPerBrief": round(sum(r["modelCalls"] for r in rs) / len(rs), 1),
            "medianSeconds": statistics.median(r["seconds"] for r in rs),
            "maxSeconds": max(r["seconds"] for r in rs),
            "agentBriefs": sum(r["outcome"] == "agent" for r in rs),
            "offlineOrError": sum(r["outcome"] != "agent" for r in rs),
            "empty": sum(bool(r.get("empty")) for r in rs),
            "linesKept": sum(r.get("lines", 0) for r in rs if r["outcome"] == "agent"),
            "linesRemoved": sum(r.get("removed", 0) for r in rs if r["outcome"] == "agent")}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--store", default=str(ROOT / "data" / "demo.rl"))
    ap.add_argument("--budget", type=int, default=60, help="model calls in all (both ways)")
    ap.add_argument("--wait", type=float, default=4.0, help="seconds between runs (free tier)")
    ap.add_argument("--out", default=str(OUT))
    a = ap.parse_args(argv)
    cfg = B.config()
    if not cfg:
        sys.exit("No LLM_API_KEY: this measure needs the live model.")
    g = Graph(a.store)
    counter = Counter()
    B.chat = counter
    rows, todo = [], firms(g)
    for how in ("procedure", "old loop"):
        for check, tin in todo:
            if counter.n >= a.budget - (2 if how == "procedure" else 8):
                rows.append({"firm": tin, "how": how, "skipped": "call budget spent"})
                continue
            r = one(g, tin, how, counter)
            r["check"] = check
            rows.append(r)
            print(f"{how:<10} {tin} {r['outcome']:<8} calls {r['modelCalls']:>2} {r['seconds']:>6} s "
                  f"lines {r.get('lines', 0)} removed {r.get('removed', 0)} {r.get('path', '')}", flush=True)
            time.sleep(a.wait)
    done = [r for r in rows if "skipped" not in r]
    out = {"what": "Brief me with the live model on the demo world: the procedure (agent/procedures/brief.yaml) vs the "
                   "old free tool-using loop, one firm per check that fired",
           "model": cfg["model"], "fallbacks": cfg["queue"], "budget": a.budget, "callsUsed": counter.n,
           "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "procedure": summary(done, "procedure"), "oldLoop": summary(done, "old loop"),
           "skipped": [{"firm": r["firm"], "how": r["how"]} for r in rows if "skipped" in r], "runs": done}
    pathlib.Path(a.out).write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps({k: out[k] for k in ("procedure", "oldLoop", "callsUsed")}, indent=1))


if __name__ == "__main__":
    main()
