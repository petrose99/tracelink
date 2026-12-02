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
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from agent.graph import TOOLS, Graph, call  # noqa: E402

MAX_TURNS = 14

SYSTEM = """You are a case agent at the Norvale Revenue Office. You help a tax officer understand one taxpayer
by reading a graph of records: the company register, bank payments, customs declarations, invoices, tax
returns and the tax ledger. All data is in a Relate graph database you can only read, through the tools.

Rules:
- Use only what the tools return. Never guess a number, a name or a link.
- Start with `taxpayer` and `run_checks` for the taxpayer, then follow the connections that matter
  (`money`, `record`, or your own read-only `cypher`).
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
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.loads(r.read())["choices"][0]["message"]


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
    return {"key": key, "base": os.environ.get("LLM_BASE_URL", "https://api.openai.com/v1"),
            "model": os.environ.get("LLM_MODEL", "gpt-4o-mini")}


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
        msg = chat(messages, cfg)
        messages.append({k: v for k, v in msg.items() if k in ("role", "content", "tool_calls")})
        calls = msg.get("tool_calls") or []
        if not calls:
            out = verify(g, parse_final(msg.get("content")))
            return {**out, "mode": f"agent ({cfg['model']})", "steps": steps}
        for c in calls:
            name = c["function"]["name"]
            args = json.loads(c["function"].get("arguments") or "{}")
            result = call(g, name, args)
            steps.append({"tool": name, "args": args})
            if log:
                log(name, args)
            messages.append({"role": "tool", "tool_call_id": c["id"], "content": json.dumps(result)[:12000]})
    messages.append({"role": "user", "content": "Stop using tools now and give the final JSON."})
    msg = chat(messages, cfg)
    return {**verify(g, parse_final(msg.get("content"))), "mode": f"agent ({cfg['model']})", "steps": steps}


def offline(g, tin):
    """The briefing without a language model: the check hits and the direct connections, each with its records."""
    t = g.taxpayer(tin)
    if "error" in t:
        return {"summary": t["error"], "findings": [], "next_steps": [], "mode": "offline"}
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
    return {**verify(g, {"summary": summary, "findings": findings, "next_steps": nxt}), "mode": "offline", "steps": []}


def brief(g, tin, question=None, log=None):
    cfg = config()
    if not cfg:
        if question:
            return {"summary": "Questions need a language model: set LLM_API_KEY (see README). "
                               "Here is the offline briefing instead.", **{k: v for k, v in offline(g, tin).items()
                                                                           if k != "summary"}}
        return offline(g, tin)
    user = f"Brief me on taxpayer {tin}." + (f" The officer asks: {question}" if question else "")
    return llm_run(g, user, cfg, log)


def show(b):
    print(f"[{b['mode']}] {b['summary']}\n")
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
