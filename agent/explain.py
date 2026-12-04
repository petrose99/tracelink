"""The agent names the explanations worth testing on a case (step 4zi); the server tests them (tracelink/explain.py).

The agent sees the case's finding and the explanations that apply to it (lawful and unlawful, from
tracelink/explanations.json) and picks three to five, each with one line on why it is worth testing. It does not
judge them: the server builds one throwaway copy per explanation and lists the records for and against. A pick that
is not on the list is dropped. With no model key, or when no model answers, the scripted pick is every explanation
that applies, in the catalogue's order (the same on the server and the static site).
"""

from agent import brief as B
from agent import style as S
from tracelink import explain as X

SYSTEM = """You are a case agent at the Norvale Revenue Office. A finding raised a case; there are lawful and unlawful
ways to explain what the records show. From the list you are given, pick the THREE to FIVE explanations most worth
testing against the records, and always include at least one lawful one. You do not decide which is true: Tracelink
tests each one on its own copy of the case records and the officer weighs them.
Reply with JSON only: {"picks": [{"key": "<a key from the list>", "why": "one short line, plain words"}]}

""" + S.PROMPT

MIN, MAX = 3, 5


def scripted(options):
    return [{"key": k} for k in options]


def pick(case, finding, options, cfg=None):
    """[{key, why?}], who picked ('scripted' or the model), and a note when the model was not used."""
    cfg = cfg if cfg is not None else B.config()
    if not cfg or len(options) <= MIN:
        return scripted(options), "scripted", None
    listing = "\n".join(f"- {k}: {X.CAT['explanations'][k]['title']} "
                        f"({'lawful' if X.CAT['explanations'][k]['lawful'] else 'unlawful'})" for k in options)
    msgs = [{"role": "system", "content": SYSTEM},
            {"role": "user", "content": f"Case {case}. Finding: {finding or 'none on this firm'}.\n"
                                        f"Explanations you may pick:\n{listing}"}]
    try:
        msg = B.ask_model(msgs, cfg, [])
        got = B.parse_final(msg.get("content")).get("picks") or []
    except B.ModelDown as e:
        return scripted(options), "scripted", f"No model answered ({e}); the scripted pick is used."
    except (ValueError, AttributeError, TypeError):
        return scripted(options), "scripted", "The model's answer could not be read; the scripted pick is used."
    picks, seen = [], set()
    for p in got if isinstance(got, list) else []:
        k = str((p or {}).get("key") or "") if isinstance(p, dict) else ""
        if k in options and k not in seen:
            seen.add(k)
            picks.append({"key": k, "why": " ".join(str(p.get("why") or "").split())[:200]})
    lawful = any(X.CAT["explanations"][p["key"]]["lawful"] for p in picks)
    if len(picks) < MIN or not lawful:
        return scripted(options), "scripted", "The model's pick was too short or had no lawful explanation; " \
                                              "the scripted pick is used."
    return picks[:MAX], cfg["model"], None


def run(script, case, hits=None, cfg=None):
    """Name the explanations (agent or script) and test them (server). The result of tracelink.explain.explain plus
    who named them."""
    from checks import run as checks
    with X._Copy(script) as db:
        base = checks.run(db) if hits is None else hits
        sub = X.subject(db, case, base)
        opts = X.options(sub["kind"], X.evidence(db, case, sub["o"])) if sub else []
    finding = next((f"{h['check']} {h['title']}: {h['why']}" for h in base if case in h["members"]), None)
    cfg = cfg if cfg is not None else B.config()
    picks, by, note = pick(case, finding, opts, cfg) if opts else ([], "scripted", None)
    out = X.explain(script, case, base, picks or None)
    return {**out, "by": by, "usage": B.usage(cfg), **({"note": note} if note else {})}
