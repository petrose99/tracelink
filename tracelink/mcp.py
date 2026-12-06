"""Tracelink as an MCP server: any MCP client (Claude Code, Claude Desktop, Cursor, ...) investigates Norvale.

    python -m tracelink.mcp                      # stdio: the office store if it runs, else data/demo.rl
    python -m tracelink.mcp --office off         # always data/demo.rl
    python -m tracelink.mcp --store other.rl

It speaks the Model Context Protocol over stdio (newline-delimited JSON-RPC 2.0) and adds the tax office's tools on
top of the office store, read-only: the worklist, each case with its records, the nine checks and their Cypher,
the path between two firms, and a check that every id the client cites is a record in the graph. The office store is
the one server.py reads: the office graph server over Bolt (read transactions, so the server refuses any write) when
it runs and holds the same world as the demo file, else the demo file itself (Relate refuses any write on a
read-only connection). `initialize` and `schema` say which one answers.

Relate's own MCP server (`relate serve --mcp stdio --database data/demo.rl --read-only`) gives a client plain Cypher
and the schema; this one gives it the case work. Both can be configured side by side (see .mcp.json).
One thread reads stdin and owns the Relate connection, so there is no thread hand-off.
"""

import argparse
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from agent.graph import Graph  # noqa: E402
from checks import run as checks  # noqa: E402
from tracelink import graphapi as G  # noqa: E402
from tracelink import office as O  # noqa: E402
from tracelink.cases import ASKS, Cases  # noqa: E402

PROTOCOLS = ["2025-06-18", "2025-03-26", "2024-11-05"]
NAME, VERSION = "tracelink", "0.1.0"
MAX_PATH_HOPS = 6

INSTRUCTIONS = """Tracelink: a worklist for tax officers at the Norvale Revenue Office (a made-up country; every firm,
person and amount is invented). The data is a read-only graph of the company register, bank payments, customs
declarations, invoices, tax returns and the tax ledger. Nine relationship checks (R1-R9, plain Cypher) look for links
firms did not declare.
Start with `worklist`, then `case` for one ref. Follow money with `money`, records with `record`, ties between two
firms with `connection_path`. `cypher` runs only a query the officer wrote ("officer's own Cypher"; every node's id is
its `id` property; `label` is its name). A check hit is a reason to ask, not proof of wrongdoing: say what a lawful explanation could be. Cite record
ids for every claim and run `verify_refs` on them before you answer. Amounts are in XTS."""

S = {"type": "string"}


def spec(name, desc, props=None, required=()):
    return {"name": name, "description": desc, "annotations": {"readOnlyHint": True, "openWorldHint": False},
            "inputSchema": {"type": "object", "properties": props or {}, "required": list(required),
                            "additionalProperties": False}}


TOOLS = [
    spec("worklist", "This month's cases, ranked by the money behind them: ref, firms (id and name), checks fired, "
         "amount, and whether the case gets one of this month's slots or waits."),
    spec("case", "One case by ref (a firm id like NV-T-047, or a group ref like NV-T-037+NV-T-038): each check "
         "that fired, why, what to ask, what to rule out, the record ids behind it and the Cypher that finds it.",
         {"ref": S | {"description": "case ref from the worklist"}}, ["ref"]),
    spec("taxpayer", "Register details of one firm: directors and owners, addresses, accounts, links it shares with "
         "other firms (with the register rows behind them) and record counts.",
         {"tin": S | {"description": "taxpayer id, e.g. NV-T-047"}}, ["tin"]),
    spec("find_name", "Find a firm, person or foreign party by name when you have no id, as the register, customs "
         "or a bank wrote it (typos, upper case, '(PTY)', cut-off bank copies). Each result lists its spellings, the "
         "records that tie each to it (a customs entry quotes the tax number; the bank lists whose account it is"
         ") and, for a name two register entries share, why they stay apart.",
         {"name": S | {"description": "a name, e.g. ELM MINRALS (PTY)"}}, ["name"]),
    spec("dealings", "Who else does this party deal with? From a director, clearing agent, address, party abroad or "
         "bank account (its id): every taxpayer it connects to, how (director, customs entries cleared, imports, "
         "payments...), the record ids behind each tie, and the worklist case each firm is on (null = no case), so "
         "one information request can go to several firms.",
         {"id": S | {"description": "a party id, e.g. NV-P-047, NV-A-001, FP-..., ADR-..., ACC-0001"}}, ["id"]),
    spec("money", "Bank payments in and out of a firm's accounts, by counterparty, with payment ids.",
         {"tin": S | {"description": "taxpayer id"}}, ["tin"]),
    spec("record", "Any record or party by id (payment, declaration, return, invoice, person, account...) with its "
         "direct neighbours.", {"id": S | {"description": "any node id"}}, ["id"]),
    spec("checks", "The nine relationship checks: id, title, what each asks, what to rule out, and how many findings "
         "it has. Give `check` (e.g. R4) for its Cypher text and the parameters it runs with."),
    spec("connection_path", "The shortest chain of records between two firms (register rows, returns, payments, "
         "declarations; never the derived SHARES_* shortcuts), up to 6 hops.",
         {"a": S | {"description": "taxpayer id"}, "b": S | {"description": "taxpayer id"}}, ["a", "b"]),
    spec("cypher", "Officer's own Cypher: a read-only query the officer wrote, run on the Relate graph as given; writes "
         "are refused by the engine. Not for answering on the officer's behalf: model-written Cypher gets about 4 in "
         "10 questions wrong, so prefer the fixed tools above. Use parameters, not string building. Up to 200 rows.",
         {"query": S | {"description": "Cypher"},
          "params": {"type": "object", "description": "query parameters"}}, ["query"]),
    spec("schema", "What is in the graph: node labels and relationship types with counts, the date window and the "
         "money floor the checks use."),
    spec("verify_refs", "Check citations: for each id, whether it is a record in the graph, with a short card of "
         "what it is. Run it on every id you cite.",
         {"ids": {"type": "array", "items": S, "maxItems": 100}}, ["ids"]),
]
next(t for t in TOOLS if t["name"] == "checks")["inputSchema"]["properties"]["check"] = S | {"description": "R1 to R9 (optional)"}

PROMPTS = [{"name": "investigate_case", "description": "Brief me on one case from the worklist, every claim cited.",
            "arguments": [{"name": "ref", "description": "case ref, e.g. NV-T-047", "required": True}]}]


class Tracelink:
    """The tools, on one read-only connection to the office store (as server.py chooses it)."""

    def __init__(self, store, office_uri=None):
        self.file = Graph(store)
        src = O.worklist_source(pathlib.Path(store).name, O.totals(self.file.db), self.file.hits(), office_uri)
        hits = src.pop("hits")
        self.office_db = O.connect(uri=office_uri) if src["engine"] != "demo file" else None
        self.store = f"Office store · {self.office_db.engine}" if self.office_db else "Demo file"
        self.source = src
        self.g = Graph.on(self.office_db, hits=hits, store=self.store) if self.office_db else self.file
        ids = {iid: checks.load(iid)[0] for iid in checks.IDS}
        self.cases = Cases(self.file.db, hits, ids)     # names and groups, as the server builds them

    def close(self):
        if self.office_db is not None:
            self.office_db.close()

    def about(self):
        """Which store answers, and why when it is the demo file."""
        return {"store": self.store, "version": self.source.get("version"),
                **({"storeNote": f"no office server: {self.source['note']}"} if self.office_db is None else {})}

    def dealings(self, nid):
        try:
            d = G.Explorer(self.g.db).dealings(nid)
        except G.BadRequest as e:
            return {"error": str(e)}
        if d is None:
            return {"error": f"no party with id {nid}"}
        return {"party": {"id": d["node"]["id"], "kind": d["node"]["kind"], "name": d["node"]["caption"]},
                "firms": [{**f, "case": self.cases.case_of(f["id"])} for f in d["firms"]],
                "total": d["total"], "capped": d["capped"]}

    def name(self, tin):
        return self.cases.taxpayers.get(tin, {}).get("name")

    def worklist(self):
        out = []
        for gr in self.cases.groups:
            out.append({"ref": gr["key"], "position": gr["position"], "status": gr["status"],
                        "statusLabel": {"slot": "Contact this month", "queued": "Waits for a slot"}[gr["status"]],
                        "firms": [{"id": m, "name": self.name(m), "amount": gr["amount"][m]} for m in gr["members"]],
                        "askFirst": gr["addressee"], "checks": [h["check"] for h in gr["hits"]],
                        "value": gr["value"], "why": gr["hits"][0]["why"]})
        return {"firmsScanned": len(self.cases.taxpayers), "cases": len(out), "worklist": out, "store": self.store}

    def case(self, ref):
        gr = self.cases.by_key.get(ref)
        if gr is None:
            groups = self.cases.groups_of(ref) if ref in self.cases.taxpayers else []
            if not groups:
                return {"error": f"no case {ref}; take a ref from `worklist`"}
            return {"ref": ref, "name": self.name(ref), "note": "this firm is part of these cases",
                    "cases": [self.case(x["key"]) for x in groups]}
        hits = []
        for h in gr["hits"]:
            asks, rule_out = ASKS.get(h["check"], (None, []))
            hits.append({"check": h["check"], "title": h["title"], "why": h["why"], "value": h["value"],
                         "ask": asks, "ruleOut": rule_out, "refs": h["refs"],
                         "cypher": checks.finding_query(h["check"], self.cases.params, h["members"])})
        return {"ref": ref, "firms": [{"id": m, "name": self.name(m)} for m in gr["members"]],
                "askFirst": gr["addressee"], "position": gr["position"], "status": gr["status"],
                "findings": hits, "note": "A check hit is a reason to ask, not proof of wrongdoing."}

    def checks(self, check=None):
        if check:
            if check not in checks.IDS:
                return {"error": f"no check {check}; R1 to R9"}
            title, desc, text = checks.load(check)
            return {"check": check, "title": title, "description": desc, "file": f"checks/{check}.cypher",
                    "cypher": text, "params": self.cases.params}
        out = []
        for iid in checks.IDS:
            asks, rule_out = ASKS.get(iid, (None, []))
            out.append({"check": iid, "title": checks.load(iid)[0], "ask": asks, "ruleOut": rule_out,
                        "findings": sum(1 for h in self.g.hits() if h["check"] == iid)})
        return out

    def connection_path(self, a, b):
        if a == b:
            return {"error": "give two different firms"}
        rows = self.g.rows(f"""
            MATCH (x:Taxpayer {{id: $a}}), (y:Taxpayer {{id: $b}})
            MATCH p = shortestPath((x)-[*..{MAX_PATH_HOPS}]-(y))
            WHERE all(r IN relationships(p) WHERE NOT type(r) STARTS WITH 'SHARES_')
            RETURN [n IN nodes(p) | {{id: n.id, name: n.label, kind: labels(n)[0]}}] AS nodes,
                   [r IN relationships(p) | {{type: type(r), from: startNode(r).id, to: endNode(r).id,
                                             ref: r.sourcePk}}] AS links""", {"a": a, "b": b})
        if not rows:
            missing = [t for t in (a, b) if t not in self.cases.taxpayers]
            return {"error": f"no taxpayer {', '.join(missing)}"} if missing else \
                {"path": None, "note": f"no chain of records within {MAX_PATH_HOPS} hops"}
        links = [{k: v for k, v in r.items() if v is not None} for r in rows[0]["links"]]
        return {"hops": len(links), "nodes": rows[0]["nodes"], "links": links}

    def verify_refs(self, ids):
        ids = [str(i) for i in ids][:100]
        ok = self.g.exists(ids) if ids else {}
        cards = self.g.cards([i for i in ids if ok.get(i)])
        return {"checked": len(ids), "unknown": [i for i in ids if not ok.get(i)],
                "records": [{"id": i, **cards.get(i, {})} for i in ids if ok.get(i)]}

    def call(self, name, a):
        if name == "worklist":
            return self.worklist()
        if name == "case":
            return self.case(a["ref"])
        if name == "find_name":
            return self.g.find_name(a["name"])
        if name in ("taxpayer", "money"):
            return getattr(self.g, name)(a["tin"])
        if name == "record":
            return self.g.record(a["id"])
        if name == "dealings":
            return self.dealings(a["id"])
        if name == "checks":
            return self.checks(a.get("check") or None)
        if name == "connection_path":
            return self.connection_path(a["a"], a["b"])
        if name == "cypher":
            return self.g.cypher(a["query"], a.get("params") or {})
        if name == "schema":
            return {**self.g.schema(), **self.about()}
        if name == "verify_refs":
            return self.verify_refs(a["ids"])
        raise KeyError(name)

    def prompt(self, name, args):
        if name != "investigate_case":
            raise KeyError(name)
        ref = args.get("ref") or "NV-T-047"
        text = (f"Brief me on case {ref} at the Norvale Revenue Office. Use the tracelink tools: `case` first, then "
                "follow the money and the register with `money`, `taxpayer`, `record`, `connection_path` or your own "
                "read-only `cypher`. Write two sentences in plain words, then the findings, each with the record ids "
                "it rests on, then what the officer could ask next. Say what a lawful explanation could be. Before "
                "you answer, run `verify_refs` on every id you cite and drop any finding whose ids are unknown.")
        return {"description": PROMPTS[0]["description"],
                "messages": [{"role": "user", "content": {"type": "text", "text": text}}]}


class Server:
    """JSON-RPC 2.0 over MCP: one message in, at most one message out."""

    def __init__(self, store, office_uri=None):
        self.t = Tracelink(store, office_uri)

    def handle(self, msg):
        if not isinstance(msg, dict) or msg.get("jsonrpc") != "2.0" or not isinstance(msg.get("method"), str):
            return err(msg.get("id") if isinstance(msg, dict) else None, -32600, "invalid request")
        mid, method, p = msg.get("id"), msg["method"], msg.get("params") or {}
        if "id" not in msg:          # a notification (initialized, cancelled ...): no answer
            return None
        try:
            return ok(mid, self.answer(method, p))
        except LookupError as e:
            return err(mid, -32601 if e.args and e.args[0] == method else -32602, f"unknown: {e}")
        except (TypeError, ValueError) as e:
            return err(mid, -32602, str(e))

    def answer(self, method, p):
        if method == "initialize":
            v = p.get("protocolVersion")
            return {"protocolVersion": v if v in PROTOCOLS else PROTOCOLS[0],
                    "capabilities": {"tools": {"listChanged": False}, "prompts": {"listChanged": False}},
                    "serverInfo": {"name": NAME, "title": "Tracelink (Norvale tax worklist on Relate)",
                                   "version": VERSION},
                    "instructions": INSTRUCTIONS + f"\nThe tools read: {self.t.store}."}
        if method == "ping":
            return {}
        if method == "tools/list":
            return {"tools": TOOLS}
        if method == "tools/call":
            return self.tool(p.get("name"), p.get("arguments") or {})
        if method == "prompts/list":
            return {"prompts": PROMPTS}
        if method == "prompts/get":
            return self.t.prompt(p.get("name"), p.get("arguments") or {})
        raise LookupError(method)

    def tool(self, name, args):
        spec_ = next((x for x in TOOLS if x["name"] == name), None)
        if spec_ is None:
            raise KeyError(f"tool {name}")
        missing = [k for k in spec_["inputSchema"]["required"] if k not in args]
        if missing:
            return result({"error": f"missing {', '.join(missing)}"}, True)
        try:
            out = self.t.call(name, args)
        except Exception as e:       # the client sees the error and can fix its call
            return result({"error": f"{type(e).__name__}: {e}"[:500]}, True)
        return result(out, isinstance(out, dict) and "error" in out)


def result(out, is_error=False):
    """A tool result: the JSON as text, and as structuredContent (always an object: a list comes as {"rows": [...]})."""
    r = {"content": [{"type": "text", "text": json.dumps(out, ensure_ascii=False)}], "isError": is_error}
    r["structuredContent"] = out if isinstance(out, dict) else {"rows": out}
    return r


def ok(mid, res):
    return {"jsonrpc": "2.0", "id": mid, "result": res}


def err(mid, code, message):
    return {"jsonrpc": "2.0", "id": mid, "error": {"code": code, "message": message}}


def serve(store, inp=sys.stdin, out=sys.stdout, office_uri=None):
    srv = Server(store, office_uri)
    print(f"tracelink MCP: the tools read {srv.t.store}", file=sys.stderr, flush=True)
    try:
        for line in inp:
            if not line.strip():
                continue
            try:
                msg = json.loads(line)
            except json.JSONDecodeError:
                reply = err(None, -32700, "parse error")
            else:
                reply = ([r for r in (srv.handle(m) for m in msg) if r] or None) if isinstance(msg, list) \
                    else srv.handle(msg)
            if reply:
                out.write(json.dumps(reply, ensure_ascii=False) + "\n")
                out.flush()
    finally:
        srv.t.close()


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--store", default=str(ROOT / "data/demo.rl"))
    ap.add_argument("--office", default=None, help="the office store's Bolt address, or 'off' to let the demo file "
                    f"play it (default $TRACELINK_OFFICE or {O.DEFAULT_URI})")
    a = ap.parse_args(argv)
    serve(a.store, office_uri=a.office)


if __name__ == "__main__":
    main()
