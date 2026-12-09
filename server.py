"""Serve the Tracelink front-end on the Relate store: the page, its case export and the case API (demo mode).

    python server.py                       # http://127.0.0.1:8000, store data/demo.rl
    python server.py --port 8010 --store data/other.rl

Everything is read from Relate through a read-only connection (agent/graph.py), so nothing here can change the graph.
At startup the nine relationship checks run once and the export is built in memory:

  /data/meta.json, /data/worklist.json, /data/cases/<ref>.json    what the front-end's static export would hold

The case API answers in demo mode (one synthetic world, "norvale"):

  /api/health                     mode, the store's build stamp, its node and link counts, and how long the checks took
  /api/case/<ref>                 one firm: records by kind, checks that fired, direct neighbours
  /api/case/<ref>/relationships   its group cases with each check's proof records, and the data-gap list
  /api/case/<ref>/drawing         the Relationships drawing: dots, lines with their records, steps of 25; for a
                                  group key (refs joined by +) one drawing seeded on every member
  /api/case/<ref>/routes?from=<id>[&to=<id>]  how a record is linked to the case firm: up to 3 routes of record
                                  links (4 links at most) asked of Relate on the case copy, read as numbered steps
  /api/case/<ref>/outcomes        how the case was closed, if it was (the ledger's close line), else empty
  /api/groups                     every case in queue order, without proofs
  /api/group/<key>                one case (key = member refs joined by +) with proofs

The graph explorer (tracelink/graphapi.py) reads the office store, as the worklist does (the office graph server
over Bolt when it runs, else data/demo.rl); each answer names it in `store` ("Office store · Neo4j" or "Demo file"):

  /api/graph/schema               labels and relationship types with counts, families, the time range
  /api/graph/search?q=&limit=     ids and names that start with q, and names as any record spells them (tracelink/names.py)
  /api/graph/node/<id>            one node and its expand menu
  /api/graph/expand/<id>?type=&family=&dir=&limit=   its neighbours
  /api/graph/dealings/<id>        who else a person, clearing agent, address, party abroad or account deals with
  POST /api/graph/cypher {query}  the analyst's own read-only Cypher (10 s, 500 rows), on its own connection

The case agent (agent/brief.py) answers on its own read-only connection and thread:

  POST /api/case/<ref>/brief {question?}   a briefing on one firm, every finding with the records it cites (and a
                                  card per record); a model when LLM_API_KEY is set, else offline from the checks.
                                  One brief at a time; the plain briefing (no question) is kept per firm.
  GET /api/sources?ids=a,b        "Check the brief's sources": each cited id opened in the store, found or not.

Each case is worked in its own Relate file (tracelink/casecopy.py), with a worker thread of its own:

  GET /api/case/<ref>/copy        the case copy: none yet, open (records, links, source, the checks on it), or sealed
  POST /api/case/<ref>/copy {}    copy the case out of the office store into cases/<ref>.rl (kept if it exists)
  POST /api/case/<ref>/close {outcome, reason, letterSent?, notes?: {guessId: note}, officer?}
                                  close the case (4zv): an outcome (request-sent, explained, review, audit), a one-line
                                  reason, a note on each suggestion left open; needs the case brief when a check fired.
                                  Writes a "close" line to cases/ledger.jsonl and the outcome on the copy, then seals it
  GET /api/case/<ref>/letter      the information request on the case: draft, signed (text, fingerprint, who, when)
                                  or sent (with the answer date, 28 days on)
  POST /api/case/<ref>/letter {action: signoff|change|sent|ask|look|nolook, text?, reviewer?, result?, line?,
                                  reason?, officer?}
                                  one step on the letter (4zv): sign off the text (six headed parts), open it for a
                                  change (clears the sign-off), mark it sent; ask a colleague for a second look, their
                                  look (agree, change, stop: a typed name, not the signer), or "No second look: {reason}";
                                  on the copy's note and in the ledger
  GET /api/closed                 every closed case: {ref: outcome, reason, who, when, seal fingerprint, and its latest
                                  re-check after an amendment (rc1, python -m tracelink.recheck): holds, line, when}
  POST /api/case/<ref>/reopen {}  "Open a second review" (ro2, the officer only): when the latest re-check of the sealed
                                  case says it no longer holds, a new copy of the case is made from the office store as
                                  it is now, amendments included, as cases/<ref>.r2.rl; the sealed first review is never
                                  written again. A "reopen" ledger line says who, when, why and which seal it follows
  GET /api/case/<ref>/reviews     the case's earlier, sealed reviews (read only): each one's seal, close line and re-checks
  GET /api/parts                  the part (Prepare or Decide) each open case copy is in, and each Prepare check's
                                  worklist line (pd1 part 3)
  GET /api/waiting                for each open case copy, how many office records and amendments are new or changed
                                  since it was made: {waiting: {ref: count}} (sh1; cases without a copy are not compared)
  POST /api/case/<ref>/seal {}    seal without an outcome (kept for scripts; the page closes instead): sha256 of the file and a plain JSON export beside it, the checks version,
                                  the officer's result and the ledger's decisions in cases/<ref>.seal.json;
                                  never written again (python -m tracelink.verify_case checks it)
  POST /api/case/<ref>/verify {altered?}  "Check this case again" (sh1): the same as python -m tracelink.verify_case
                                  cases/<ref>.seal.json --expect <its seal fingerprint>; {altered: true} checks the
                                  shipped altered demo copy instead (examples/case-file/NV-T-047-altered), to see one fail;
                                  {review: 1} checks an earlier review's seal (ro2)
  GET /api/case/<ref>/guesses     the agent's guesses on the copy (agent/propose.py), each with what the nine checks
                                  would find if it were true, worked out by this server, never by the agent
  POST /api/case/<ref>/guesses {} the agent reads the copy and proposes guesses (scripted for the demo cases when
                                  there is no model key); a sealed copy takes none (409); a guess an officer
                                  rejected (on any case) is refused in code with the officer's reason: rejections
                                  are NOT_SAME / NOT_LINKED links in cases/review.rl, carried into the copy, and
                                  review/ruled-out.cypher finds them
  GET /api/case/<ref>/guesses?cutoff=  also lists the record-linkage matches in the copy at or above the cutoff
  POST /api/case/<ref>/match {a, b, cutoff?}  one listed match becomes a suggestion (no model), with its what-if
  POST /api/case/<ref>/decide {guessId, decision: accept|reject, reason, seen: [ids], officer?}
                                  the officer's decision (tracelink/review.py): accept needs every cited record
                                  opened; the cited records are read again from the office store first, and if one
                                  changed or is gone the decision waits (409, "changed"); else one line is appended
                                  to cases/ledger.jsonl and the guess is marked on the copy
  POST /api/case/<ref>/refresh {} "Get changes": the copy made again from the office store, its guesses kept
  GET /api/case/<ref>/since       records added or changed in the office store since the copy was made (by the
                                  copy's own rule: two steps out plus what the matches reach), and the amendments
                                  in the later batch that supersede a record in the copy (`amendments`); Brief me
                                  answers the same count as `officeChanges`
  POST /api/case/<ref>/pull {}    "Pull them in": those records come into the copy, stamped as pulled (sealed: 409);
                                  amendments are applied to the copy and the nine checks run before and after
                                  (`same`, `line`); a decision citing an amended record waits until they are in
  GET /api/ledger                 the review ledger, every decision, oldest first
  POST /api/case/<ref>/explanations {}
                                  the agent names 3-5 lawful and unlawful explanations (agent/explain.py; scripted
                                  with no model key); the server tests each on a throwaway in-memory copy of the case
                                  copy (tracelink/explain.py): records for, records against, what is missing, what
                                  the nine checks find there. No score, no ranking. The copies are gone afterwards
  GET /api/case/<ref>/explanations   the last such run on this case (state "none" before one)

Anything else under /api answers JSON (404, or 503 for saved views and export, which this server does not offer),
and every other write is refused (405). The server listens on 127.0.0.1 only and answers only requests
addressed to this machine. It never reads data/planted.json.

One-click runs (Dockerfile, .devcontainer/) widen this on purpose, and only as far as they name:

  --bind 0.0.0.0                  listen on every address inside a container (publish it as 127.0.0.1:8000:8000)
  --allow-host NAME               also answer requests (and accept page writes) addressed to NAME, on any port;
                                  repeatable, or a comma list in $TRACELINK_ALLOW_HOSTS (a Codespace's forwarded name)
"""

import argparse
import json
import mimetypes
import pathlib
import re
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlsplit

ROOT = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
import relate  # noqa: E402

from agent import brief as A  # noqa: E402
from agent import trace as T  # noqa: E402
from agent import propose as P  # noqa: E402
from agent.graph import SOURCES_MAX, Graph  # noqa: E402
from checks import run as checks  # noqa: E402
from tracelink import drawing as D  # noqa: E402
from tracelink import graphapi as G  # noqa: E402
from tracelink import office as O  # noqa: E402
from tracelink.casecopy import CASES, Desk, relate_cli, this_review  # noqa: E402
from tracelink.agentqueue import AgentQueue, Busy  # noqa: E402
from tracelink import guesses as Guess  # noqa: E402
from tracelink import review as Review  # noqa: E402
from tracelink import letter as Letter  # noqa: E402
from tracelink import recheck as Recheck  # noqa: E402
from tracelink import verify_case as Verify  # noqa: E402
from tracelink import dump as Dump  # noqa: E402
from tracelink import routes as Routes  # noqa: E402
from tracelink import parts as Parts  # noqa: E402
from tracelink import staff as Staff  # noqa: E402
from tracelink import routing as Routing  # noqa: E402
from concurrent.futures import TimeoutError as FutureTimeout  # noqa: E402
from agent import explain as EX  # noqa: E402
from tracelink.cases import Cases  # noqa: E402

DIST = ROOT / "web" / "dist"
WORLD = "norvale"
FIRM = re.compile(r"^NV-T-\d{1,6}\Z")
CASE_REF = re.compile(r"^NV-T-\d{1,6}(\+NV-T-\d{1,6}){0,49}\Z")
LOOPBACK = ("127.0.0.1", "localhost", "[::1]")
CYPHER_BODY = 8 * 1024
LETTER_BODY = 64 * 1024      # a signed letter's text (tracelink/letter.py TEXT_MAX characters) as JSON
QUESTION_MAX = 500
TICKET = re.compile(r"[A-Za-z0-9-]{1,40}")


class World:
    """Everything the server answers, computed from the store once (drawings on first ask, then kept).

    A Relate connection belongs to the thread that opened it, so one worker thread opens the store and runs every
    query; request threads hand it work and wait."""

    def __init__(self, store, office_uri=None, cases_dir=CASES):
        self.pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="relate")
        self.graph = self.pool.submit(Graph, store).result()   # read_only=True: Relate refuses any write
        self.db = self.graph.db
        self.lock = threading.Lock()
        ids = {iid: checks.load(iid)[0] for iid in checks.IDS}
        t0 = time.perf_counter()
        hits = self.pool.submit(self.graph.hits).result()      # the nine checks, run once
        self.checks_ms = round((time.perf_counter() - t0) * 1000)
        mine = self.pool.submit(lambda: O.totals(self.db)).result()
        self.office = O.worklist_source(pathlib.Path(store).name, mine, hits, office_uri)   # the office store builds the worklist if it runs
        hits = self.office.pop("hits")
        self.cases = self.pool.submit(lambda: Cases(self.db, hits, ids)).result()
        self.loaded = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(pathlib.Path(store).stat().st_mtime))
        self.static = {"meta.json": self.cases.meta, "worklist.json": self.cases.rows}
        self.memo = {}
        # Explore (search, one record, expand, dealings, the legend and the Cypher box) reads the office store, as the
        # worklist does: the office graph server over Bolt when it built the worklist, else the demo file.
        self.office_db = O.connect(uri=office_uri) if self.office["engine"] != "demo file" else None
        self.store = f"Office store · {self.office_db.engine}" if self.office_db else "Demo file"
        self.explore_pool = (ThreadPoolExecutor(max_workers=2, thread_name_prefix="office-explore") if self.office_db
                             else self.pool)
        self.explorer = G.Explorer(self.office_db or self.db, self.loaded)
        self.explore_pool.submit(self.explorer.schema).result()    # the legend is counted once, at start
        # The Cypher box gets its own read-only connection and thread, so a slow query never holds up the case pages.
        self.box_pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="relate-cypher")
        self.box = self.box_pool.submit(lambda: G.CypherBox(
            self.office_db or relate.connect(str(store), read_only=True))).result()
        self.box_busy = threading.Lock()
        # The case agent: its own read-only connection on its own thread, one briefing at a time.
        self.agent_pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="relate-agent")
        self.agent_graph = self.agent_pool.submit(Graph, store).result()
        self.queue = AgentQueue()       # one agent run at a time, in the order asked; the page sees its place (4zm)
        self.cases_dir = pathlib.Path(cases_dir)
        # Each case is worked in its own Relate file under cases/, copied out of the office store when the case opens.
        self.office_uri = office_uri
        # With Neo4j as the office store and the relate CLI on PATH, Relate's own `relate pull` makes the copy (4zx);
        # else our Bolt code (any Bolt server) or the demo file. The CLI is never required.
        self.copies = Desk(cases_dir, self._read_office, self.cases.hits,
                           cli=lambda: relate_cli() if self.office["engine"] == "Neo4j" else None,
                           amended=self._amended, opened=self._opened)
        self.routing = Routing.load()       # where each check's hits open: Prepare or Decide (pd1)
        self.amend_lock = threading.Lock()
        self.explained = {}
        self.ledger = Review.Ledger(pathlib.Path(cases_dir) / "ledger.jsonl")
        # Every rejection, on any case, as a NOT_SAME / NOT_LINKED link in the office's review file (one writer thread).
        self.review = Review.ReviewGraph(pathlib.Path(cases_dir) / "review.rl", self.ledger)

    def close(self):
        """Close every Relate connection on the thread that owns it, so the interpreter exits quietly."""
        def drop(obj, attr):
            db = getattr(obj, attr, None)
            if db is not None and hasattr(db, "close"):
                db.close()
            setattr(obj, attr, None)
        self.copies.close()
        if self.office_db is not None:
            self.office_db.close()
            self.box.db = None
            self.explore_pool.shutdown()
        for pool, obj, attr in ((self.box_pool, self.box, "db"), (self.agent_pool, self.agent_graph, "db"),
                                (self.review.pool, self.review, "_db"), (self.pool, self.cases, "findings"),
                                (self.pool, self.graph, "db")):
            pool.submit(drop, obj, attr).result()
        for pool in (self.box_pool, self.agent_pool, self.review.pool, self.pool):
            pool.shutdown()
        self.db = None

    def _read_office(self, fn):
        """fn(db, name) where the worklist came from: the office graph server over Bolt, else data/demo.rl."""
        if self.office["engine"] != "demo file":
            db = O.connect(uri=self.office_uri)
            if db is not None:
                try:
                    return fn(db, db.engine)
                finally:
                    db.close()
        return self.pool.submit(fn, self.db, "demo file").result()

    def _amended(self, keys):
        """The amendments in the office's later batch that supersede any of `keys` (review/amended.cypher, sh1 part 4):
        in the office graph server when the worklist came from it, and in cases/office-amendments.rl, the Relate file
        that stands in for the later batch on the demo file (opened read-only for the one read, then closed)."""
        found = {}
        if self.office["engine"] != "demo file":
            for a in self._read_office(lambda db, _name: Recheck.amendments_for(db, keys)):
                found[a["id"]] = a
        path = self.cases_dir / Recheck.STORE_NAME
        if path.is_file():
            with self.amend_lock:
                db = relate.connect(str(path), read_only=True)
                try:
                    for a in Recheck.amendments_for(db, keys):
                        found.setdefault(a["id"], a)
                finally:
                    db.close()
        return sorted(found.values(), key=lambda a: (a["on"], a["id"]))

    def _route(self, ref):
        """The part a newly opened case starts in (step pd1): from its checks' routes, and Prepare too when record
        matching lists a pair on its copy whose what-if adds or removes a finding."""
        rel = (self.cases.cases.get(ref) or {}).get("rel") or []
        try:
            ms = self.copies.run(ref, lambda db: Guess.matches(db, None, ref)) or {}
        except Exception:   # noqa: BLE001 - a copy without record linkage has nothing to judge
            ms = {}
        guess = any((m.get("whatIf") or {}).get("added") or (m.get("whatIf") or {}).get("gone")
                    for m in ms.get("rows", []) if not m.get("guessId"))
        return Routing.case_route(rel, self.routing, guess)

    def _opened(self, ref):
        """A new case copy gets the part its route gives, written once on the copy and in the ledger."""
        if self.copies.status(ref)["state"] != "open":
            return
        route = self._route(ref)
        got = self.copies.part(ref, lambda cur: (Parts.opening(route), True) if cur["part"] is None else (cur, False))
        if got and got[1]:
            self.ledger.append(Parts.opened_entry(ref, got[0]))

    def _refs(self, ref):
        """The records the office's findings on this firm cite (the first look needs one of them opened)."""
        return [x for h in self.cases.hits if ref in h["members"] for x in h["refs"]]

    def part(self, ref):
        """GET /api/case/<ref>/part: which part the case is in, how it got there and what is left (step pd1)."""
        bad = self._firm(ref)
        if bad:
            return bad
        self.copies.settled(ref)
        st = self.copies.part(ref)
        if st is None:
            return 200, {"ref": ref, "copy": "none", "part": None}
        sealed = self.copies.status(ref)["state"] == "sealed"
        gs = self.copies.run(ref, Guess.listing)
        judged = [{**{k: g.get(k) for k in ("guessId", "kind", "a", "b", "aName", "bName", "status", "decisionReason",
                                            "decidedBy", "decidedAt", "sentBackReason", "refs")},
                   "adds": g.get("status") == "accepted" and bool((g.get("whatIf") or {}).get("added")),
                   "addsChecks": sorted({f.get("check") for f in (g.get("whatIf") or {}).get("added") or () if f.get("check")})
                   if g.get("status") == "accepted" else []}
                  for g in gs if g.get("status") in ("accepted", "rejected")]
        open_ = [g["guessId"] for g in gs if g.get("status") == "proposed"]
        # The strip's "{n} left to judge" in Prepare: suggestions waiting, plus record-matching pairs not yet judged
        # whose what-if adds or removes a finding (the same pairs that open a case in Prepare).
        to_judge = None
        if st.get("part") == "prepare" and not sealed:
            try:
                ms = self.copies.run(ref, lambda db: Guess.matches(db, None, ref)) or {}
            except Exception:   # noqa: BLE001 - a copy without record linkage has no pairs
                ms = {}
            to_judge = len(open_) + sum(1 for m in ms.get("rows", []) if not m.get("guessId") and (
                (m.get("whatIf") or {}).get("added") or (m.get("whatIf") or {}).get("gone")))
        closing = Review.closings(self.ledger.entries()).get(ref)
        moves = [e for e in this_review(self.ledger.entries(), ref) if e.get("decision") == "part"]
        return 200, {"ref": ref, "copy": "sealed" if sealed else "open", **st, "judged": judged, "open": open_,
                     "toJudge": to_judge,
                     "moves": moves, "closed": {k: closing.get(k) for k in ("outcome", "outcomeLabel", "at", "officer")}
                     if closing else None, "officer": Review.DEFAULT_OFFICER,
                     "nothingToJudge": bool(st.get("route")) and st["route"]["part"] == "decide"
                     and not st["route"]["why"]}

    def role_gate(self, ref, kind, body):
        """Step ro1: the analyst prepares, the officer decides. When the request names a role (`as`, or the
        X-Tracelink-As header), an action of the other role's part is refused (403) and the person recorded is
        that role's ("Ana Lind, analyst"), written into `officer` for the code below. None when allowed."""
        action = body.get("action") if kind == "part" else kind
        if kind == "letter" and action == "look":
            action = None       # the second look is a colleague's, named by the officer who asked for it
        if kind == "brief" and not body.get("question") and not body.get("again") and self.kept_brief(ref):
            action = None       # showing a kept brief again is reading, not asking
        if action is None:
            return None
        part = (self.copies.part(ref) or {}).get("part") if action == "agent" else None
        try:
            who = Staff.check(body, action, part)
        except Staff.WrongRole as e:
            return 403, {"error": str(e), "role": body.get("as")}
        if who is not None:
            body["officer"] = who
        return None

    def part_move(self, ref, body):
        """POST /api/case/<ref>/part {action: handover|sendback|agent|firstlook, ...}: one move between the parts,
        written on the copy and as one ledger line (who, when, from, to, why)."""
        bad = self._firm(ref)
        if bad:
            return bad
        action = body.get("action")
        officer = " ".join(str(body.get("officer") or "").split())[:Review.OFFICER_MAX] or Review.DEFAULT_OFFICER
        st = self.copies.status(ref)
        if st["state"] == "none":
            return 409, {"error": "this case has no copy yet"}
        if st["state"] == "sealed":
            return 409, {"error": "this case is closed and sealed; its part cannot change"}
        gs = self.copies.run(ref, Guess.listing)
        guess = body.get("guessId")
        if action == "handover":
            left = [f"{g.get('aName') or g.get('a')} and {g.get('bName') or g.get('b')}" for g in gs
                    if g.get("status") == "proposed"]
            step = lambda cur: Parts.handover(cur, body.get("wrong"), officer, left)  # noqa: E731
        elif action == "sendback":
            if guess is not None:
                g = next((x for x in gs if x["guessId"] == guess), None)
                if g is None:
                    return 404, {"error": f"no suggestion {guess} on this case"}
                if g.get("status") != "accepted":
                    return 409, {"error": "only an accepted link can be sent back; a rejection holds office-wide"}
            def step(cur):      # the link sent back is a question again: it no longer needs a new look as a judgment
                new, move = Parts.send_back(cur, body.get("reason"), officer, guess)
                return {**new, "newLook": {k: v for k, v in (new.get("newLook") or {}).items() if k != guess}}, move
        elif action == "agent":
            step = lambda cur: Parts.ask_agent(cur, officer)  # noqa: E731
        elif action == "firstlook":
            seen = body.get("seen") or []
            if not isinstance(seen, list):
                return 400, {"error": "seen is the list of record ids you opened"}
            step = lambda cur: Parts.first_look(cur, seen, self._refs(ref), officer)  # noqa: E731
        else:
            return 400, {"error": "action is one of handover, sendback, agent, firstlook"}
        try:
            got = self.copies.part(ref, step)
        except Parts.Refused as e:
            return 409, {"error": str(e)}
        if got is None:
            return 409, {"error": "this case has no copy yet"}
        new, move = got
        if action == "sendback" and guess is not None:
            self.copies.run(ref, lambda db: (db.execute(
                "MATCH (x:Guess {guessId: $id}) SET x.status = 'proposed', x.sentBackReason = $r, x.sentBackAt = $at",
                {"id": guess, "r": move["reason"], "at": move["at"]}), db.flush()))
        e = self.ledger.append(Parts.entry(ref, move))
        return 200, {**self.part(ref)[1], "moved": e}

    def copy_status(self, ref):
        return self._firm(ref) or (200, self.copies.status(ref))

    def copy_open(self, ref):
        bad = self._firm(ref)
        if bad:
            return bad
        st = self.copies.open(ref)
        self._carry(ref, st)
        return 200, st

    def _carry(self, ref, st):
        """The officers' rejections go into the case copy with the case, as links between its records."""
        if st and st.get("state") == "open":
            rows = self.review.rejections()
            if rows:
                self.copies.run(ref, lambda db: Review.carry(db, rows))

    def copy_seal(self, ref):
        bad = self._firm(ref)
        if bad:
            return bad
        s = self.copies.seal(ref, self.ledger.entries())
        return (409, {"error": "this case has no copy to seal yet"}) if s is None else (200, s)

    _verifying = threading.Lock()   # one re-check of a seal at a time: each opens a Relate file and runs nine checks

    def verify_case(self, ref, body):
        """POST /api/case/<ref>/verify: "Check this case again" on a closed case (sh1). The same code as
        `python -m tracelink.verify_case cases/<ref>.seal.json --expect <seal fingerprint>`: the seal, both files'
        fingerprints, the model in the file, the decisions and the nine checks on a copy of the Relate file and on the
        export. Nothing is written. {altered: true} checks the shipped altered demo copy instead ("See a check fail")."""
        bad = self._firm(ref)
        if bad:
            return bad
        if body.get("altered") is True:
            seal_path = Verify.DEMO / "NV-T-047-altered" / "NV-T-047.seal.json"
            if not seal_path.is_file():
                return 404, {"error": "the altered demo copy is not in this repository"}
            expect = None
        else:
            earlier = {r["review"]: r for r in self.copies.earlier(ref)}
            if body.get("review") is not None and body.get("review") != self.copies.review(ref):
                got = earlier.get(body.get("review"))      # ro2: an earlier review, sealed and never written again
                if got is None:
                    return 404, {"error": "this case has no such earlier review"}
                seal_path = self.copies.folder / got["file"].replace(".rl", ".seal.json")
                expect = (got["seal"] or {}).get("sealSha256")
            else:
                st = self.copies.status(ref)
                if st["state"] != "sealed":
                    return 409, {"error": "this case is not closed and sealed, so there is nothing to check again"}
                seal_path = self.copies.folder / f"{self.copies.stem(ref)}.seal.json"
                expect = (st.get("seal") or {}).get("sealSha256")
        try:
            seal = json.loads(seal_path.read_text())
        except (OSError, ValueError) as e:
            return 500, {"error": f"the seal could not be read ({type(e).__name__})"}
        try:
            rel = seal_path.relative_to(ROOT).as_posix()
        except ValueError:
            rel = seal_path.as_posix()
        command = f"python -m tracelink.verify_case {rel}" + (f" --expect {expect}" if expect else "")
        with self._verifying:
            try:
                r = Verify.verify(seal_path, expect)
            except SystemExit as e:     # a damaged or older seal: verify_case says why
                return 200, {"ok": False, "error": str(e), "lines": [], "problems": [str(e)], "command": command}
        found = [{"check": h.get("check"), "title": h.get("title", ""), "members": h.get("members", [])}
                 for h in seal.get("result", [])]
        pn = getattr(self.cases, "party_names", {}) or {}
        names = {m: pn[m] for h in found for m in h["members"] if m in pn}
        return 200, {**r, "case": seal.get("case"), "found": found, "names": names, "command": command,
                     "altered": body.get("altered") is True}

    def close_case(self, ref, body):
        """POST /api/case/<ref>/close: the officer closes the case (step 4zv). One action: the outcome goes to the
        ledger and onto the copy, and the copy is sealed with it. Refused while a suggestion is open without a note,
        or, when a check fired on the firm, before a case brief was made."""
        bad = self._firm(ref)
        if bad:
            return bad
        st = self.copies.status(ref)
        if st["state"] == "none":
            return 409, {"error": "this case has no copy yet"}
        if st["state"] == "sealed":
            return 409, {"error": "this case is already closed and sealed"}
        seen = body.get("seen") if isinstance(body.get("seen"), list) else []
        not_yet = Parts.close_ready(self.copies.part(ref) or {}, body.get("outcome"), seen, self._refs(ref))
        if not_yet:
            return 409, {"error": not_yet}
        waiting = [g for g in self.copies.run(ref, Guess.listing) if g.get("status") == "proposed"]
        fired = any(ref in h["members"] for h in self.cases.hits) and body.get("outcome") != "no-risk"
        letter = self.copies.letter(ref) if fired else None     # a firm no check fired on has no letter to send
        try:
            c = Review.check_close(body, waiting, brief_needed=fired, briefed=self._brief_file(ref).is_file(),
                                   letter=letter)
        except ValueError as e:
            return 400, {"error": str(e), "open": [g["guessId"] for g in waiting]}
        e = Review.close_entry(ref, c)
        try:
            out = self.copies.close_case(ref, lambda db: Review.mark_closed(db, e), e, self.ledger.entries())
        except ValueError as err:
            return 409, {"error": str(err)}
        if out is None:
            return 409, {"error": "this case has no copy yet"}
        self.ledger.append(e)
        return 200, {**out, "closed": e}

    def reopen(self, ref, body):
        """POST /api/case/<ref>/reopen: "Open a second review" (step ro2). Only on a sealed case whose latest re-check
        says it no longer holds; the role gate keeps it to the officer. A new copy of the case is made from the office
        store as it is now (amendments included) under its own file name, and a "reopen" line goes to the ledger. The
        sealed review stays as it was: its file, export and seal are never written again."""
        bad = self._firm(ref)
        if bad:
            return bad
        st = self.copies.status(ref)
        if st["state"] != "sealed":
            return 409, {"error": "only a closed and sealed case can get a second review" if st["state"] == "open"
                         else "this case has no copy yet"}
        seal = st.get("seal") or {}
        r = Recheck.latest(self.ledger.entries()).get(ref)
        if not r or r.get("sealSha256") != seal.get("sealSha256"):
            return 409, {"error": "no re-check has come back on this sealed case, so there is nothing to review again"}
        if r.get("holds"):
            return 409, {"error": "the re-check says the decision still holds, so there is nothing to review again"}
        officer = " ".join(str(body.get("officer") or "").split())[:Review.OFFICER_MAX] or Review.DEFAULT_OFFICER
        e = Review.reopen_entry(ref, self.copies.review(ref) + 1, officer, r, seal)
        try:
            out = self.copies.reopen(ref, {"at": e["at"], "officer": officer, "why": r.get("line"),
                                           "amendments": e["amendments"]})
        except ValueError as err:
            return 409, {"error": str(err)}
        if out is None:
            return 409, {"error": "this case has no copy yet"}
        self.ledger.append(e)
        self._carry(ref, out)
        return 200, {**out, "reopen": e}

    def reviews(self, ref):
        """GET /api/case/<ref>/reviews: the case's earlier reviews, sealed and read only (ro2): each one's seal (its
        outcome, findings and decisions inside), its close line and the re-checks of that seal."""
        bad = self._firm(ref)
        if bad:
            return bad
        entries = [x for x in self.ledger.entries() if x.get("case") == ref]
        out = []
        for r in self.copies.earlier(ref):
            sha = (r["seal"] or {}).get("sealSha256")
            close = next((x for x in entries if x.get("decision") == "close"
                          and x.get("at") == ((r["seal"] or {}).get("outcome") or {}).get("at")), None)
            out.append({**r, "closed": close or (r["seal"] or {}).get("outcome"),
                        "rechecks": [{k: x.get(k) for k in ("holds", "line", "at", "changes", "differences")}
                                     for x in entries if x.get("decision") == "recheck" and x.get("sealSha256") == sha]})
        return 200, {"ref": ref, "review": self.copies.review(ref), "earlier": out}

    def letter(self, ref):
        """GET /api/case/<ref>/letter: the information request's state on the case copy (draft, signed, sent)."""
        bad = self._firm(ref)
        if bad:
            return bad
        st = self.copies.letter(ref)
        if st is None:
            return 200, {"ref": ref, "state": "draft", "copy": "none"}
        return 200, {"ref": ref, **st}

    def letter_step(self, ref, body):
        """POST /api/case/<ref>/letter {action: signoff|change|sent|ask|look|nolook, ...}: one step on the letter (4zv),
        the second look included (ask a colleague, their look, or "No second look: {reason}").
        The step goes on the copy's note and, as a "letter" line, into the ledger."""
        bad = self._firm(ref)
        if bad:
            return bad
        if not any(ref in h["members"] for h in self.cases.hits):
            return 409, {"error": "no check fired on this firm, so there is no information request to send"}
        done = {}
        # The second-look rule reads the case's suggestions: one the signer accepted themselves asks for a look.
        guesses = (self.copies.run(ref, Guess.listing) if isinstance(body, dict) and body.get("action") == "signoff"
                   and self.copies.status(ref).get("state") == "open" else [])

        def step(cur):
            new, f = Letter.act(cur, body, briefed=self._brief_file(ref).is_file(), guesses=guesses)
            done["entry"] = Letter.entry(ref, f)
            return new
        try:
            st = self.copies.letter(ref, step)
        except ValueError as e:
            return (409 if "sealed" in str(e) else 400), {"error": str(e)}
        if st is None:
            return 409, {"error": "this case has no copy yet"}
        self.ledger.append(done["entry"])
        return 200, {"ref": ref, **st, "entry": done["entry"]}

    def closed(self):
        """GET /api/closed: every closed case, for the worklist."""
        out = {}
        entries = self.ledger.entries()
        again = Recheck.latest(entries)     # rc1: the latest re-check of a sealed case, when an amendment touched it
        every = {}                          # sh1 part 6: every re-check line, for "After the seal" on the case page
        for x in entries:
            if x.get("decision") == "recheck":
                every.setdefault(x["case"], []).append({k: x.get(k) for k in ("holds", "line", "at", "sealSha256")})
        for ref, e in Review.closings(entries).items():
            seal = self.copies.status(ref).get("seal") if FIRM.match(ref) else None
            r = again.get(ref)
            if r and seal and r.get("sealSha256") and r.get("sealSha256") != seal.get("sealSha256"):
                r = None        # ro2: a re-check of an earlier review's seal says nothing about this one
            out[ref] = {**{k: e.get(k) for k in ("outcome", "outcomeLabel", "reason", "officer", "at", "letterSent",
                                                        "madeBy")},
                        "sealSha256": (seal or {}).get("sealSha256"),
                        "recheck": {**{k: r.get(k) for k in ("holds", "line", "at")},
                                    "changes": r.get("changes") or [], "differences": r.get("differences") or [],
                                    "history": [{k: h[k] for k in ("holds", "line", "at")} for h in every.get(ref, [])
                                                if h.get("sealSha256") in (None, r.get("sealSha256"))]} if r else None,
                        "review": self.copies.review(ref) if FIRM.match(ref) else 1}
        return 200, {"closed": out}

    def parts(self):
        """GET /api/parts: the part each open case copy is in, for the worklist's status (pd1 part 3), and the
        worklist line of each check routed to Prepare, for cases not opened yet (they open in the part their row's
        `relPart` gives). A copy whose part cannot be read is left out."""
        out = {}
        for ref in self.copies.open_copies():
            if not FIRM.match(ref):
                continue
            try:
                st = self.copies.part(ref)
            except Exception:   # noqa: BLE001 - one unreadable copy does not hide the others
                continue
            if not st or not st.get("part"):
                continue
            line = None
            if st["part"] == "prepare":
                if st.get("sentBack"):
                    line = "Sent back from Decide"
                else:
                    line = next((w.get("line") for w in (st.get("route") or {}).get("why") or () if w.get("line")), None)
            n = self.copies.review(ref)
            out[ref] = {"part": st["part"], "line": line, "firstLook": bool(st.get("firstLook")),
                        **({"review": n} if n > 1 else {})}       # ro2: a second review says so
        lines = {r["check"]: Routing.worklist_line(r) for r in (self.routing or {}).get("routes", [])
                 if r.get("part") == "prepare"}
        return 200, {"parts": out, "routes": lines}

    def waiting(self):
        """GET /api/waiting: for each open case copy, how many records and amendments in the office store are new or
        changed since it was made (sh1 part 7, the worklist's "New records since the copy"). Only cases with a copy
        are compared; a copy whose comparison fails is left out, not counted as nothing."""
        out = {}
        for ref in self.copies.open_copies():
            if not FIRM.match(ref):
                continue
            try:
                ch = self.copies.changes(ref)
            except Exception:   # noqa: BLE001 - one unreadable copy does not hide the others
                continue
            if ch and ch.get("count"):
                out[ref] = ch["count"]
        return 200, {"waiting": out}

    def guesses(self, ref, cutoff=None):
        """GET /api/case/<ref>/guesses[?cutoff=]: the guesses on the case copy, each with what the checks would find,
        and the record-linkage matches at or above the officer's cutoff (default: the linkage run's own)."""
        bad = self._firm(ref)
        if bad:
            return bad
        st = self.copies.status(ref)

        def look(db):
            gs = Guess.listing(db)
            qs = Review.why_not_shown(db, gs)
            ms = Guess.matches(db, cutoff, ref)
            ids = [r for g in gs for r in g["refs"]] + [x for m in (ms or {}).get("rows", []) for x in m["refs"]]
            used = {n for m in (ms or {}).get("rows", []) for n in m["whyNotFrom"]} - set(qs)
            qs.update({n: q for n, q in Review.why_not_files() if n in used})
            return gs, Review.cards(db, ids), qs, ms
        gs, recs, qs, ms = self.copies.run(ref, look) if st["state"] != "none" else ([], {}, {}, None)
        return 200, {"ref": ref, "copy": st["state"], "guesses": gs, "records": recs, "agent": A.describe(),
                     "whyNotQueries": qs, "matches": ms,
                     "ledger": {"file": "cases/ledger.jsonl",
                            "decisions": sum(e.get("decision") != "part" for e in self.ledger.entries())}}

    def decide(self, ref, body):
        """POST /api/case/<ref>/decide: the officer accepts or rejects one guess with a one-line reason."""
        bad = self._firm(ref)
        if bad:
            return bad
        st = self.copies.status(ref)
        if st["state"] == "none":
            return 409, {"error": "this case has no copy yet"}
        if st["state"] == "sealed":
            return 409, {"error": "this case copy is sealed: nothing more can be decided"}
        if (self.copies.part(ref) or {}).get("part") == "decide":
            return 409, {"error": "the case is in Decide: links are judged in Prepare (send the case back first)",
                         "part": "decide"}
        gid, seen = body.get("guessId"), body.get("seen") or []
        if not isinstance(gid, str) or not isinstance(seen, list) or not all(isinstance(x, str) for x in seen):
            return 400, {"error": "send guessId and seen (the record ids you opened)"}
        if not all(isinstance(body.get(k), (str, type(None))) for k in ("decision", "reason", "officer")):
            return 400, {"error": "decision, reason and officer are text"}
        found = [g for g in self.copies.run(ref, Guess.listing) if g["guessId"] == gid]
        if not found:
            return 404, {"error": f"no guess {gid} on this case"}
        g = found[0]
        try:
            reason, officer = Review.check_decision(g, body.get("decision"), body.get("reason"), seen,
                                                    body.get("officer"))
        except ValueError as e:
            return 400, {"error": str(e)}
        mine = self.copies.run(ref, lambda db: Review.versions(db, g["refs"]))
        office = self._read_office(lambda db, _name: Review.versions(db, g["refs"]))
        amd = self.copies.amended_refs(ref, g["refs"])     # sh1: an amendment waits on, or was pulled for, a record
        changed = [{"id": r, "state": "gone" if office.get(r) is None else "changed"}
                   for r in g["refs"] if r not in amd["pulled"] and office.get(r) != mine.get(r)]
        changed += [{"id": a["supersedes"], "state": "amended", "what": a["what"], "on": a["on"]}
                    for a in amd["waiting"]]
        if changed:
            return 409, {"error": "records changed since the copy", "changed": changed,
                         "note": "The decision waits. Get changes, look at the records again, then decide."}
        e = self.ledger.append(Review.entry(ref, g, body["decision"], reason, officer, office))
        self.review.add(e)

        def mark(db):
            Review.mark(db, gid, e["decision"], reason, officer, e["at"])
            Review.carry(db, [e])      # a rejection is also a link in this copy (accept carries nothing)
        self.copies.run(ref, mark)
        return 200, {**self.guesses(ref)[1], "decided": e, "ruling": Review.ruling(e) if e["decision"] == "reject"
                     else None}

    def weigh_match(self, ref, body):
        """POST /api/case/<ref>/match {a, b, cutoff?}: one record-linkage match becomes a suggestion on the copy, with
        what the nine checks would find if the two entries were one (tracelink/guesses.py add_match). The model, when
        one is set up, writes only the one-line reason (agent/propose.py match_reason), off the copy's thread; without
        one, or when its line is not plain, a template does."""
        bad = self._firm(ref)
        if bad:
            return bad
        a, b, cutoff = body.get("a"), body.get("b"), body.get("cutoff")
        if not isinstance(a, str) or not isinstance(b, str) or len(a) > 120 or len(b) > 120:
            return 400, {"error": "send a and b, the two entries' ids"}
        if cutoff is not None and not isinstance(cutoff, (int, float)):
            return 400, {"error": "cutoff is a number"}
        st = self.copies.status(ref)
        if st["state"] == "none":
            return 409, {"error": "this case has no copy yet"}
        if st["state"] == "sealed":
            return 409, {"error": "this case copy is sealed: nothing more can be added"}
        if (self.copies.part(ref) or {}).get("part") == "decide":
            return 409, {"error": "the case is in Decide: links are judged in Prepare (send the case back first)",
                         "part": "decide"}

        rejected = self.review.rejections()

        def row(db):
            Review.carry(db, rejected)     # an officer's rejection cuts the match before it is listed
            return Guess.match_row(db, a, b, cutoff)
        try:
            said = P.match_reason(self.copies.run(ref, row))
        except Guess.Refused as e:
            return 409, {"error": str(e)}

        def work(db):
            return Guess.add_match(db, ref, a, b, cutoff, said)
        try:
            g = self.copies.run(ref, work)
        except Guess.Refused as e:
            return 409, {"error": str(e)}
        return 200, {**self.guesses(ref, cutoff)[1], "added": g["guessId"]}

    def refresh(self, ref):
        """POST /api/case/<ref>/refresh: "Get changes" from the office store into the copy (guesses kept)."""
        bad = self._firm(ref)
        if bad:
            return bad
        try:
            st = self.copies.refresh(ref)
        except ValueError as e:
            return 409, {"error": str(e)}
        self._carry(ref, st)
        return (409, {"error": "this case has no copy yet"}) if st is None else (200, st)

    def ledger_all(self):
        return 200, {"file": "cases/ledger.jsonl", "entries": self.ledger.entries()}

    def agent_queue(self, qs):
        """GET /api/agent/queue?ticket=…: what the agent is doing now and how many runs are ahead of this ticket."""
        t = (qs.get("ticket") or "").strip()
        return 200, self.queue.where(t if TICKET.fullmatch(t) else None)

    def propose(self, ref, ticket=None):
        """POST /api/case/<ref>/guesses {}: the agent reads the case copy (made now if there is none) and proposes
        guesses; the server works out what each would change. One agent run at a time (it shares the brief's lock)."""
        bad = self._firm(ref)
        if bad:
            return bad
        if self.copies.status(ref)["state"] == "sealed":
            return 409, {"error": "this case copy is sealed: nothing more can be added"}
        self.copies.open(ref)            # made now if there is none, so it has its part (pd1)
        if (self.copies.part(ref) or {}).get("part") == "decide":
            return 409, {"error": "the case is in Decide: return it to Prepare to ask the agent", "part": "decide"}
        try:
            with self.queue.turn("guesses", ref, ticket) as waited:
                self.copies.open(ref)
                t0 = time.perf_counter()
                res = P.investigate(lambda fn: self.copies.run(ref, fn), ref, rejected=self.review.rejections())
                res["seconds"] = round(time.perf_counter() - t0, 1)
                res["waitedSeconds"] = waited
        except Busy as e:
            return 503, {"error": f"{e} Nothing was run; try again.", "busy": True}
        return 200, {**self.guesses(ref)[1], "run": res}

    def explanations(self, ref):
        """GET /api/case/<ref>/explanations: the last run of the explanations on this case, if any."""
        bad = self._firm(ref)
        if bad:
            return bad
        got = self.explained.get(ref)
        return 200, got or {"ref": ref, "state": "none", "agent": A.describe()}

    def explain(self, ref, ticket=None):
        """POST /api/case/<ref>/explanations {}: name the explanations (agent or script) and test each one on its own
        throwaway copy of the case copy (made now if there is none). Shares the agent's lock."""
        bad = self._firm(ref)
        if bad:
            return bad
        if self.copies.status(ref)["state"] == "sealed":
            return 409, {"error": "this case is closed and sealed: nothing more runs on it"}
        try:
            with self.queue.turn("explanations", ref, ticket) as waited:
                self.copies.open(ref)
                t0 = time.perf_counter()
                script = self.copies.run(ref, Dump.dump)
                res = {**EX.run(script, ref), "seconds": round(time.perf_counter() - t0, 1), "waitedSeconds": waited,
                       "agent": {k: A.describe()[k] for k in ("live", "model")}}
        except Busy as e:
            return 503, {"error": f"{e} Nothing was run; try again.", "busy": True}
        self.explained[ref] = {"ref": ref, "state": "done", **res}
        return 200, self.explained[ref]

    def stamp(self):
        return {"mode": "demo", "world": WORLD}

    def fired_of(self, tin):
        return self.cases.fired(tin)

    def _memo(self, key, make):
        with self.lock:
            if key not in self.memo:
                self.memo[key] = self.pool.submit(make).result()
            return self.memo[key]

    # ---------- answers: (status, body) ----------
    def health(self):
        sch = self.explorer.schema()
        return 200, {"graph": {"loadedAt": self.loaded, "commit": None, "families": None, "engine": "Relate"},
                     "relate": {**sch["totals"],
                                "checks": len(checks.IDS), "checksMs": self.checks_ms},
                     "caseFiles": self.copies.summary(),
                     "agent": A.describe(), "office": self.office}

    def _firm(self, ref):
        if not FIRM.match(ref):
            return 400, {"error": "case references here are firms, NV-T-nnn"}
        if ref not in self.cases.taxpayers:
            return 404, {"error": "no such case"}
        return None

    ROUTE_ID = re.compile(r"[A-Za-z0-9:._-]{1,120}")
    ROUTE_WAIT = 5.0      # seconds: past this the page says Relate did not answer and changes nothing

    def routes(self, ref, qs):
        """GET /api/case/<ref>/routes?from=<id>[&to=<id>]: how a record is linked to the case firm (or to `to`), asked
        of Relate on the case copy (made now if there is none), record links only (tracelink/routes.py, step 4zy)."""
        bad = self._firm(ref)
        if bad:
            return bad
        a, b = qs.get("from") or "", qs.get("to") or ref
        if not (self.ROUTE_ID.fullmatch(a) and self.ROUTE_ID.fullmatch(b)):
            return 400, {"error": "from (and to, if given) must be record ids"}
        if self.copies.status(ref)["state"] == "none":
            self._carry(ref, self.copies.open(ref))
        hits = [h for h in self.cases.hits if ref in h["members"]]
        names = {iid: checks.load(iid)[0] for iid in checks.IDS}
        t0 = time.perf_counter()
        try:
            out = self.copies.run(ref, lambda db: Routes.routes(db, a, b, ref, hits, names), timeout=self.ROUTE_WAIT)
        except FutureTimeout:
            return 504, {"from": a, "to": b, "case": ref, "state": "timeout", "routes": [], "hubs": [],
                         "error": f"Relate did not answer within {self.ROUTE_WAIT:g} seconds"}
        out["ms"] = round((time.perf_counter() - t0) * 1000)
        out["store"] = "case copy"
        return 200, out

    def case(self, ref):
        bad = self._firm(ref)
        if bad:
            return bad
        return 200, self._memo(("case", ref), lambda: D.graph_case(self.db, ref, self.fired_of))

    def relationships(self, ref):
        return self._firm(ref) or (200, self.cases.relationships(ref))

    def drawing(self, ref):
        if "+" in ref:
            return self.group_drawing(ref)
        bad = self._firm(ref)
        if bad:
            return bad
        d = self._memo(("drawing", ref), lambda: D.drawing(self.db, ref, self.cases.relationships(ref), self.fired_of))
        return 200, {"ref": ref, **d, "dataAsAt": self.loaded, "period": None}

    def group_drawing(self, key):
        """A group case's one drawing: every member firm as this case, what links them first (4zk)."""
        if not CASE_REF.match(key):
            return 400, {"error": "not a group key"}
        g = self.cases.by_key.get(key)
        if g is None:
            return 404, {"error": "no such group case"}
        proof = [x for h in g["hits"] for x in h["refs"]]
        rels = {m: self.cases.relationships(m) for m in g["members"]}
        d = self._memo(("drawing", key), lambda: D.group_drawing(self.db, g["members"], rels, self.fired_of, proof,
                                                                  g["addressee"]))
        return 200, {"ref": key, **d, "dataAsAt": self.loaded, "period": None}

    def outcomes(self, ref):
        if not CASE_REF.match(ref):
            return 400, {"error": "not a case reference"}
        e = Review.closings(self.ledger.entries()).get(ref)
        return 200, {"ref": ref, "ledger": False, "outcomes": [], "closed": e}

    def groups(self):
        return 200, {"groups": [self.cases.group_answer(g, full=False) for g in self.cases.groups]}

    def group(self, key):
        if not CASE_REF.match(key):
            return 400, {"error": "not a group key"}
        g = self.cases.by_key.get(key)
        if g is None:
            return 404, {"error": "no such group case"}
        return 200, {"group": self.cases.group_answer(g)}

    # ---------- graph explorer ----------
    def _graph(self, fn, *a):
        try:
            out = self.explore_pool.submit(fn, *a).result()
        except G.BadRequest as e:
            return 400, {"error": str(e)}
        except Exception as e:  # noqa: BLE001 - the office server stopped answering: say so, do not fall back quietly
            if self.office_db is None:
                raise
            return 503, {"error": f"The office store ({self.office_db.engine}) did not answer: {type(e).__name__}",
                         "store": self.store}
        if out is None:
            return 404, {"error": "no such node", "store": self.store}
        return 200, {**out, "store": self.store}

    def graph_schema(self, qs):
        return self._graph(self.explorer.schema)

    def graph_search(self, qs):
        return self._graph(self.explorer.search, qs.get("q", ""), qs.get("limit"))

    def graph_node(self, nid, qs):
        return self._graph(self.explorer.node, nid)

    def graph_expand(self, nid, qs):
        return self._graph(self.explorer.expand, nid, qs.get("type"), qs.get("family"), qs.get("dir") or "both",
                           qs.get("limit"))

    def graph_dealings(self, nid, qs):
        """Who else this party deals with; each firm carries its worklist case, if it has one."""
        st, body = self._graph(self.explorer.dealings, nid)
        if st == 200:
            body = {**body, "firms": [{**f, "case": self.cases.case_of(f["id"])} for f in body["firms"]]}
        return st, body

    def cypher(self, query):
        # Queries take turns on the box's one connection; a query that waits longer than one run could take is turned away.
        if not self.box_busy.acquire(timeout=G.TIMEOUT_S + 2):
            return 429, {"error": "Another query is still running; try again in a moment."}
        try:
            st, body = self.box_pool.submit(self.box.answer, query).result()
            return st, {**body, "store": self.store}
        finally:
            self.box_busy.release()

    def brief(self, ref, question=None, ticket=None, again=False):
        """The agent's briefing on one firm. The plain one (no question) is kept beside the case copy with the copy's
        fingerprint: while the copy's records are unchanged, Brief me shows it again, with its date, and costs no
        model call; `again` asks the model anyway ("Brief me again")."""
        bad = self._firm(ref)
        if bad:
            return bad
        since = self._since(ref)
        if self.copies.status(ref)["state"] == "sealed":     # 4zv: a closed case takes no new Brief me run
            got = None if question else self.kept_brief(ref, sealed=True)
            if got:
                return 200, {**got, "officeChanges": since}
            return 409, {"error": "this case is closed and sealed: Brief me and Ask do not run on it", "sealed": True}
        if not question and not again:
            got = self.kept_brief(ref)
            if got:
                return 200, {**got, "officeChanges": since}
        try:
            with self.queue.turn("ask" if question else "brief", ref, ticket) as waited:
                out = self._brief(ref, question)
        except Busy as e:
            return 503, {"error": f"{e} Nothing was run; try again.", "busy": True}
        out["waitedSeconds"] = waited
        if out.get("run"):
            out["trace"] = self.keep_run(ref, out["run"])
            if not out["trace"].get("kept"):   # not kept (sealed copy): the same writing check on a throwaway graph
                items = out["run"].get("texts") or []
                v, hits = T.S.check_alone(items)
                out["trace"]["writing"] = {**T.S.summary(hits, v, len(items)), "alone": True}
        if not question and not out.get("note"):
            self.keep_brief(ref, out)
        return 200, {**out, "kept": False, "officeChanges": since}

    def _since(self, ref):
        """Before every Brief me: how many records the office store added or changed since the copy (None: no copy
        yet, or the office store could not be read)."""
        try:
            ch = self.copies.changes(ref)
        except Exception:   # noqa: BLE001 - the brief goes on without the count
            return None
        return None if ch is None else {"count": ch["count"], "sealed": ch["sealed"]}

    def since(self, ref):
        """GET /api/case/<ref>/since: records added or changed in the office store since the case copy was made."""
        bad = self._firm(ref)
        if bad:
            return bad
        ch = self.copies.changes(ref)
        return (409, {"error": "this case has no copy yet"}) if ch is None else (200, {"ref": ref, **ch})

    def pull_changes(self, ref):
        """POST /api/case/<ref>/pull: bring the office's new and changed records into the case copy."""
        bad = self._firm(ref)
        if bad:
            return bad
        try:
            got = self.copies.pull_changes(ref)
        except ValueError as e:
            return 409, {"error": str(e)}
        except RuntimeError as e:
            return 503, {"error": str(e)}
        if got is None:
            return 409, {"error": "this case has no copy yet"}
        return 200, {"ref": ref, **got, "copy": self.copies.status(ref)}

    def forget_briefs(self):
        """Drop every kept brief, so the next Brief me asks the model again (tests)."""
        for f in self.cases_dir.glob("*.brief.json"):
            f.unlink(missing_ok=True)

    def _brief_file(self, ref):
        return self.cases_dir / f"{self.copies.stem(ref)}.brief.json"     # each review has its own (ro2)

    def keep_brief(self, ref, out):
        """Keep the brief beside the case copy, with the copy's fingerprint after this run (pulled records included)."""
        try:
            fp = self.copies.fingerprint(ref)
            if fp:
                at = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
                self._brief_file(ref).write_text(json.dumps({"fingerprint": fp, "at": at, "brief": out}, default=str))
        except Exception as e:      # noqa: BLE001 - not keeping it only means the next Brief me asks the model again
            sys.stderr.write(f"brief for {ref} not kept: {type(e).__name__}\n")

    def kept_brief(self, ref, sealed=False):
        """The kept brief, if the case copy's records have not changed since it was written; else None. A closed
        case shows the brief it was closed on, whatever its fingerprint."""
        f = self._brief_file(ref)
        if not f.is_file():
            return None
        try:
            got = json.loads(f.read_text())
            if not sealed and (self.copies.status(ref)["state"] == "none"
                               or got["fingerprint"] != self.copies.fingerprint(ref)):
                return None
        except Exception:       # noqa: BLE001 - unreadable or no copy: brief again
            return None
        return {**got["brief"], "kept": True, "keptAt": got["at"], "waitedSeconds": 0}

    def _brief(self, ref, question):
        """One Brief me or Ask run on the agent's thread, with a card for every record it cites or read."""
        reads = self.brief_reads(ref)
        names = {k: (self.cases.taxpayers.get(k) or {}).get("name") for k in reads.keys}

        def run():
            t0 = time.perf_counter()
            b = A.brief(self.agent_graph, ref, question, reads=reads, names=names)
            refs = [r for k in ("findings", "may_say", "ask") for f in b.get(k) or [] for r in f["refs"]]
            refs += [r for s in (b.get("run") or {}).get("steps", []) for r in s["read"]]
            cards = reads.check(lambda g: g.cards(refs)) if reads else self.agent_graph.cards(refs)
            if reads:       # a record read from the office but not in the copy still gets its card
                rest = [r for r in dict.fromkeys(refs) if r not in cards]
                cards.update(reads.office(lambda g: g.cards(rest)) if rest else {})
            return {"ref": ref, "name": self.cases.taxpayers[ref]["name"], "question": question, **b,
                    "records": cards, "seconds": round(time.perf_counter() - t0, 1)}
        return self.agent_pool.submit(run).result()

    def brief_reads(self, ref):
        """Where Brief me reads (step 4zr, research 95): the office store through the office reader (Neo4j when it
        runs, else data/demo.rl), not the agent's own --store file; the facts check runs on the case copy, made now if
        there is none, and a cited record missing from the copy is pulled into it first. A sealed copy takes nothing,
        so then the check runs on the office store and nothing is pulled."""
        engine = self.office["engine"]
        hits = self.cases.hits
        office = lambda fn: self._read_office(lambda db, _name: fn(Graph.on(db, hits=hits)))  # noqa: E731
        keys = {m for h in hits if ref in h["members"] for m in h["members"]} | {ref}
        try:
            sealed = self.copies.status(ref)["state"] == "sealed"
            if not sealed:
                self.copies.open(ref)
        except Exception:   # noqa: BLE001 - no copy can be made: read and check on the office store alone
            sealed = True
        if sealed:
            return A.Reads(office, engine, keys=keys)
        return A.Reads(office, engine, keys=keys,
                       copy=lambda fn: self.copies.run(ref, lambda db: fn(Graph.on(db))),
                       present=lambda ids: self.copies.present(ref, ids),
                       pull=lambda ids: self.copies.pull(ref, ids),
                       setting=lambda key, value: self.copies.setting(ref, key, value))

    def keep_run(self, ref, run):
        """Keep a Brief me run's trace in the case copy (made now if there is none), never in the office store.
        Says where it went, or why it was not kept (a sealed copy takes nothing more)."""
        try:
            if self.copies.status(ref)["state"] == "sealed":
                return {"kept": False, "why": "the case copy is sealed, so this run was not added to it"}
            self.copies.open(ref)
            proc = T.R.load(run.get("procedure") or "brief")
            links, hits = self.copies.run(ref, lambda db: (T.write_run(db, proc, run, case=ref),
                                                           T.S.hits(db, run["id"])))
        except Exception as e:      # noqa: BLE001 - the brief stands even if its trace could not be kept
            return {"kept": False, "why": f"the run could not be kept ({type(e).__name__})"}
        return {"kept": True, "file": self.copies.shown(ref), "readLinks": links,
                "writing": T.S.summary(hits, T.S.rules()["version"], len(run.get("texts") or []))}

    def sources(self, qs):
        """GET /api/sources?ids=a,b,c: each id opened in the store (found or not, and what it is), with the time taken."""
        ids = [i.strip() for i in (qs.get("ids") or "").split(",") if i.strip()]
        if not ids:
            return 400, {"error": "send ?ids=id1,id2"}
        if len(ids) > SOURCES_MAX or any(len(i) > 120 for i in ids):
            return 400, {"error": f"at most {SOURCES_MAX} ids of up to 120 characters"}
        t0 = time.perf_counter()
        recs = self.pool.submit(self.graph.sources, ids).result()
        return 200, {"records": recs, "ms": round((time.perf_counter() - t0) * 1000, 1), "engine": "Relate"}

    def data(self, name):
        """The static export: meta.json, worklist.json, cases/<ref>.json."""
        if name in self.static:
            return self.static[name]
        m = re.fullmatch(r"cases/([^/]+)\.json", name)
        if m and CASE_REF.match(m.group(1)):
            return self.cases.cases.get(m.group(1))
        return None


def host_ok(host, port, allowed=()):
    """A request must name this machine at this port, or a name the operator allowed (any port): a page elsewhere
    re-pointing its name here is refused."""
    h = (host or "").strip().lower()
    if h in {f"{n}:{port}" for n in LOOPBACK}:
        return True
    return bool(allowed) and hostname(h) in allowed


def hostname(host):
    """'name:port' or '[::1]:port' -> the name alone, lower case."""
    h = (host or "").strip().lower()
    if h.startswith("["):
        return h.split("]")[0] + "]"
    return h.rsplit(":", 1)[0] if h.count(":") == 1 else h


def allowed_hosts(names=(), env=None):
    """The --allow-host names plus $TRACELINK_ALLOW_HOSTS (comma list), lower case, empties dropped."""
    import os
    raw = list(names) + (os.environ.get("TRACELINK_ALLOW_HOSTS", "") if env is None else env).split(",")
    return frozenset(n.strip().lower() for n in raw if n and n.strip())


def handler(world):
    class Handler(BaseHTTPRequestHandler):
        server_version = "TracelinkRelate/1"
        sys_version = ""

        def parse_request(self):
            if not super().parse_request():
                return False
            if not host_ok(self.headers.get("Host"), self.server.server_address[1], self.server.allowed_hosts):
                self.close_connection = True
                self.json(421, {"error": "this server answers requests addressed to this machine only"})
                return False
            return True

        def body(self, code, data, ctype, cache="no-store"):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Cache-Control", cache)
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(data)

        def json(self, code, obj, api=True):
            if api:
                obj = {**world.stamp(), **obj}
            self.body(code, json.dumps(obj, default=str).encode(), "application/json; charset=utf-8")

        def do_GET(self):  # noqa: N802
            url = urlsplit(self.path)
            path = unquote(url.path)
            try:
                if path.startswith("/api/"):
                    qs = {k: v[0] for k, v in parse_qs(url.query).items()}
                    return self.json(*self.api(path, qs))
                if path.startswith("/data/"):
                    obj = world.data(path[len("/data/"):])
                    if obj is None:
                        return self.json(404, {"error": "not in the export"}, api=False)
                    return self.json(200, obj, api=False)
                return self.static(path)
            except Exception as e:      # noqa: BLE001 - one bad request never takes the server down
                sys.stderr.write(f"error on {path}: {type(e).__name__}: {e}\n")
                return self.json(500, {"error": "the server could not answer"})

        do_HEAD = do_GET

        def api(self, path, qs):
            if path == "/api/health":
                return world.health()
            if path == "/api/groups":
                return world.groups()
            if path == "/api/graph/schema":
                return world.graph_schema(qs)
            if path == "/api/graph/search":
                return world.graph_search(qs)
            if path == "/api/sources":
                return world.sources(qs)
            if path == "/api/ledger":
                return world.ledger_all()
            if path == "/api/closed":
                return world.closed()
            if path == "/api/waiting":
                return world.waiting()
            if path == "/api/parts":
                return world.parts()
            if path == "/api/agent/queue":
                return world.agent_queue(qs)
            m = re.fullmatch(r"/api/graph/(node|expand|dealings)/(.+)", path)
            if m:
                return {"node": world.graph_node, "expand": world.graph_expand,
                        "dealings": world.graph_dealings}[m.group(1)](m.group(2), qs)
            if path.startswith("/api/graph/export") or path == "/api/views" or path.startswith("/api/views/"):
                return 503, {"error": "saved views and export are not on this server"}
            m = re.fullmatch(r"/api/case/([^/]+)/guesses", path)
            if m:
                return world.guesses(m.group(1), qs.get("cutoff"))
            m = re.fullmatch(r"/api/case/([^/]+)/routes", path)
            if m:
                return world.routes(m.group(1), qs)
            for pat, fn in ((r"/api/case/([^/]+)/relationships", world.relationships),
                            (r"/api/case/([^/]+)/copy", world.copy_status),
                            (r"/api/case/([^/]+)/since", world.since),
                                                        (r"/api/case/([^/]+)/explanations", world.explanations),
                            (r"/api/case/([^/]+)/drawing", world.drawing),
                            (r"/api/case/([^/]+)/outcomes", world.outcomes),
                            (r"/api/case/([^/]+)/letter", world.letter),
                            (r"/api/case/([^/]+)/part", world.part),
                            (r"/api/case/([^/]+)/reviews", world.reviews),
                            (r"/api/group/([^/]+)", world.group),
                            (r"/api/case/([^/]+)", world.case)):
                m = re.fullmatch(pat, path)
                if m:
                    return fn(m.group(1))
            return 404, {"error": "no such route"}

        def static(self, path):
            rel = "index.html" if path in ("/", "") else path.lstrip("/")
            f = (DIST / rel).resolve()
            if not f.is_relative_to(DIST.resolve()) or not f.is_file():
                return self.body(404, b"not found", "text/plain; charset=utf-8")
            ctype = mimetypes.guess_type(f.name)[0] or "application/octet-stream"
            if ctype.startswith("text/") or ctype in ("application/javascript", "application/json"):
                ctype += "; charset=utf-8"
            cache = "public, max-age=31536000, immutable" if rel.startswith("assets/") else "no-cache"
            return self.body(200, f.read_bytes(), ctype, cache)

        def refuse(self):
            self.json(405, {"error": "this server takes GET, and POST for the Cypher box, the case brief, the case copy, its guesses and the officer's decisions only"})

        def do_POST(self):  # noqa: N802
            path = unquote(urlsplit(self.path).path)
            m = re.fullmatch(r"/api/case/([^/]+)/brief", path)
            cm = re.fullmatch(r"/api/case/([^/]+)/(copy|seal|close|verify|guesses|decide|refresh|explanations|pull|match|letter|part|reopen)", path)
            if path != "/api/graph/cypher" and not m and not cm:
                return self.refuse()
            origin = self.headers.get("Origin")
            if origin and urlsplit(origin).hostname not in ("127.0.0.1", "localhost", "::1") \
                    and (urlsplit(origin).hostname or "") not in self.server.allowed_hosts:
                return self.json(403, {"error": "this server answers this machine's pages only"})
            if (self.headers.get("Content-Type") or "").split(";")[0].strip().lower() != "application/json":
                return self.json(415, {"error": "send JSON"})
            try:
                n = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                n = -1
            most = LETTER_BODY if cm and cm.group(2) == "letter" else CYPHER_BODY
            if not 0 < n <= most:
                return self.json(413, {"error": f"the body must be 1 to {most} bytes"})
            try:
                body = json.loads(self.rfile.read(n))
            except ValueError:
                return self.json(400, {"error": "the body is not JSON"})
            if not isinstance(body, dict):
                return self.json(400, {"error": "send a JSON object"})
            if not isinstance(body.get("as"), str) and self.headers.get(Staff.HEADER):
                body["as"] = self.headers.get(Staff.HEADER).strip().lower()
            try:
                gate = cm or m
                if gate and (m or cm.group(2) in ("decide", "match", "close", "letter", "part", "reopen")):
                    refused = world.role_gate(gate.group(1), "brief" if m else cm.group(2), body)
                    if refused:
                        return self.json(*refused)
                if cm and cm.group(2) == "decide":
                    return self.json(*world.decide(cm.group(1), body))
                if cm and cm.group(2) == "close":
                    return self.json(*world.close_case(cm.group(1), body))
                if cm and cm.group(2) == "reopen":
                    return self.json(*world.reopen(cm.group(1), body))
                if cm and cm.group(2) == "verify":
                    return self.json(*world.verify_case(cm.group(1), body))
                if cm and cm.group(2) == "letter":
                    return self.json(*world.letter_step(cm.group(1), body))
                if cm and cm.group(2) == "part":
                    return self.json(*world.part_move(cm.group(1), body))
                if cm and cm.group(2) == "match":
                    return self.json(*world.weigh_match(cm.group(1), body))
                ticket = body.get("ticket") if isinstance(body.get("ticket"), str) \
                    and TICKET.fullmatch(body["ticket"]) else None     # the page's place in the agent's line (4zm)
                if cm and cm.group(2) in ("guesses", "explanations"):
                    fn = world.propose if cm.group(2) == "guesses" else world.explain
                    return self.json(*fn(cm.group(1), ticket=ticket))
                if cm:
                    fn = {"copy": world.copy_open, "seal": world.copy_seal, "refresh": world.refresh,
                          "pull": world.pull_changes}[cm.group(2)]
                    return self.json(*fn(cm.group(1)))
                if m:
                    q = body.get("question")
                    if q is not None and not isinstance(q, str):
                        return self.json(400, {"error": "question must be text"})
                    q = " ".join((q or "").split())
                    if len(q) > QUESTION_MAX:
                        return self.json(400, {"error": f"keep the question under {QUESTION_MAX} characters"})
                    return self.json(*world.brief(m.group(1), q or None, ticket=ticket, again=body.get("again") is True))
                if not isinstance(body.get("query"), str):
                    return self.json(400, {"error": "send {\"query\": \"...\"}"})
                return self.json(*world.cypher(body["query"]))
            except Exception as e:      # noqa: BLE001
                sys.stderr.write(f"error on {path}: {type(e).__name__}: {e}\n")
                return self.json(500, {"error": "the server could not answer"})

        do_PUT = do_PATCH = do_DELETE = refuse

        def log_message(self, fmt, *args):  # the path only, never query strings
            sys.stderr.write("%s %s %s\n" % (self.command, urlsplit(self.path).path, args[1] if len(args) > 1 else ""))

    return Handler


def serve(store, port, quiet=False, office_uri=None, cases_dir=CASES, bind="127.0.0.1", allow_hosts=()):
    world = World(store, office_uri, cases_dir)
    srv = ThreadingHTTPServer((bind, port), handler(world))
    srv.allowed_hosts = frozenset(allow_hosts)
    if quiet:
        srv.RequestHandlerClass.log_message = lambda *a: None
    return srv, world


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--store", default=str(ROOT / "data" / "demo.rl"))
    ap.add_argument("--office", default=None, help="the office store's Bolt address, or 'off' to let the demo file "
                    f"play it (default $TRACELINK_OFFICE or {O.DEFAULT_URI})")
    ap.add_argument("--cases", default=str(CASES), help="the folder for case copies (default cases/)")
    ap.add_argument("--bind", default="127.0.0.1", help="the address to listen on (default 127.0.0.1; 0.0.0.0 in a "
                    "container only)")
    ap.add_argument("--allow-host", action="append", default=[], metavar="NAME",
                    help="also answer requests addressed to NAME (repeatable; or $TRACELINK_ALLOW_HOSTS, comma list)")
    ap.add_argument("--fresh-demo", action="store_true", help="move the cases folder aside to <folder>.old-<time>/ "
                    "and write the demo's starting state again (tracelink/demo_state.py)")
    ap.add_argument("--no-demo-state", action="store_true", help="start with an empty cases folder: no closed or "
                    "changed demo cases")
    a = ap.parse_args(argv)
    if not (DIST / "index.html").is_file():
        sys.exit("web/dist is missing: run `npm run build` in web/ first")
    from tracelink import demo_state as Demo
    cases = pathlib.Path(a.cases)
    if a.fresh_demo:
        moved = Demo.move_aside(cases)
        if moved:
            print(f"Moved {cases} aside to {moved}", flush=True)
    setup = not a.no_demo_state and Demo.is_empty(cases)
    srv, world = serve(a.store, a.port, office_uri=a.office, cases_dir=pathlib.Path(a.cases), bind=a.bind,
                       allow_hosts=allowed_hosts(a.allow_host))
    if setup:
        print("Writing the demo's starting state (once, on an empty cases folder; --no-demo-state skips it) ...",
              flush=True)
        try:
            Demo.run(world)
        except Exception as e:      # noqa: BLE001 - the app still works without the demo state
            print(f"*** The demo setup did not finish ({type(e).__name__}: {e}); the server starts without it. "
                  "Run `python server.py --fresh-demo` to try again.", file=sys.stderr, flush=True)
    print(f"Tracelink on Relate: http://127.0.0.1:{a.port}/ (store {a.store}, {len(world.cases.hits)} hits, "
          f"{len(world.cases.groups)} cases; office store: {world.office['name']})", flush=True)
    if world.office_db is None:
        print(f"\n*** No office server: the demo file is playing the office store ({world.office['note']}).\n"
              "*** Start it with `python -m tracelink.up` (Docker: Neo4j, the load and this server in one go; see the README).\n",
              file=sys.stderr, flush=True)
    import signal

    def stop(*_):                    # `docker stop` sends SIGTERM to PID 1: stop at once, like Ctrl+C
        raise KeyboardInterrupt
    signal.signal(signal.SIGTERM, stop)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
