"""Does the live model hold up in the app? (step 4zm)

Drives a running `python server.py` (started with a model key) over HTTP, the way the case page does, on the demo
cases: Brief me, the same Brief me again (an unchanged case copy should cost no model call), Ask with the example
question, Test the explanations, and Links the agent suggests; then three requests at once, as from three tabs.
Recorded per request: HTTP status, seconds in all, seconds waiting in the agent's line, seconds until the first model
answer, model calls (answered and failed), tokens in and out, which model answered, whether the answer came back empty
or fell back to the offline or scripted version (and the label the page shows), and lines the facts check removed.
Nothing secret is stored: no key, no prompt, no model text. Calls are spaced and stop at the budget.

    LLM_API_KEY=… python server.py --port 8811 --cases /tmp/live-cases --office off &
    python -m agent.measure_live http://127.0.0.1:8811            # writes results/live-model.json
    python -m agent.measure_live http://127.0.0.1:8811 --budget 60 --pause 4 --guesses 3
"""

import argparse
import json
import pathlib
import statistics
import sys
import threading
import time
import urllib.error
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

OUT = ROOT / "results" / "live-model.json"
EXAMPLE_Q = "do these firms pay each other?"      # the page's example question (web/src/pages/BriefPanel.tsx)


def post(base, path, body, timeout=600):
    req = urllib.request.Request(base.rstrip("/") + path, data=json.dumps(body).encode(), method="POST",
                                 headers={"Content-Type": "application/json"})
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            code, b = r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        code, b = e.code, json.loads(e.read() or b"{}")
    except (urllib.error.URLError, TimeoutError) as e:
        code, b = 0, {"error": type(e).__name__}
    return code, b, round(time.perf_counter() - t0, 1)


def get(base, path):
    with urllib.request.urlopen(base.rstrip("/") + path, timeout=30) as r:
        return json.loads(r.read())


def demo_firms(store=ROOT / "data" / "demo.rl"):
    """One firm per check that fired (the first member of its first case), the nine firms agent.measure_procedure uses."""
    from agent.graph import Graph
    from agent.measure_procedure import firms
    return firms(Graph(str(store)))


def row(kind, ref, code, b, secs):
    """What one request did, without any model text."""
    run = b.get("run") if isinstance(b.get("run"), dict) else {}
    if b.get("kept"):       # a brief shown again: its run (and cost) is the earlier one, so this request cost nothing
        run = {k: v for k, v in run.items() if k != "usage"}
    u = (run.get("usage") if kind in ("brief", "again", "ask") else b.get("usage") if kind == "explanations"
         else run.get("usage")) or {}
    r = {"kind": kind, "ref": ref, "status": code, "seconds": secs,
         "waitedSeconds": b.get("waitedSeconds", run.get("waitedSeconds")),
         "calls": u.get("calls", 0), "failed": u.get("failed", 0), "tokensIn": u.get("tokensIn", 0),
         "tokensOut": u.get("tokensOut", 0), "modelSeconds": u.get("modelSeconds", 0),
         "firstAnswerSeconds": u.get("firstAnswerSeconds"), "answeredBy": u.get("models") or []}
    if code != 200:
        return {**r, "error": b.get("error"), "busy": bool(b.get("busy"))}
    if kind in ("brief", "again"):
        n = sum(len(b.get(k) or []) for k in ("findings", "may_say", "ask"))
        r.update(mode=b.get("mode"), kept=bool(b.get("kept")), lines=n, removed=len(b.get("dropped") or []),
                 empty=n == 0, fallback=b.get("mode") == "offline", label=b.get("note"),
                 tried=[t["model"] + ": " + t["error"] for t in b.get("tried") or []])
    elif kind == "ask":
        n = len(b.get("findings") or [])
        r.update(answered=bool(b.get("answered")), lines=n, removed=len(b.get("dropped") or []),
                 empty=n == 0 and not b.get("notAnswered"), notAnswered=bool(b.get("notAnswered")))
    elif kind == "guesses":
        r.update(mode=run.get("mode"), made=len(run.get("made") or []), refused=len(run.get("refused") or []),
                 empty=not run.get("made") and not run.get("refused"), fallback=bool(run.get("fallback")),
                 label=run.get("note"), seconds_agent=run.get("seconds"))
    elif kind == "explanations":
        r.update(by=b.get("by"), explanations=len(b.get("explanations") or []), fallback=b.get("by") == "scripted",
                 label=b.get("note"), empty=not b.get("explanations"))
    return r


def overlap(base, refs, log=print):
    """Three requests at once (three tabs): each should be answered, the later ones after waiting their turn, and each
    can see its place in the agent's line meanwhile."""
    asks = [("brief", refs[0], {"again": True}), ("ask", refs[1], {"question": EXAMPLE_Q}),
            ("brief", refs[2], {"again": True})]
    out, places = [None] * len(asks), {}

    def go(i, kind, ref, body):
        code, b, secs = post(base, f"/api/case/{ref}/brief", {**body, "ticket": f"tab-{i}"})
        out[i] = row(kind, ref, code, b, secs)
    ts = [threading.Thread(target=go, args=(i, *a)) for i, a in enumerate(asks)]
    for t in ts:
        t.start()
        time.sleep(0.3)
    while any(t.is_alive() for t in ts):
        for i in range(len(asks)):
            q = get(base, f"/api/agent/queue?ticket=tab-{i}")
            if q.get("ahead"):
                places[i] = max(places.get(i, 0), q["ahead"])
        time.sleep(1)
    for i, r in enumerate(out):
        r["mostAhead"] = places.get(i, 0)
        log(f"  overlap tab {i}: {r['kind']} {r['ref']} -> {r['status']} in {r['seconds']} s "
            f"(waited {r.get('waitedSeconds')} s, at most {r['mostAhead']} ahead)")
    return out


def median(xs):
    xs = [x for x in xs if x is not None]
    return round(statistics.median(xs), 1) if xs else None


def summary(rows):
    s = {}
    for kind in ("brief", "again", "ask", "explanations", "guesses"):
        rs = [r for r in rows if r["kind"] == kind]
        if not rs:
            continue
        ok = [r for r in rs if r["status"] == 200]
        s[kind] = {"runs": len(rs), "errors": len(rs) - len(ok), "calls": sum(r["calls"] for r in rs),
                   "failedCalls": sum(r["failed"] for r in rs),
                   "medianSeconds": median([r["seconds"] for r in ok]), "maxSeconds": max([r["seconds"] for r in ok], default=None),
                   "medianFirstAnswer": median([r["firstAnswerSeconds"] for r in ok]),
                   "tokensIn": sum(r["tokensIn"] for r in rs), "tokensOut": sum(r["tokensOut"] for r in rs),
                   "empty": sum(1 for r in ok if r.get("empty")), "fallback": sum(1 for r in ok if r.get("fallback")),
                   "removed": sum(r.get("removed", 0) for r in ok),
                   "answeredBy": sorted({m for r in ok for m in r["answeredBy"]})}
        if kind == "again":
            s[kind]["reused"] = sum(1 for r in ok if r.get("kept"))
    return s


def measure(base, budget=60, pause=4.0, n_guesses=3, log=print):
    firms = demo_firms()
    health = get(base, "/api/health")
    agent = health.get("agent") or {}
    if not agent.get("live"):
        raise SystemExit("the server has no model key: start it with LLM_API_KEY set")
    rows, used = [], 0

    def do(kind, ref, path, body):
        nonlocal used
        code, b, secs = post(base, path, body)
        r = row(kind, ref, code, b, secs)
        used += r["calls"]
        rows.append(r)
        log(f"{kind:12} {ref}: {code} in {secs} s, {r['calls']} calls"
            + (f", {r.get('label')}" if r.get("label") else "") + f" (used {used}/{budget})")
        time.sleep(pause if r["calls"] else 0)
        return r
    plan = [("brief", lambda t: (f"/api/case/{t}/brief", {"again": True}), firms),
            ("again", lambda t: (f"/api/case/{t}/brief", {}), firms),
            ("ask", lambda t: (f"/api/case/{t}/brief", {"question": EXAMPLE_Q}), firms),
            ("explanations", lambda t: (f"/api/case/{t}/explanations", {}), firms),
            ("guesses", lambda t: (f"/api/case/{t}/guesses", {}), firms[:n_guesses])]
    stopped = None
    for kind, path_of, which in plan:
        for _, tin in which:
            if used >= budget - (2 if kind != "guesses" else 8):
                stopped = stopped or f"budget reached before {kind} on {tin}"
                continue
            do(kind, tin, *path_of(tin))
    ov = overlap(base, [t for _, t in firms[:3]], log) if used <= budget - 4 else []
    used += sum(r["calls"] for r in ov)
    return {"when": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "server": "python server.py (office off)",
            "model": agent.get("model"), "fallbacks": agent.get("fallbacks"), "budget": budget, "callsInAll": used,
            "stopped": stopped, "firms": [{"check": c, "ref": t} for c, t in firms], "summary": summary(rows),
            "rows": rows, "overlap": ov}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("base", help="the running server, e.g. http://127.0.0.1:8811")
    ap.add_argument("--budget", type=int, default=60)
    ap.add_argument("--pause", type=float, default=4.0)
    ap.add_argument("--guesses", type=int, default=3, help="cases to ask for suggestions (up to 12 calls each)")
    ap.add_argument("--out", default=str(OUT))
    a = ap.parse_args(argv)
    res = measure(a.base, a.budget, a.pause, a.guesses)
    pathlib.Path(a.out).write_text(json.dumps(res, indent=1) + "\n")
    print(json.dumps(res["summary"], indent=1))
    print(f"{res['callsInAll']} model calls in all; written to {a.out}")


if __name__ == "__main__":
    sys.exit(main())
