"""The case's own working copy: one firm's corner of the office store, copied into a Relate file of its own.

When a case opens, its records are copied out of the office store (the Neo4j graph server when it runs, else
data/demo.rl; both are only read) into cases/<ref>.rl. The office store holds the whole economy; the case copy holds
what this case needs, and it is the one place the case is worked (the agent's guesses go here, never into the office
store). Relate allows one writer per file, so the server gives each case copy a worker thread of its own.

What is copied ("two steps out"):
  the firms   - the case firm; every firm on a finding with it (the peers the checks compare it with); every firm it
                shares a director, an address or a bank account with (not a known shared address such as a business
                park), and every firm it paid or was paid by;
  step one    - each of those firms' own records: accounts, returns, customs entries, invoices, ledger lines, and
                the people, parties abroad and addresses on the register with it;
  step two    - what those records name: the payments on its accounts and the account at the other end with its
                holder, the clearing agent and supplier on a customs entry, the parties a return names, the supplier
                on an invoice, and the other firms a person, party abroad or address is on the register of;
  matches    - record linkage (4zu): the Entity over each copied register entry and every MAY_BE_SAME link on one.
                When an entity or a match reaches an entry outside the copy, that far entry, its firm and their
                entities come in too, stamped like a pulled record (pulledFrom, pulledAt, pulledSha256), so no
                match link points at nothing and the officer sees what is on the other side;
  plus the office's settings (GraphMeta: the window and floor the checks use) and a CaseCopy note.
Every link between two copied records comes too. Records are matched on their lasting keys (tax numbers, register
and record ids: the `id` property), never on the store's internal ids.

On close the copy is sealed: the nine checks run on it one last time (the officer's result), the file is closed,
its sha256 taken, and a plain JSON export written beside it (cases/<ref>.json: the load script that rebuilds the same
graph). cases/<ref>.seal.json holds both fingerprints, the checks' version (sha256 of the nine files + the git commit
of checks/), the Relate version, the officer's result, the review ledger's decisions on the case and the date, and a
fingerprint of all of that (`sealSha256`). `python -m tracelink.verify_case` checks a sealed case file again.
A sealed copy is never opened for writing again.

    python -m tracelink.casecopy NV-T-047            # cases/NV-T-047.rl from the office store (or data/demo.rl)
    python -m tracelink.casecopy NV-T-047 --seal     # ... and seal it
    python -m tracelink.casecopy NV-T-047 --pull     # ... copied by Relate's own `relate pull` (needs Neo4j + the CLI)

Two ways to copy (step 4zx). Our code always CHOOSES the records (select()). When the office store is a graph server
with the Query API (Neo4j) and the relate CLI is on PATH, Relate's own `relate pull` COPIES them
(tracelink/casecopy-pull.cypher, the ids as a parameter), and our code then adds only what pull does not carry: the
pulled stamps on far entries, the CaseCopy note and the full-text index 'names'. Otherwise our Bolt code copies them
(extract(): plain reads, any Bolt server or a Relate file). Both give the same graph; tests/test_casecopy_pull.py
holds them to it. The CLI is never required.

    TRACELINK_OFFICE_HTTP      the office store's Query API (default http://127.0.0.1:17474, as in docker-compose.yml)
    TRACELINK_OFFICE_DATABASE  its database (default neo4j)
    TRACELINK_RELATE_PULL=off  never use the CLI; our Bolt code copies
"""

import argparse
import datetime as dt
import hashlib
import json
import os
import pathlib
import re
import shutil
import subprocess
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import relate

from checks import run as checks
from tracelink import dump as D
from tracelink import office as O
from tracelink import guesses as G
from tracelink import letter as L
from tracelink import parts as PT
from tracelink import pull as P
from tracelink import ontology as MODEL
from agent import trace as T

ROOT = pathlib.Path(__file__).resolve().parent.parent
CASES = ROOT / "cases"

REGISTER_TIES = "SHARES_DIRECTOR|SHARES_ADDRESS|SHARES_ACCOUNT"
DERIVED = ["SHARES_DIRECTOR", "SHARES_ADDRESS", "SHARES_ACCOUNT", "SHARES_AGENT"]

# Each query reads only; $ref is the case firm, $firms the firms whose records are copied, $ids record ids.
Q_REGISTER = (f"MATCH (t:Taxpayer {{id: $ref}})-[s:{REGISTER_TIES}]-(o:Taxpayer) "
              "WHERE s.knownShared IS NULL RETURN DISTINCT o.id AS id")
Q_PAID = ("MATCH (t:Taxpayer {id: $ref})-[:HOLDS]->(:BankAccount)<-[:PAID_FROM|PAID_TO]-(:Payment)"
          "-[:PAID_FROM|PAID_TO]->(:BankAccount)<-[:HOLDS]-(o:Taxpayer) WHERE o.id <> $ref RETURN DISTINCT o.id AS id")
Q_STEP1 = ("MATCH (t:Taxpayer)-[r]-(x) WHERE t.id IN $firms AND NOT type(r) IN $derived "
           "RETURN DISTINCT x.id AS id, labels(x) AS labels")
Q_STEP2_RECORDS = ("MATCH (x)-[]-(y) WHERE x.id IN $ids AND "
                   "(x:BankAccount OR x:Declaration OR x:Return OR x:Invoice OR x:LedgerEntry) "
                   "RETURN DISTINCT y.id AS id, labels(y) AS labels")
Q_STEP2_PARTIES = ("MATCH (x)-[:DIRECTS|OWNS|LOCATED_AT]-(o:Taxpayer) WHERE x.id IN $ids AND x.knownShared IS NULL "
                   "RETURN DISTINCT o.id AS id")
Q_FAR_END = ("MATCH (p:Payment)-[:PAID_FROM|PAID_TO]->(a:BankAccount) WHERE p.id IN $ids "
             "OPTIONAL MATCH (h)-[:HOLDS]->(a) RETURN DISTINCT a.id AS a, h.id AS h")
# Record linkage (4zu): the entities over copied entries, their other entries, the entries a match reaches, and the
# firm a far entry belongs to (a director's or owner's firm, an account's holder; a firm is its own).
Q_ENTITIES = "MATCH (e:Entity)-[:RESOLVES]->(x) WHERE x.id IN $ids RETURN DISTINCT e.id AS id"
Q_ENTRIES = "MATCH (e:Entity)-[:RESOLVES]->(x) WHERE e.id IN $ids RETURN DISTINCT x.id AS id"
Q_MATCHED = "MATCH (a)-[:MAY_BE_SAME]-(b) WHERE a.id IN $ids RETURN DISTINCT b.id AS id"
Q_FAR_FIRM = "MATCH (x)-[:DIRECTS|OWNS|HOLDS]-(t:Taxpayer) WHERE x.id IN $ids RETURN DISTINCT t.id AS id"
Q_NODES = "MATCH (n) WHERE n.id IN $ids RETURN labels(n) AS labels, properties(n) AS props"
# The settings that have no id: the checks' window and floor (GraphMeta) and the record-linkage run (LinkageRun: settings,
# cutoff), so a copy knows how its match links were scored.
Q_META = ("MATCH (n) WHERE n:GraphMeta OR n:LinkageRun RETURN labels(n) AS labels, properties(n) AS props "
          "ORDER BY labels(n)[0]")
Q_LINKS = ("MATCH (a)-[r]->(b) WHERE a.id IN $ids AND b.id IN $ids "
           "RETURN a.id AS s, labels(a) AS al, type(r) AS type, properties(r) AS props, b.id AS e, labels(b) AS bl")

RECORDS = {"BankAccount", "Declaration", "Return", "Invoice", "LedgerEntry"}


def rows(db, q, p=None):
    return [dict(r) for r in db.execute(q, p or {})]


def firms_of(db, ref, hits):
    """The firms whose own records are copied: the case firm, its peers on a finding, its register ties, its payees."""
    peers = {m for h in hits if ref in h["members"] for m in h["members"]}
    reg = {r["id"] for r in rows(db, Q_REGISTER, {"ref": ref})}
    paid = {r["id"] for r in rows(db, Q_PAID, {"ref": ref})}
    return sorted({ref} | peers | reg | paid), {"peers": sorted(peers - {ref}), "register": sorted(reg),
                                                 "payments": sorted(paid)}


def matches(db, ids):
    """Record linkage around the selected ids: (entity ids, far ids). Far ids are entries outside the selection that an
    entity or a MAY_BE_SAME link reaches, and their firms; their own entities are among the entity ids. One round:
    a far entry's own matches are not followed further."""
    ids = sorted(ids)
    ents = {r["id"] for r in rows(db, Q_ENTITIES, {"ids": ids})}
    reach = {r["id"] for r in rows(db, Q_ENTRIES, {"ids": sorted(ents)})}
    reach |= {r["id"] for r in rows(db, Q_MATCHED, {"ids": ids})}
    far = reach - set(ids)
    far |= {r["id"] for r in rows(db, Q_FAR_FIRM, {"ids": sorted(far)})} - set(ids)
    far.discard(None)
    ents |= {r["id"] for r in rows(db, Q_ENTITIES, {"ids": sorted(far)})}
    ents.discard(None)
    return sorted(ents), sorted(far)


def select(db, ref, hits, far=False):
    """(ids to copy, the firms whose records came along, why each firm is there). With far=True also the ids that
    record linkage pulled in from outside the two steps (a fourth value)."""
    firms, why = firms_of(db, ref, hits)
    ids = set(firms)
    step1 = rows(db, Q_STEP1, {"firms": firms, "derived": DERIVED})
    ids |= {r["id"] for r in step1}
    records = [r["id"] for r in step1 if RECORDS & set(r["labels"])]
    parties = [r["id"] for r in step1 if not RECORDS & set(r["labels"])]
    step2 = rows(db, Q_STEP2_RECORDS, {"ids": records})
    ids |= {r["id"] for r in step2}
    ids |= {r["id"] for r in rows(db, Q_STEP2_PARTIES, {"ids": parties})}
    payments = [r["id"] for r in step2 if "Payment" in r["labels"]]
    for r in rows(db, Q_FAR_END, {"ids": payments}):
        ids |= {x for x in (r["a"], r["h"]) if x}
    ids.discard(None)
    ents, outside = matches(db, ids)
    ids |= set(ents) | set(outside)
    return (sorted(ids), firms, why, outside) if far else (sorted(ids), firms, why)


def extract(db, ref, hits, source):
    """The case copy as a load script (tracelink/dump.py's format), read from `db` (Relate or Bolt) with plain reads."""
    ids, firms, why, outside = select(db, ref, hits, far=True)
    meta = rows(db, Q_META)
    at = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    nodes = [stamp(n, source, at) if n["props"].get("id") in outside else n
             for n in rows(db, Q_NODES, {"ids": ids})] + meta
    links = rows(db, Q_LINKS, {"ids": ids})
    note = {"case": ref, "source": source, "copiedAt": at, "firms": firms, "matchedIn": outside}
    extra = ["CREATE (:CaseCopy {case: " + checks.literal(ref) + ", source: " + checks.literal(source)
             + ", copiedAt: " + checks.literal(note["copiedAt"]) + ", firms: ["
             + ", ".join(checks.literal(f) for f in firms) + "]})"]
    script = D.build(nodes, links, names=True, extra=extra)
    return script, {**note, "why": why, "records": len(nodes) - len(meta), "links": len(links)}


PULL_QUERY = pathlib.Path(__file__).resolve().parent / "casecopy-pull.cypher"
PULLED_WITH = "relate pull"


def relate_cli():
    """The relate CLI's path when the pull path may be used, else None (not on PATH, or TRACELINK_RELATE_PULL=off)."""
    if os.environ.get("TRACELINK_RELATE_PULL", "").lower() in ("off", "no", "0", "false"):
        return None
    return shutil.which(os.environ.get("TRACELINK_RELATE", "relate"))


def pull_env():
    """What `relate pull --from` reads: the office store's Query API address, user, password and database."""
    _, user, password = O.settings()
    return {"NEO4J_URI": os.environ.get("TRACELINK_OFFICE_HTTP", "http://127.0.0.1:17474"),
            "NEO4J_USERNAME": user, "NEO4J_PASSWORD": password,
            "NEO4J_DATABASE": os.environ.get("TRACELINK_OFFICE_DATABASE", "neo4j")}


def plan(db, ref, hits, source):
    """What `relate pull` is to copy, chosen with the same reads as extract(): {"ids", "stamps", "info"}. `stamps` are
    the pulled stamps of the far entries record linkage reached, taken from the office's own values."""
    ids, firms, why, outside = select(db, ref, hits, far=True)
    at = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    stamps = [{"id": n["props"]["id"], **{k: stamp(n, source, at)["props"][k] for k in PULL_STAMPS}}
              for n in rows(db, Q_NODES, {"ids": outside})]
    info = {"case": ref, "source": source, "copiedAt": at, "firms": firms, "matchedIn": outside, "why": why,
            "copiedWith": PULLED_WITH}
    return {"ids": ids, "stamps": stamps, "info": info}


def relate_pull(cli, ids, path, timeout=300):
    """Run `relate pull` from the office store into a new Relate file at `path`. The password goes in an env file
    (mode 600) in a private temporary folder, removed afterwards. Raises RuntimeError with Relate's own message."""
    with tempfile.TemporaryDirectory(prefix="tracelink-pull-") as tmp:
        env = pathlib.Path(tmp) / "office.env"
        fd = os.open(env, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w") as f:
            f.write("".join(f"{k}={v}\n" for k, v in pull_env().items()))
        cmd = [cli, "pull", "--from", str(env), "--query", str(PULL_QUERY),
               "--param", "ids=" + json.dumps(sorted(ids)), "--database", str(path)]
        try:
            p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        except (OSError, subprocess.SubprocessError) as e:
            raise RuntimeError(f"relate pull did not run: {e}") from None
    if p.returncode != 0:
        last = (p.stderr.strip() or p.stdout.strip() or f"exit {p.returncode}").splitlines()[-1]
        raise RuntimeError(f"relate pull failed: {last[:300]}")
    return p.stdout.strip()


def finish_pull(db, plan_):
    """What our copy adds and `relate pull` does not carry: the pulled stamps on far entries, the CaseCopy note and the
    full-text index 'names' (pull skips full-text indexes)."""
    info = plan_["info"]
    if plan_["stamps"]:
        db.execute("UNWIND $rows AS row MATCH (n {id: row.id}) "
                   "SET n.pulledFrom = row.pulledFrom, n.pulledAt = row.pulledAt, n.pulledSha256 = row.pulledSha256",
                   {"rows": plan_["stamps"]})
    db.execute("CREATE (:CaseCopy {case: $case, source: $source, copiedAt: $at, firms: $firms})",
               {"case": info["case"], "source": info["source"], "at": info["copiedAt"], "firms": info["firms"]})
    db.execute(D.NAME_INDEX)
    db.flush()


def stamp(node, source, at):
    """A record copied in from outside the two steps, marked as pulled (as tracelink/pull.py marks one)."""
    p = dict(node["props"])
    return {"labels": node["labels"], "props": {**p, "pulledFrom": source, "pulledAt": at,
                                                "pulledSha256": P.fingerprint(p)}}


def load(db, script):
    """Run a load script into an empty Relate graph (a file or the browser's in-memory one)."""
    for b in script["batches"]:
        db.execute(b["cypher"], {"rows": b["rows"]} if b["rows"] is not None else None)


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def checks_version(folder=checks.HERE):
    """{sha256, commit}: a fingerprint of the nine check files' text (name + content, in order) and, when the repo is
    a git checkout, the last commit that changed checks/ (None otherwise, or when the files differ from it)."""
    import subprocess
    folder = pathlib.Path(folder)
    commit = None
    try:
        out = subprocess.run(["git", "-C", str(ROOT), "log", "-1", "--format=%H", "--", str(folder)],
                             capture_output=True, text=True, timeout=10)
        dirty = subprocess.run(["git", "-C", str(ROOT), "status", "--porcelain", "--", str(folder)],
                               capture_output=True, text=True, timeout=10)
        if out.returncode == 0 and out.stdout.strip() and not any(
                ln.endswith(".cypher") for ln in dirty.stdout.splitlines()):
            commit = out.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        pass
    return {"sha256": checks_sha256(folder), "commit": commit}


def checks_sha256(folder):
    h = hashlib.sha256()
    for iid in checks.IDS:
        h.update(f"{iid}.cypher\n".encode())
        h.update((pathlib.Path(folder) / f"{iid}.cypher").read_bytes())
    return h.hexdigest()


def seal_sha256(seal):
    """The seal's own fingerprint: sha256 of every other field, as sorted compact JSON."""
    body = {k: v for k, v in seal.items() if k != "sealSha256"}
    return hashlib.sha256(json.dumps(body, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def case_hits(hits, ref):
    return [h for h in hits if ref in h["members"]]


# ---------- a second review (step ro2) ----------
# A sealed case is never written again. When its re-check says the decision no longer holds, the officer can open a
# second review: a new case copy of the same firm, made from the office store as it is now (amendments included),
# under its own file name. Review 1 is cases/<ref>.rl; review n (n >= 2) is cases/<ref>.r<n>.rl with its .json,
# .seal.json and .info.json beside it, and cases/<ref>.r<n>.reopen.json saying which sealed review it follows and why.
# The case's current review is the highest n with a .reopen.json.

STEM = re.compile(r"^(?P<ref>.+?)(?:\.r(?P<n>[2-9]|[1-9]\d+))?$")


def stem(ref, review=1):
    """The file name stem of a case's review: <ref> for the first, <ref>.r<n> after."""
    return ref if review <= 1 else f"{ref}.r{review}"


def split_stem(name):
    """(ref, review) from a file name stem: "NV-T-048.r2" -> ("NV-T-048", 2)."""
    m = STEM.match(name)
    return m["ref"], int(m["n"] or 1)


def this_review(entries, ref):
    """The ledger lines on case `ref` that belong to its current review: those after its last "reopen" line, that line
    included (all of them while the case has had one review)."""
    mine = [e for e in entries if e.get("case") == ref]
    last = max((i for i, e in enumerate(mine) if e.get("decision") == "reopen"), default=0)
    return mine[last:]


def current_review(folder, ref):
    """The case's current review number: 1, or the highest n with cases/<ref>.r<n>.reopen.json."""
    n = 1
    while (pathlib.Path(folder) / f"{stem(ref, n + 1)}.reopen.json").is_file():
        n += 1
    return n


class CaseCopy:
    """One case's Relate file. The caller keeps every call on one thread (the server: the case's own worker)."""

    def __init__(self, ref, folder=CASES, review=1):
        self.ref, self.folder, self.review = ref, pathlib.Path(folder), review
        self.stem = stem(ref, review)
        self.path = self.folder / f"{self.stem}.rl"
        self.export = self.folder / f"{self.stem}.json"
        self.seal_path = self.folder / f"{self.stem}.seal.json"
        self.info_path = self.folder / f"{self.stem}.info.json"
        self.reopen_path = self.folder / f"{self.stem}.reopen.json"     # review 2 on: the review it follows (ro2)
        self.db = None

    def reopened(self):
        """For a second (or later) review: {review, after: {review, file, seal, sealSha256, ...}, why, ...}; else None."""
        return json.loads(self.reopen_path.read_text()) if self.review > 1 and self.reopen_path.is_file() else None

    @property
    def sealed(self):
        return self.seal_path.is_file()

    def exists(self):
        return self.path.is_file()

    def make(self, source_db, source_name, hits):
        """Copy the case out of the source store into a new file (an older unsealed copy is replaced)."""
        t0 = time.perf_counter()
        script, info = extract(source_db, self.ref, hits, source_name)
        info["readMs"] = round((time.perf_counter() - t0) * 1000)
        return self.write(script, info)

    def write(self, script, info):
        """Write an extracted copy (extract()) into a new file on this thread, which then owns its connection."""
        if self.sealed:
            raise ValueError("this case copy is sealed")
        self.close()
        self.folder.mkdir(parents=True, exist_ok=True)
        for p in (self.path, self.export):
            p.unlink(missing_ok=True)
        t1 = time.perf_counter()
        self.db = relate.connect(str(self.path))
        load(self.db, script)
        self.db.flush()
        info = {**info, **self.store_model(), "writeMs": round((time.perf_counter() - t1) * 1000)}
        self.info_path.write_text(json.dumps(info, indent=1))
        return info

    def write_pulled(self, plan_, cli):
        """Make the copy with `relate pull` (plan(): the chosen ids), on this thread, which then owns the file."""
        if self.sealed:
            raise ValueError("this case copy is sealed")
        self.close()
        self.folder.mkdir(parents=True, exist_ok=True)
        for p in (self.path, self.export):
            p.unlink(missing_ok=True)
        t1 = time.perf_counter()
        try:
            said = relate_pull(cli, plan_["ids"], self.path)
        except RuntimeError:
            self.path.unlink(missing_ok=True)
            raise
        try:
            self.db = relate.connect(str(self.path))
            n = rows(self.db, "MATCH (n) WHERE n.id IS NOT NULL AND NOT n:GraphMeta AND NOT n:LinkageRun "
                              "RETURN count(n) AS n")[0]["n"]
            m = O.totals(self.db)["relationships"]
            finish_pull(self.db, plan_)
            model = self.store_model()
        except Exception as e:          # the pulled file is not usable: drop it, and the Bolt copy is made instead
            self.close()
            self.path.unlink(missing_ok=True)
            raise RuntimeError(f"relate pull failed: the pulled file could not be finished ({e})") from None
        info = {**plan_["info"], **model, "records": n, "links": m, "pulled": said.splitlines()[-1] if said else "",
                "writeMs": round((time.perf_counter() - t1) * 1000)}
        self.info_path.write_text(json.dumps(info, indent=1))
        return info

    def store_model(self):
        """Store Tracelink's model in the file with Relate's db.ontology and apply it (tracelink/ontology.py), so Relate
        refuses a later write that breaks a type. On this thread: the connection is closed around it and reopened.
        Returns what the info file keeps: the model version, or why the file's records did not fit."""
        self.close()
        try:
            row = MODEL.apply(self.path)
            out = {"model": MODEL.written()["version"], "modelRules": row.get("constraintsCreated")}
        except (RuntimeError, OSError, subprocess.SubprocessError, ValueError) as e:
            out = {"model": None, "modelProblem": str(e)[:400]}
        self.db = relate.connect(str(self.path))
        return out

    def note(self, **extra):
        """Add to the copy's info file (e.g. the checks' result)."""
        info = {**(self.info() or {}), **extra}
        self.info_path.write_text(json.dumps(info, indent=1))
        return info

    def open(self):
        """The copy's connection (writable unless sealed). Opens the file if a past run made it."""
        if self.db is None:
            if not self.exists():
                raise FileNotFoundError(self.path)
            self.db = relate.connect(str(self.path), read_only=self.sealed)
        return self.db

    def info(self):
        return json.loads(self.info_path.read_text()) if self.info_path.is_file() else None

    def check(self, source_hits):
        """The nine checks on the copy: its findings for this firm, and whether they equal the office store's."""
        mine = case_hits(checks.run(self.open()), self.ref)
        return {"findings": len(mine), "same": O.same_hits(mine, case_hits(source_hits, self.ref)),
                "checks": sorted({h["check"] for h in mine}, key=lambda i: int(i[1:]))}

    def counts(self):
        return O.totals(self.open())

    def seal(self, decisions=(), outcome=None, letter=None, parts=None):
        """Close the file, fingerprint it and write the plain JSON export beside it. Returns the seal.
        `decisions`: the review ledger's lines; those on this case go into the seal. `outcome`: how the officer closed
        the case (review.close_entry, step 4zv), kept in the seal so its fingerprint covers it. `letter`: the information
        request as signed off and sent (tracelink/letter.py seal_part), also inside the fingerprint. `parts`: the part the
        case opened in, who prepared it with their line and who decided it (tracelink/parts.py seal_part, step pd1)."""
        if self.sealed:
            return json.loads(self.seal_path.read_text())
        db = self.open()
        result = case_hits(checks.run(db), self.ref)
        script = D.dump(db)
        n = O.totals(db)
        self.close()
        try:        # the model the file carries (Relate's db.ontology), read back from the file itself
            doc = MODEL.stored(self.path)
        except (RuntimeError, OSError, subprocess.SubprocessError, ValueError):
            doc = None
        text = json.dumps(script, separators=(",", ":"), sort_keys=True)
        self.export.write_text(text)
        seal = {"case": self.ref, "file": self.path.name, "sha256": sha256(self.path),
                "export": self.export.name, "exportSha256": hashlib.sha256(text.encode()).hexdigest(),
                "nodes": n["nodes"], "relationships": n["relationships"],
                "checks": checks_version(), "relate": relate.__version__,
                "model": doc["version"] if doc else None,
                "result": [{k: h[k] for k in ("check", "title", "members", "value", "why", "refs")} for h in result],
                "decisions": [e for e in this_review(decisions, self.ref) if e.get("decision") != "close"],
                **({"outcome": outcome} if outcome else {}),
                **({"letter": letter} if letter else {}),
                **({"parts": parts} if parts else {}),
                **({"review": self.review, "follows": (self.reopened() or {}).get("after")} if self.review > 1 else {}),
                "sealedAt": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}
        seal["sealSha256"] = seal_sha256(seal)
        self.seal_path.write_text(json.dumps(seal, indent=1))
        return seal

    def seal_info(self):
        return json.loads(self.seal_path.read_text()) if self.sealed else None

    def close(self):
        if self.db is not None:
            try:
                self.db.close()
            finally:
                self.db = None



class Desk:
    """The server's case copies: one worker thread per case copy (Relate allows one writer per file).

    `read(fn)` runs fn(source_db, source_name) where the office store is read: the server's own worker thread for
    data/demo.rl, or a fresh Bolt connection to the office graph server. `hits` are the office store's findings.
    `cli()` gives the relate CLI's path when a case may be copied with `relate pull` (the office store is a graph server
    and the CLI is there), else None; a failed pull falls back to our Bolt copy, with the reason in the copy's info.
    `amended(keys)` gives the office's amendments that supersede any of `keys` (review/amended.cypher on wherever the
    later batch is kept); none by default."""

    def __init__(self, folder, read, hits, cli=None, amended=None, opened=None):
        self.folder, self.read, self.hits, self.cli = pathlib.Path(folder), read, hits, cli or (lambda: None)
        self.opened = opened     # opened(ref) once a new copy is made (the server gives it its part, step pd1)
        self._settling = {}      # ref -> Event while a new copy is given its part: readers wait for it
        self.amended = amended or (lambda keys: [])
        self.lock = threading.Lock()
        self.desks = {}      # ref -> (pool, CaseCopy, lock)

    def _desk(self, ref):
        with self.lock:
            if ref not in self.desks:
                pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix=f"case-{ref}")
                self.desks[ref] = (pool, CaseCopy(ref, self.folder, current_review(self.folder, ref)),
                                   threading.Lock())
            return self.desks[ref]

    def review(self, ref):
        """The case's current review number (1, or 2 and on after a reopen, step ro2)."""
        return self._desk(ref)[1].review

    def stem(self, ref):
        """The file name stem of the case's current review (cases/<stem>.rl)."""
        return self._desk(ref)[1].stem

    def summary(self):
        """How many case files exist and how many are sealed (for the header line)."""
        total = sealed = 0
        for f in sorted(self.folder.glob("*.info.json")):
            name = f.name[: -len(".info.json")]
            if (self.folder / f"{name}.rl").is_file():
                total += 1
                if (self.folder / f"{name}.seal.json").is_file():
                    sealed += 1
        return {"total": total, "sealed": sealed}

    def open_copies(self):
        """The refs of the cases whose current review's copy is not sealed (sh1 part 7: only these are compared with
        the office for the worklist's "New records since the copy")."""
        out = []
        for f in sorted(self.folder.glob("*.info.json")):
            name = f.name[: -len(".info.json")]
            ref, n = split_stem(name)
            if n != current_review(self.folder, ref):
                continue
            if (self.folder / f"{name}.rl").is_file() and not (self.folder / f"{name}.seal.json").is_file():
                out.append(ref)
        return out

    def shown(self, ref):
        """The file's path as the page shows it: from the repo root when it is inside it."""
        p = (self.folder / f"{self.stem(ref)}.rl").resolve()
        return str(p.relative_to(ROOT)) if p.is_relative_to(ROOT) else str(p)

    def status(self, ref):
        """What the case page shows: no copy yet, an open copy (its size, source, checks), or a sealed one. A second
        review (ro2) also says which review it is and the sealed review it follows."""
        pool, cc, _ = self._desk(ref)
        info = cc.info() if cc.exists() else None
        if info is None:
            return {"ref": ref, "state": "none", "file": self.shown(ref)}
        out = {"ref": ref, "state": "sealed" if cc.sealed else "open", "file": self.shown(ref),
               **{k: info.get(k) for k in ("source", "copiedAt", "firms", "why", "records", "links", "readMs",
                                           "writeMs", "check", "matchedIn", "copiedWith", "pullFailed",
                                           "model", "modelProblem", "madeBy")}}
        if cc.review > 1:
            out["review"], out["reopened"] = cc.review, cc.reopened()
        if cc.sealed:
            out["seal"] = cc.seal_info()
        return out

    def earlier(self, ref):
        """The case's earlier, sealed reviews, oldest first: [{review, file, seal}] (ro2: read only)."""
        out = []
        for n in range(1, self.review(ref)):
            cc = CaseCopy(ref, self.folder, n)
            if cc.sealed:
                out.append({"review": n, "file": cc.path.name, "seal": cc.seal_info()})
        return out

    def reopen(self, ref, why):
        """Open the next review of a sealed case (step ro2): a new copy of the case made from the office store as it
        is now, with the office's amendments to its records applied, under its own file name. The sealed review's
        files are never written again. `why`: what the .reopen.json keeps besides the link (who, when, the re-check
        line). Returns the new copy's status; None if there is no copy; ValueError if the current review is open."""
        pool, cc, busy = self._desk(ref)
        with busy:
            if not cc.exists() or cc.info() is None:
                return None
            if not cc.sealed:
                raise ValueError("this case is open; only a closed and sealed case can get a second review")
            first = cc.seal_info()
            new = CaseCopy(ref, self.folder, cc.review + 1)
            link = {"case": ref, "review": new.review,
                    "after": {"review": cc.review, "file": cc.path.name, "seal": cc.seal_path.name,
                              "sealSha256": first.get("sealSha256"), "sealedAt": first.get("sealedAt"),
                              "outcome": first.get("outcome")}, **why}
            if self.opened:
                self._settling[ref] = threading.Event()
            pool.submit(cc.close).result()
            new.reopen_path.write_text(json.dumps(link, indent=1))
            with self.lock:
                self.desks[ref] = (pool, new, busy)
            try:
                self._make(ref, pool, new)
                keys = pool.submit(lambda: copy_keys(new.open())).result()
                amds = self.amended(sorted(keys)) if keys else []
                if amds:
                    src = (new.info() or {}).get("source") or "office store"
                    pool.submit(lambda: apply_amendments(new.open(), amds, src)).result()

                def follows(db):
                    db.execute("MATCH (c:CaseCopy) SET c.review = $n, c.follows = $sha",
                               {"n": new.review, "sha": first.get("sealSha256")})
                    db.flush()
                pool.submit(lambda: follows(new.open())).result()
                chk = pool.submit(new.check, self.hits).result()
                pool.submit(new.note, check=chk, review=new.review,
                            amendmentsApplied=[a["id"] for a in amds]).result()
            except BaseException:
                pool.submit(new.close).result()
                for p in (new.path, new.export, new.info_path, new.reopen_path):
                    p.unlink(missing_ok=True)
                with self.lock:
                    self.desks[ref] = (pool, cc, busy)
                ev = self._settling.pop(ref, None)
                if ev:
                    ev.set()
                raise
        if self.opened:
            try:
                self.opened(ref)
            finally:
                self._settling.pop(ref).set()
        return self.status(ref)

    def open(self, ref):
        """Make the copy if there is none (a copy kept from an earlier run is opened as it is)."""
        pool, cc, busy = self._desk(ref)
        with busy:
            if cc.exists() and cc.info() is not None:
                made = False
            else:
                if self.opened:     # before the copy exists, so no reader can see the copy without its part
                    self._settling[ref] = threading.Event()
                try:
                    self._make(ref, pool, cc)
                    chk = pool.submit(cc.check, self.hits).result()
                    pool.submit(cc.note, check=chk).result()
                except BaseException:
                    ev = self._settling.pop(ref, None)
                    if ev:
                        ev.set()
                    raise
                made = True
        if not made:
            self.settled(ref)
            return self.status(ref)
        if self.opened:
            try:
                self.opened(ref)
            finally:
                self._settling.pop(ref).set()
        return self.status(ref)

    def settled(self, ref, timeout=120):
        """Wait while a copy made by another request is still being given its part (a page asks for the copy and
        its part at once; without this the second answer could say the case has no part)."""
        ev = self._settling.get(ref)
        if ev is not None:
            ev.wait(timeout)

    def note(self, ref, **extra):
        """Add to an existing copy's note (e.g. the demo setup's `madeBy`), on the case's thread and under its lock."""
        pool, cc, busy = self._desk(ref)
        with busy:
            if not cc.exists() or cc.info() is None:
                return None
            return pool.submit(cc.note, **extra).result()

    def _make(self, ref, pool, cc):
        """Copy the case out of the office store: with `relate pull` when it may be used, else our Bolt code."""
        cli, failed = self.cli(), None
        if cli:
            def choose(db, name):
                t0 = time.perf_counter()
                return name, {**plan(db, ref, self.hits, name), "readMs": round((time.perf_counter() - t0) * 1000)}
            name, chosen = self.read(choose)
            if name != "demo file":
                chosen["info"]["readMs"] = chosen.pop("readMs")
                try:
                    return pool.submit(cc.write_pulled, chosen, cli).result()
                except RuntimeError as e:
                    failed = str(e)
        script, info = self.read(lambda db, name: _timed_extract(db, ref, self.hits, name))
        if failed:
            info["pullFailed"] = failed
        return pool.submit(cc.write, script, info).result()

    def seal(self, ref, decisions=()):
        pool, cc, busy = self._desk(ref)
        with busy:
            if not cc.exists() or cc.info() is None:
                return None
            pool.submit(cc.seal, list(decisions)).result()
        return self.status(ref)

    def close_case(self, ref, mark, outcome, decisions=()):
        """Close the case (step 4zv): mark(db) writes the outcome on the copy, then the copy is sealed with the outcome
        in the seal, on the case's own thread and under its lock. None if there is no copy; ValueError if sealed."""
        pool, cc, busy = self._desk(ref)
        with busy:
            if not cc.exists() or cc.info() is None:
                return None
            if cc.sealed:
                raise ValueError("this case is already closed and sealed")
            pool.submit(lambda: mark(cc.open())).result()
            letter = L.seal_part(pool.submit(lambda: L.read(cc.open())).result())
            parts = PT.seal_part(pool.submit(lambda: PT.read(cc.open())).result(), outcome.get("officer"),
                                  outcome.get("outcome"))
            pool.submit(cc.seal, list(decisions), outcome, letter, parts).result()
        return self.status(ref)

    def refresh(self, ref):
        """"Get changes": make the copy again from the office store as it is now, keeping its guesses and their
        decisions. None if there is no copy; ValueError if it is sealed."""
        pool, cc, busy = self._desk(ref)
        # What differs from the office before the copy is made again: judgments resting on it need a new look (pd1).
        since = self.changes(ref) if cc.exists() and cc.info() is not None and not cc.sealed else None
        with busy:
            if not cc.exists() or cc.info() is None:
                return None
            if cc.sealed:
                raise ValueError("this case copy is sealed")
            kept = pool.submit(lambda: [dict(r["g"]) for r in cc.open().execute(
                "MATCH (g:Guess) RETURN properties(g) AS g")]).result()
            settings = pool.submit(lambda: [dict(r["s"]) for r in cc.open().execute(
                "MATCH (s:Setting) RETURN properties(s) AS s")]).result()     # Ask's peer prices (4zp)
            runs = pool.submit(lambda: T.read_runs(cc.open())).result()    # Brief me runs (4zo) come back too
            pulled = pool.submit(lambda: P.pulled_ids(cc.open())).result()  # and the records they pulled in (4zr)
            letter = pool.submit(lambda: L.read(cc.open())).result()        # the letter as signed or sent (4zv)
            part = pool.submit(lambda: PT.read(cc.open())).result()         # the case's part and its moves (pd1)
            amds = pool.submit(lambda: kept_amendments(cc.open())).result()  # and the amendments pulled in (sh1)
            self._make(ref, pool, cc)
            if pulled:      # read again from the office store as it is now, before the runs' READ links are made
                self.pull(ref, pulled)
            if amds:
                src = (cc.info() or {}).get("source") or "office store"
                pool.submit(lambda: apply_amendments(cc.open(), amds, src)).result()

            def put_back():
                db = cc.open()
                for g in kept:
                    db.execute("CREATE (x:Guess) SET x = $g", {"g": g})
                for x in settings:
                    db.execute("CREATE (s:Setting) SET s = $s", {"s": x})
                for r in runs:
                    T.write_run(db, T.R.load(r["procedure"]), r, case=r.get("case"))
                db.flush()
            pool.submit(put_back).result()
            if letter["state"] != "draft":
                pool.submit(lambda: L.write(cc.open(), letter)).result()
            if part["part"] is not None:
                if since:
                    part = PT.mark_new_look(part, [{**g, "refs": list(g.get("refs") or [])} for g in kept],
                                            changed_keys(since))
                pool.submit(lambda: PT.write(cc.open(), part)).result()
            chk = pool.submit(cc.check, self.hits).result()
            pool.submit(cc.note, check=chk).result()
        return self.status(ref)

    def setting(self, ref, key, value=None):
        """A value worked out once on the office store and kept in the case copy, like the checks' window and floor
        (Ask's peer price, step 4zp). With value None: the kept value, or None. Else keep it (unless one is kept
        already: a setting is never recomputed on the copy) and return the kept value."""
        pool, cc, _ = self._desk(ref)
        sid = f"setting:{key}"

        def go(db):
            got = [dict(r["s"]) for r in db.execute("MATCH (s:Setting {id: $id}) RETURN properties(s) AS s", {"id": sid})]
            if got or value is None:
                return json.loads(got[0]["value"]) if got else None
            db.execute("CREATE (s:Setting {id: $id, key: $key, value: $value, at: $at, source: 'office store'})",
                       {"id": sid, "key": key, "value": json.dumps(value, default=str),
                        "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())})
            db.flush()
            return value
        if cc.sealed and value is not None:
            return value
        return pool.submit(lambda: go(cc.open())).result()

    def present(self, ref, ids):
        """The ids among these that are in the case copy (as a node or a register row)."""
        return self.run(ref, lambda db: P.present(db, ids))

    def pull(self, ref, ids):
        """Copy the records among `ids` that are not in the case copy into it from the office store (step 4zr):
        {"pulled": ids now in the copy that were not, "notFound": ids the office store does not hold either,
         "from": the office store, "nodes": nodes written, "links": links written}. A sealed copy takes nothing."""
        pool, cc, _ = self._desk(ref)
        if cc.sealed:
            raise ValueError("this case copy is sealed")
        ids = [str(i) for i in dict.fromkeys(ids) if i]
        missing = [i for i in ids if i not in self.present(ref, ids)]
        if not missing:
            return {"pulled": [], "notFound": [], "from": None, "nodes": 0, "links": 0}
        nodes, links, found, name = self.read(lambda db, name: (*P.gather(db, missing), name))
        n, m = pool.submit(lambda: P.write(cc.open(), nodes, links, name)).result()
        return {"pulled": [i for i in missing if i in found], "notFound": [i for i in missing if i not in found],
                "from": name, "nodes": n, "links": m}

    def changes(self, ref):
        """Records added or changed in the office store since the copy was made (step 4zu, 3c): {"new", "changed",
        "count", "from", "sealed"}, or None if there is no copy. Reads only."""
        pool, cc, busy = self._desk(ref)
        if not cc.exists() or cc.info() is None:
            return None
        kept = self.run(ref, kept_amendments)
        if kept:    # the copy holds amendments the office store keeps apart: compare with the office as amended
            ids, now, name = self.read(lambda db, name: _amended_view(db, select(db, ref, self.hits)[0], kept, name))
        else:
            ids, now, name = self.read(lambda db, name: (lambda ids: (ids, view(db, ids), name))(
                select(db, ref, self.hits)[0]))
        mine = self.run(ref, lambda db: view(db, ids))
        new = sorted(i for i in now if i not in mine)
        changed = sorted(i for i in now if i in mine and now[i] != mine[i])
        out = {"new": new, "changed": changed, "from": name, "sealed": cc.sealed}
        try:
            out["amendments"] = [plain_amendment(a) for a in self.waiting(ref)]
        except Exception as e:      # noqa: BLE001 - the later batch could not be read: say so, count the rest
            out["amendments"], out["amendmentsError"] = [], str(e)[:300]
        out["count"] = len(new) + len(changed) + len(out["amendments"])
        return out

    def waiting(self, ref, keys=None):
        """The office's amendments that supersede a record in the case copy and are not pulled in yet (sh1 part 4),
        in date order. With `keys`, only those superseding one of them."""
        have, kept = self.run(ref, lambda db: (copy_keys(db), {a["id"] for a in kept_amendments(db)}))
        if keys is not None:
            have &= set(keys)
        if not have:
            return []
        return [a for a in self.amended(sorted(have)) if a["id"] not in kept]

    def amended_refs(self, ref, refs):
        """For a decision citing `refs` (sh1 part 4): {"waiting": [amendments not pulled in that supersede one of them],
        "pulled": {the superseded keys among refs whose amendment the copy holds}}."""
        kept = self.run(ref, kept_amendments)
        pulled = {a["supersedes"] for a in kept} & set(refs)
        return {"waiting": self.waiting(ref, set(refs) - pulled), "pulled": pulled}

    def pull_changes(self, ref):
        """"Pull them in": the records new in the office since the copy come in (with what P.gather brings), and the
        changed ones are written over as the office holds them now; each is stamped as pulled. ValueError if sealed.
        Amendments that supersede a record in the copy are applied to it (apply_amendments), and the nine checks on
        the copy run before and after them (sh1 part 4).
        Returns {"pulled": ids, "updated": ids, "from": name, "left": records still differing after the pull,
                 "amended": amendment ids applied, "amendments": [them, plain], "same": the checks on the copy find
                 the same as before the amendments, "line": what they find now in words, "check": the copy's check}."""
        pool, cc, busy = self._desk(ref)
        if cc.sealed:
            raise ValueError("this case copy is sealed")
        ch = self.changes(ref)
        if ch is None:
            return None
        if ch.get("amendmentsError"):
            raise RuntimeError(f"the office's amendments could not be read: {ch['amendmentsError']}")
        amds = self.waiting(ref) if ch["amendments"] else []
        with busy:
            got = self.pull(ref, ch["new"]) if ch["new"] else {"pulled": []}
            if ch["changed"]:
                nodes, links, name = self.read(lambda db, name: (rows(db, Q_NODES, {"ids": ch["changed"]}),
                                                                 rows(db, Q_LINKS, {"ids": select(db, ref, self.hits)[0]}),
                                                                 name))
                pool.submit(lambda: _overwrite(cc.open(), nodes, links, ch["changed"], name)).result()
            out = {"amended": [], "amendments": [], "same": True, "line": None}
            if amds:
                def go():
                    db = cc.open()
                    before = case_hits(checks.run(db), ref)
                    done = apply_amendments(db, amds, ch["from"])
                    after = case_hits(checks.run(db), ref)
                    names = {r["id"]: r["label"] for r in rows(db, "MATCH (t:Taxpayer) RETURN t.id AS id, "
                                                                   "t.label AS label")}
                    used = [a for a in amds if a["id"] in done]
                    same, line = amendment_line(before, after, used, names, ref)
                    return {"amended": done, "amendments": [plain_amendment(a) for a in used], "same": same,
                            "line": line}
                out = pool.submit(go).result()
                chk = pool.submit(cc.check, self.hits).result()
                pool.submit(cc.note, check=chk).result()
        if got.get("nodes"):
            pool.submit(cc.note, records=(cc.info() or {}).get("records", 0) + got["nodes"]).result()
        keys = set(ch["changed"]) | {a["supersedes"] for a in amds if a["id"] in out["amended"]}
        if keys:        # judgments made before the pull that rest on a changed record need a new look (pd1, §6)
            def mark():
                db = cc.open()
                cur = PT.read(db)
                if cur["part"] is not None:
                    PT.write(db, PT.mark_new_look(cur, G.listing(db), keys))
            with busy:
                pool.submit(mark).result()
        left = self.changes(ref)
        return {"pulled": got["pulled"], "updated": ch["changed"], "from": ch["from"], "left": left["count"], **out,
                "check": (cc.info() or {}).get("check")}

    def fingerprint(self, ref):
        """sha256 of the copy's records and links as a brief sees them (agent/fingerprint.cypher), or None when there
        is no copy. Brief me shows its kept brief again while this is unchanged (step 4zm)."""
        pool, cc, _ = self._desk(ref)
        if not cc.exists() or cc.info() is None:
            return None
        return self.run(ref, fingerprint)

    def letter(self, ref, step=None):
        """The information request on the case (step 4zv): its state, or with `step(state) -> new state` one step on
        it, written on the copy under the case's lock. None if there is no copy; ValueError if the copy is sealed."""
        pool, cc, busy = self._desk(ref)
        with busy:
            if not cc.exists() or cc.info() is None:
                return None
            if cc.sealed:
                if step is not None:
                    raise ValueError("this case is closed and sealed; its letter cannot change")
                return {**L.state({}), **(cc.seal_info().get("letter") or {}), "sealed": True}
            cur = pool.submit(lambda: L.read(cc.open())).result()
            if step is None:
                return cur
            new = step(cur)
            pool.submit(lambda: L.write(cc.open(), new)).result()
            return new

    def part(self, ref, step=None):
        """The case's part (step pd1): its state, or with `step(state) -> (new state, result)` one move, written on the
        copy under the case's lock; returns (new state, result). None if there is no copy; Refused if it is sealed."""
        pool, cc, busy = self._desk(ref)
        with busy:
            if not cc.exists() or cc.info() is None:
                return None
            cur = pool.submit(lambda: PT.read(cc.open())).result()
            if step is None:
                return cur
            if cc.sealed:
                raise PT.Refused("this case is closed and sealed; its part cannot change")
            new, out = step(cur)
            pool.submit(lambda: PT.write(cc.open(), new)).result()
            return new, out

    def run(self, ref, fn, timeout=None):
        """fn(connection) on the case copy's own thread (for the agent's tools, step 4zd). With a timeout in seconds,
        concurrent.futures.TimeoutError when the copy does not answer in time (the work still runs to its end)."""
        pool, cc, _ = self._desk(ref)
        return pool.submit(lambda: fn(cc.open())).result(timeout=timeout)

    def close(self):
        with self.lock:
            for pool, cc, _ in self.desks.values():
                pool.submit(cc.close).result()
                pool.shutdown()
            self.desks.clear()


def changed_keys(ch):
    """The record keys `changes()` says differ from the office: changed records and those an amendment supersedes
    (new records are not a change to anything judged)."""
    return set(ch.get("changed") or []) | {a.get("supersedes") for a in ch.get("amendments") or [] if a.get("supersedes")}


SINCE_COPY = pathlib.Path(__file__).resolve().parent / "since_copy.cypher"
PULL_STAMPS = ("pulledFrom", "pulledAt", "pulledSha256")


def _overwrite(copy, nodes, links, changed, source):
    """Write the office's version of changed records over the copy's (stamped as pulled), and add the links among the
    copy's records that the office has and the copy lacks."""
    at = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    # The load script's own node batches (dates and numbers typed as on a copy), turned from CREATE into SET.
    for b in D.build([stamp(n, source, at) for n in nodes], [])["batches"]:
        m = re.fullmatch(r"UNWIND \$rows AS row CREATE \(:[A-Za-z_:]+ (\{.*\})\)", b["cypher"])
        if b["rows"] is not None and m:
            copy.execute(f"UNWIND $rows AS row MATCH (n {{id: row.p.id}}) SET n = {m.group(1)}", {"rows": b["rows"]})
    have = {(r["s"], r["type"], r["e"]) for r in rows(copy, P.Q_HAVE_LINKS,
                                                      {"pairs": [[lk["s"], lk["e"]] for lk in links]})}
    want = set(changed)
    new = [lk for lk in links if (lk["s"], lk["type"], lk["e"]) not in have and (lk["s"] in want or lk["e"] in want)]
    if new:
        for b in D.build([], new)["batches"]:
            if b["rows"] is not None:
                copy.execute(b["cypher"], {"rows": b["rows"]})
    copy.flush()


def view(db, ids):
    """{id: fingerprint} of each record among `ids` in `db`: its properties (less the pulled-in stamps) and its links
    to the others (tracelink/since_copy.cypher)."""
    out = {}
    for r in rows(db, SINCE_COPY.read_text(), {"ids": sorted(ids)}):
        props = {k: v for k, v in dict(r["props"]).items() if k not in PULL_STAMPS}
        links = sorted((json.dumps(x, sort_keys=True, default=str) for x in r["out"] if x), key=str)
        out[r["id"]] = P.fingerprint({"props": props, "out": links})
    return out


def view_rows(nodes, links, ids):
    """view() worked out in Python from rows (Q_NODES, Q_LINKS), for a graph that is not a store: the office as the
    copy's kept amendments make it."""
    ids, out, by = set(ids), {}, {}
    for lk in links:
        if lk["s"] in ids and lk["e"] in ids and lk["type"] not in ("NOT_SAME", "NOT_LINKED"):
            by.setdefault(lk["s"], []).append([lk["type"], lk["e"], dict(lk["props"])])
    for n in nodes:
        i = n["props"].get("id")
        if i in ids:
            props = {k: v for k, v in dict(n["props"]).items() if k not in PULL_STAMPS}
            ls = sorted((json.dumps(x, sort_keys=True, default=str) for x in by.get(i, [])), key=str)
            out[i] = P.fingerprint({"props": props, "out": ls})
    return out


def _amended_view(db, ids, amendments, name):
    """(ids, view, name) of the office store's records among `ids` with `amendments` applied (world/corrections.py),
    each superseded id named by its replacement."""
    from world import corrections as K
    nodes, links = rows(db, Q_NODES, {"ids": ids}), rows(db, Q_LINKS, {"ids": ids})
    nodes = [{"labels": list(n["labels"]), "props": dict(n["props"])} for n in nodes]
    links = [{**lk, "props": dict(lk["props"])} for lk in links]
    nodes, links, _ = K.apply_all(nodes, links, amendments)
    swap = {a["supersedes"]: a["replacement"] for a in amendments if a["record"] == "node"}
    ids = [swap.get(i, i) for i in ids]
    return ids, view_rows(nodes, links, ids), name


def since_copy(office, copy, ref, hits):
    """Records the office store holds now, by the copy's own rule (two steps out plus what the matches reach), that
    the copy lacks (new) or holds otherwise (changed): {"new": ids, "changed": ids}."""
    ids = select(office, ref, hits)[0]
    now, mine = view(office, ids), view(copy, ids)
    return {"new": sorted(i for i in now if i not in mine),
            "changed": sorted(i for i in now if i in mine and now[i] != mine[i])}


# ---------- amendments since the copy (sh1, part 4) ----------
# The office store's later batch names the records it supersedes (world/corrections.py, review/amended.cypher). An
# open copy that holds such a record has a change waiting; "Pull them in" applies the amendment to the copy as
# world/corrections.py `apply` does to rows (the record renamed to its replacement with the new values, every link
# property that named it names the new one), stamps it as pulled and keeps the Amendment beside it, so "Get changes"
# can apply it again and a decision knows the record it cites was amended.

Q_KEYS = ("MATCH (n) WHERE n.id IS NOT NULL AND NOT n:Amendment RETURN n.id AS k "
          "UNION MATCH ()-[r]->() WHERE r.sourcePk IS NOT NULL RETURN r.sourcePk AS k")
Q_KEPT_AMENDMENTS = ("MATCH (a:Amendment) RETURN a.id AS id, a.kind AS kind, a.on AS on, a.source AS source, "
                     "a.record AS record, a.label AS label, a.supersedes AS supersedes, "
                     "a.replacement AS replacement, a.what AS what, a.change AS change ORDER BY a.on, a.id")
SAFE_NAME = re.compile(r"[A-Z][A-Za-z_]*")


def copy_keys(db):
    """Every record key a case copy holds, by the key an amendment names: node ids and register rows' sourcePk."""
    return {r["k"] for r in rows(db, Q_KEYS)}


def kept_amendments(db):
    """The amendments already pulled into a case copy (each kept as an Amendment node), in date order."""
    from world import corrections as K
    return [K.from_row(r) for r in rows(db, Q_KEPT_AMENDMENTS)]


def _safe(name):
    if not SAFE_NAME.fullmatch(str(name or "")):
        raise ValueError(f"not a safe label or link type: {name!r}")
    return name


def _typed(current, values):
    """The amendment's new values typed as the copy holds the old ones (a date stays a date, as the load script types
    it), so Relate's model on the copy takes them."""
    out = {}
    for k, v in values.items():
        cur = current.get(k)
        if isinstance(v, str) and isinstance(cur, dt.datetime):
            v = dt.datetime.fromisoformat(v)
        elif isinstance(v, str) and isinstance(cur, dt.date):
            v = dt.date.fromisoformat(v[:10])
        out[k] = v
    return out


def _swap_mentions(db, old, new):
    """Every link property that names `old` (a value or a list item) names `new` (as corrections.apply does)."""
    from world import corrections as K
    for r in rows(db, "MATCH ()-[r]->() RETURN type(r) AS t, properties(r) AS p"):
        p = dict(r["p"])
        if p.get("supersedes") == old:      # the amended row itself keeps the key it supersedes
            continue
        q = {k: K._swap(v, old, new) for k, v in p.items()}
        if q != p:
            db.execute(f"MATCH ()-[r:{_safe(r['t'])}]->() WHERE properties(r) = $p SET r = $q", {"p": p, "q": q})


def apply_amendments(db, amendments, source, at=None):
    """Apply `amendments` to a case copy in place, in date order; each one applied is stamped as pulled from `source`
    and kept as an Amendment node (no link: the drawing and the checks never read it). Returns the ids applied (an
    amendment whose record the copy does not hold is skipped)."""
    from world import corrections as K
    at = at or dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    done = []
    for a in sorted(amendments, key=lambda a: (a["on"], a["id"])):
        old, new = a["supersedes"], a["replacement"]
        if a["record"] == "node":
            cur = rows(db, "MATCH (n {id: $old}) WHERE NOT n:Amendment RETURN properties(n) AS p", {"old": old})
            if not cur:
                continue
            db.execute("MATCH (n {id: $old}) WHERE NOT n:Amendment SET n += $set, n.id = $new, n.supersedes = $old, "
                       "n.amendedOn = $on, n.pulledFrom = $src, n.pulledAt = $at",
                       {"old": old, "new": new, "set": _typed(dict(cur[0]["p"]), a["set"]), "on": a["on"],
                        "src": source, "at": at})
            props = rows(db, "MATCH (n {id: $new}) RETURN properties(n) AS p", {"new": new})[0]["p"]
            db.execute("MATCH (n {id: $new}) SET n.pulledSha256 = $sha",
                       {"new": new, "sha": P.fingerprint({k: v for k, v in dict(props).items()
                                                          if k not in PULL_STAMPS})})
            for x in a.get("adds", ()):
                db.execute(f"MATCH (n {{id: $new}}), (o {{id: $to}}) CREATE (n)-[r:{_safe(x['type'])}]->(o) "
                           "SET r = $props", {"new": new, "to": x["to"], "props": dict(x["props"])})
        else:
            label = _safe(a["label"])
            cur = rows(db, f"MATCH ()-[r:{label} {{sourcePk: $old}}]->() RETURN properties(r) AS p", {"old": old})
            if not cur:
                continue
            db.execute(f"MATCH ()-[r:{label} {{sourcePk: $old}}]->() SET r += $set, r.sourcePk = $new, "
                       "r.supersedes = $old, r.amendedOn = $on",
                       {"old": old, "new": new, "set": _typed(dict(cur[0]["p"]), a["set"]), "on": a["on"]})
        _swap_mentions(db, old, new)
        db.execute(K.WRITE, {"rows": K.rows([a])})
        db.execute("MATCH (x:Amendment {id: $id}) SET x.pulledFrom = $src, x.pulledAt = $at",
                   {"id": a["id"], "src": source, "at": at})
        done.append(a["id"])
    db.flush()
    return done


def amendment_line(before, after, amendments, names, ref):
    """What the nine checks on the copy say after the amendments, against what they said before: "the same findings"
    or what changed, in recheck's words."""
    from checks import findings as F
    from tracelink import recheck as RC
    swaps = {a["replacement"]: a["supersedes"] for a in amendments}
    diffs = F.recheck(before, [RC._back(h, swaps) for h in after])
    parts = []
    for d in diffs:
        if d["what"] == "gone":
            parts.append(f"the finding {RC._finding(d['officer'], names, ref)} is gone")
        elif d["what"] == "new":
            parts.append(f"there is a new finding, {RC._finding(d['now'], names, ref)}")
        else:
            parts.append(f"the finding {RC._finding(d['officer'], names, ref)} changed")
    return not diffs, ("the same findings" if not diffs else "; ".join(parts))


def plain_amendment(a):
    return {k: a.get(k) for k in ("id", "kind", "on", "source", "supersedes", "replacement", "what")}


FINGERPRINT = pathlib.Path(__file__).resolve().parents[1] / "agent" / "fingerprint.cypher"
AGENT_LABELS = ["Procedure", "Step", "AgentRun", "StepRun", "AgentText", "WritingRule", "Guess", "Setting",
                "CaseCopy"]   # the copy's own note (and, once closed, its outcome) is not a record


def fingerprint(db):
    """The case copy's records, minus the agent's own work, as one sha256 (agent/fingerprint.cypher)."""
    rows = [{**dict(r), "out": sorted(json.dumps(x, sort_keys=True, default=str) for x in r["out"] if x)}
            for r in db.execute(FINGERPRINT.read_text(), {"skip": AGENT_LABELS})]
    rows.sort(key=lambda r: (str(r["id"]), json.dumps(r["labels"]), json.dumps(r["props"], sort_keys=True, default=str)))
    return hashlib.sha256(json.dumps(rows, sort_keys=True, default=str).encode()).hexdigest()


def _timed_extract(db, ref, hits, name):
    t0 = time.perf_counter()
    script, info = extract(db, ref, hits, name)
    return script, {**info, "readMs": round((time.perf_counter() - t0) * 1000)}

def source(office_uri=None, store=ROOT / "data" / "demo.rl"):
    """(db, name): the office graph server if it runs and holds a world, else data/demo.rl read-only."""
    db = O.connect(uri=office_uri)
    if db is not None and O.has_world(db):
        return db, db.engine
    if db is not None:
        db.close()
    return relate.connect(str(store), read_only=True), "demo file"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("ref", help="the case firm, e.g. NV-T-047")
    ap.add_argument("--office", default=None, help="the office store's Bolt address, or 'off' for data/demo.rl")
    ap.add_argument("--store", default=str(ROOT / "data" / "demo.rl"))
    ap.add_argument("--out", default=str(CASES), help="the folder for case copies (default cases/)")
    ap.add_argument("--seal", action="store_true", help="seal the copy after making it")
    ap.add_argument("--pull", action="store_true",
                    help="copy with Relate's own `relate pull` from the office graph server (needs it and the CLI)")
    a = ap.parse_args(argv)
    cli = relate_cli() if a.pull else None
    if a.pull and cli is None:
        raise SystemExit("--pull needs the relate CLI on PATH (github.com/relatedb/relate releases)")
    src, name = source(a.office, a.store)
    if a.pull and name == "demo file":
        src.close()
        raise SystemExit("--pull needs the office graph server: docker compose up -d office && python -m tracelink.load_office")
    try:
        hits = checks.run(src)
        if not any(r["id"] == a.ref for r in rows(src, "MATCH (t:Taxpayer {id: $ref}) RETURN t.id AS id",
                                                    {"ref": a.ref})):
            raise SystemExit(f"no firm {a.ref} in the office store")
        cc = CaseCopy(a.ref, a.out)
        if cc.sealed:
            raise SystemExit(f"{cc.path} is sealed: {cc.seal_info()['sha256']}")
        if cli:
            t0 = time.perf_counter()
            chosen = plan(src, a.ref, hits, name)
            chosen["info"]["readMs"] = round((time.perf_counter() - t0) * 1000)
            info = cc.write_pulled(chosen, cli)
        else:
            info = cc.make(src, name, hits)
        chk = cc.check(hits)
        cc.note(check=chk)
    finally:
        src.close()
    how = " with relate pull" if info.get("copiedWith") == PULLED_WITH else ""
    print(f"{cc.path}: {info['records']} records, {info['links']} links copied{how} from {'the ' + name if name == 'demo file' else name} "
          f"({len(info['firms'])} firms) in {info['readMs'] + info['writeMs']} ms")
    found = "1 finding" if chk["findings"] == 1 else f"{chk['findings']} findings"
    print(f"the nine checks on the copy: {found} for {a.ref} "
          f"({', '.join(chk['checks']) or 'none'}), {'the same as' if chk['same'] else 'NOT the same as'} the office store")
    if a.seal:
        from tracelink.review import Ledger
        s = cc.seal(Ledger(pathlib.Path(a.out) / "ledger.jsonl").entries())
        print(f"sealed: sha256 {s['sha256']}  export {cc.export} sha256 {s['exportSha256']}")
        print(f"seal fingerprint {s['sealSha256']}; check it again: python -m tracelink.verify_case {cc.seal_path}")
    cc.close()
    print(f"open it: relate --read-only -d {cc.path} \"MATCH (c:CaseCopy) RETURN c.case, c.source, c.firms\"")


if __name__ == "__main__":
    main()
