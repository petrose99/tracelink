"""The case agent: briefs an officer on one taxpayer, or answers a question, from the Relate graph only.

With LLM_API_KEY set, a language model drives the read-only graph tools (any OpenAI-compatible endpoint:
LLM_BASE_URL, LLM_MODEL). Without a key it writes the same kind of briefing offline from the nine checks.
Either way, every finding cites record ids, and every id is looked up in the graph before it is shown:
a finding with no id that exists in Relate is dropped, not shown.

    python -m agent.brief NV-T-047
    python -m agent.brief NV-T-047 --ask "Who else does Rosa Lima direct, and do they trade?"
"""

import argparse
import json
import os
import pathlib
import sys
import urllib.error
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from agent.graph import TOOLS, Graph, call  # noqa: E402

MAX_TURNS = 14
CHAT_TIMEOUT_S = 60
RETRY = {408, 429, 500, 502, 503, 504}     # busy or down: try the next model
GOOGLE_FALLBACK = "gemini-3.5-flash-lite"

SYSTEM = """You are a case agent at the Norvale Revenue Office. You help a tax officer understand one taxpayer
by reading a graph of records: the company register, bank payments, customs declarations, invoices, tax
returns and the tax ledger. All data is in a Relate graph database you can only read, through the tools.

Rules:
- Use only what the tools return. Never guess a number, a name or a link.
- Start with `taxpayer` and `run_checks` for the taxpayer, then follow the connections that matter
  (`money`, `record`, or your own read-only `cypher`).
- In Cypher, every node's id is the `id` property, e.g. MATCH (t:Taxpayer {id: 'NV-T-012'}); `label` is its name.
- A check hit is a reason to look, not proof of wrongdoing. Say what a lawful explanation could be.
- Every finding must cite the ids of the records it rests on (payment, declaration, return, invoice,
  ledger ids, or register rows like company-register:...). Cite only ids a tool returned.
- Plain words for a busy officer. Amounts in XTS, rounded.

When you are done, reply with JSON only, no prose around it:
{"summary": "two sentences at most",
 "findings": [{"text": "one finding in plain words", "refs": ["id", "..."]}],
 "next_steps": ["what the officer could check next, plainly"]}"""


def tool_specs():
    specs = []
    for name, (desc, args) in TOOLS.items():
        props = {k: ({"type": "object"} if k == "params" else {"type": "string"}) | {"description": v}
                 for k, v in args.items()}
        req = [k for k in args if k not in ("params",) and not (name == "run_checks")]
        specs.append({"type": "function", "function": {"name": name, "description": desc,
                      "parameters": {"type": "object", "properties": props, "required": req}}})
    return specs


def chat(messages, cfg):
    body = json.dumps({"model": cfg["model"], "messages": messages, "tools": tool_specs(),
                       "temperature": 0.1}).encode()
    req = urllib.request.Request(cfg["base"].rstrip("/") + "/chat/completions", data=body, method="POST",
                                 headers={"Content-Type": "application/json", "Authorization": f"Bearer {cfg['key']}"})
    with urllib.request.urlopen(req, timeout=CHAT_TIMEOUT_S) as r:
        return json.loads(r.read())["choices"][0]["message"]


class ModelDown(Exception):
    """No model in the list answered."""


def busy(e):
    """A short reason when the model was busy or unreachable (worth trying the next one); None for any other error."""
    if isinstance(e, urllib.error.HTTPError):
        return f"HTTP {e.code}" if e.code in RETRY else None
    if isinstance(e, (urllib.error.URLError, TimeoutError, ConnectionError)):
        return "no answer"
    return None


def ask_model(messages, cfg):
    """One chat turn. A busy or unreachable model hands over to the next in cfg['queue'] for the rest of the run;
    cfg['model'] always names the one that answered last, and cfg['tried'] lists the ones that did not."""
    while True:
        try:
            return chat(messages, cfg)
        except Exception as e:      # noqa: BLE001 - sorted by busy(): retry, or give up on this run
            why = busy(e)
            if why is None:
                raise
            cfg.setdefault("tried", []).append({"model": cfg["model"], "error": why})
            if not cfg.get("queue"):
                raise ModelDown(", ".join(f"{t['model']}: {t['error']}" for t in cfg["tried"])) from e
            cfg["model"] = cfg["queue"].pop(0)


def load_env(path=ROOT / ".env"):
    """KEY=value lines from .env (git-ignored) fill in anything the environment does not already set."""
    if path.exists():
        for ln in path.read_text().splitlines():
            if "=" in ln and not ln.lstrip().startswith("#"):
                k, v = ln.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def config():
    load_env()
    key = os.environ.get("LLM_API_KEY")
    if not key:
        return None
    base = os.environ.get("LLM_BASE_URL", "https://api.openai.com/v1")
    model = os.environ.get("LLM_MODEL", "gpt-4o-mini")
    # Models to try, in order, when the first is busy (Gemma on Google AI Studio answers 503 at peak times).
    fb = os.environ.get("LLM_FALLBACK_MODELS")
    if fb is None:
        fb = GOOGLE_FALLBACK if "generativelanguage.googleapis.com" in base else ""
    queue = [m.strip() for m in fb.split(",") if m.strip() and m.strip() != model]
    return {"key": key, "base": base, "model": model, "queue": queue, "tried": []}


def describe():
    """What the agent will run on, without calling anything: for the page to say before the officer asks."""
    cfg = config()
    if not cfg:
        return {"live": False, "model": None, "fallbacks": [], "tools": list(TOOLS)}
    return {"live": True, "model": cfg["model"], "fallbacks": cfg["queue"], "tools": list(TOOLS)}


def parse_final(text):
    text = (text or "").strip()
    if text.startswith("```"):
        text = text.strip("`").split("\n", 1)[1] if "\n" in text else text
        text = text.rsplit("```", 1)[0]
    i, j = text.find("{"), text.rfind("}")
    return json.loads(text[i:j + 1])


def verify(g, out):
    """Keep only findings whose cited ids exist in the graph; record what was dropped."""
    refs = [r for f in out.get("findings", []) for r in f.get("refs", [])]
    ok = g.exists(refs) if refs else {}
    kept, dropped = [], []
    for f in out.get("findings", []):
        good = [r for r in f.get("refs", []) if ok.get(r)]
        bad = [r for r in f.get("refs", []) if not ok.get(r)]
        (kept if good else dropped).append({**f, "refs": good, "unknownRefs": bad})
    return {**out, "findings": kept, "dropped": dropped}


def llm_run(g, user, cfg, log=None):
    messages = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": user}]
    steps = []
    for _ in range(MAX_TURNS):
        msg = ask_model(messages, cfg)
        messages.append({k: v for k, v in msg.items() if k in ("role", "content", "tool_calls")})
        calls = msg.get("tool_calls") or []
        if not calls:
            return done(g, msg, cfg, steps)
        for c in calls:
            name = c["function"]["name"]
            args = json.loads(c["function"].get("arguments") or "{}")
            result = call(g, name, args)
            steps.append({"tool": name, "args": args})
            if log:
                log(name, args)
            messages.append({"role": "tool", "tool_call_id": c["id"], "content": json.dumps(result)[:12000]})
    messages.append({"role": "user", "content": "Stop using tools now and give the final JSON."})
    return done(g, ask_model(messages, cfg), cfg, steps)


def done(g, msg, cfg, steps):
    out = verify(g, parse_final(msg.get("content")))
    return {"summary": str(out.get("summary") or ""), "findings": out["findings"], "dropped": out["dropped"],
            "next_steps": [str(x) for x in out.get("next_steps") or []],
            "mode": "agent", "model": cfg["model"], "tried": cfg.get("tried", []), "steps": steps}


def offline(g, tin):
    """The briefing without a language model: the check hits and the direct connections, each with its records."""
    t = g.taxpayer(tin)
    if "error" in t:
        return {"summary": t["error"], "findings": [], "dropped": [], "next_steps": [], "mode": "offline",
                "model": None, "tried": [], "steps": []}
    name = t["taxpayer"]["label"]
    hits = g.run_checks(tin)
    findings = [{"text": f"{h['check']} {h['title']}: {h['why']}.", "refs": h["refs"]} for h in hits]
    for lk in t["links"]:
        if any(lk["other"] in h["members"] for h in hits) or lk.get("knownShared"):
            continue
        what = {"SHARES_DIRECTOR": "a director or owner", "SHARES_ADDRESS": "an address",
                "SHARES_ACCOUNT": "a bank account", "SHARES_AGENT": "a clearing agent"}[lk["link"]]
        findings.append({"text": f"Shares {what} with {lk['name']} ({lk['other']}); no check fired on it.",
                         "refs": lk["refs"] or [lk["via"]]})
    n = len(hits)
    summary = (f"{name} ({tin}): {n} relationship check{'s' if n != 1 else ''} fired."
               if n else f"{name} ({tin}): no relationship check fired.")
    nxt = ["Ask the taxpayer for its related-party list and the contracts behind the payments cited."] if n else []
    return {**verify(g, {"summary": summary, "findings": findings, "next_steps": nxt}), "mode": "offline",
            "model": None, "tried": [], "steps": []}


def brief(g, tin, question=None, log=None):
    """The briefing on one taxpayer (and the officer's question, if any). It never raises for a model problem: a model
    that is down, busy on every fallback, or answers something that is not the JSON asked for gives the offline
    briefing with a `note` saying why."""
    cfg = config()
    if not cfg:
        b = offline(g, tin)
        if question:
            b["note"] = "Questions need a language model (set LLM_API_KEY, see README). This is the offline briefing."
        return b
    user = f"Brief me on taxpayer {tin}." + (f" The officer asks: {question}" if question else "")
    try:
        return llm_run(g, user, cfg, log)
    except ModelDown as e:
        why = f"No model answered ({e})."
    except (ValueError, KeyError, TypeError, AttributeError) as e:
        why = f"{cfg['model']} did not give a briefing in the form asked ({type(e).__name__})."
    except urllib.error.HTTPError as e:
        why = f"{cfg['model']} refused the request (HTTP {e.code})."
    return {**offline(g, tin), "note": why + " This is the offline briefing from the nine checks.",
            "tried": cfg.get("tried", [])}


def show(b):
    print(f"[{b['mode']}{' ' + b['model'] if b.get('model') else ''}] {b['summary']}\n")
    for t in b.get("tried") or []:
        print(f"({t['model']} did not answer: {t['error']})")
    if b.get("note"):
        print(f"({b['note']})\n")
    for i, f in enumerate(b["findings"], 1):
        print(f"{i}. {f['text']}\n   records: {', '.join(f['refs'][:12])}{' …' if len(f['refs']) > 12 else ''}")
    if b.get("dropped"):
        print(f"\n({len(b['dropped'])} finding(s) dropped: their records are not in the graph)")
    for s in b.get("next_steps", []):
        print(f"- next: {s}")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("tin")
    ap.add_argument("--ask", default=None)
    ap.add_argument("--store", default=str(ROOT / "data/demo.rl"))
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    g = Graph(a.store)
    b = brief(g, a.tin, a.ask, log=None if a.json else lambda n, x: print(f"  · {n} {json.dumps(x)[:100]}"))
    print(json.dumps(b, indent=1)) if a.json else show(b)


if __name__ == "__main__":
    main()
