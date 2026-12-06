"""The office store: the revenue office's central graph server, holding the whole economy.

In the bigger system a graph server (here Neo4j Community, started by `docker compose up -d office`) holds every record
the office has, and the nine checks run on it to build the worklist. Each case is then worked in Relate, in a file
of its own. Without the graph server, data/demo.rl plays the office store and everything still runs.

    TRACELINK_OFFICE=bolt://127.0.0.1:17687     # where the office store listens (this is the default)
    TRACELINK_OFFICE=off                        # never look for it: data/demo.rl is the office store
    TRACELINK_OFFICE_USER / TRACELINK_OFFICE_PASSWORD   (default neo4j / norvale-office, as in docker-compose.yml)

Only plain reads go to the office store from the app (a read transaction); `python -m tracelink.load_office` is the
one thing that writes to it.
"""

import datetime as dt
import os

DEFAULT_URI = "bolt://127.0.0.1:17687"


def settings():
    return (os.environ.get("TRACELINK_OFFICE", DEFAULT_URI),
            os.environ.get("TRACELINK_OFFICE_USER", "neo4j"),
            os.environ.get("TRACELINK_OFFICE_PASSWORD", "norvale-office"))


class GNode:
    """A node read over Bolt, with the attributes a Relate node has (labels, properties, element_id)."""

    def __init__(self, n):
        self.element_id, self.labels = n.element_id, frozenset(n.labels)
        self.properties = {k: native(x) for k, x in dict(n).items()}

    def __getitem__(self, k):
        return self.properties[k]

    def get(self, k, default=None):
        return self.properties.get(k, default)

    def keys(self):
        return self.properties.keys()

    def items(self):
        return self.properties.items()

    def __iter__(self):
        return iter(self.properties)


class GRel:
    """A link read over Bolt, with the attributes a Relate relationship has."""

    def __init__(self, r):
        self.element_id, self.type = r.element_id, r.type
        self.start_node_element_id = r.start_node.element_id if r.start_node is not None else None
        self.end_node_element_id = r.end_node.element_id if r.end_node is not None else None
        self.properties = {k: native(x) for k, x in dict(r).items()}

    def __getitem__(self, k):
        return self.properties[k]

    def get(self, k, default=None):
        return self.properties.get(k, default)

    def keys(self):
        return self.properties.keys()

    def items(self):
        return self.properties.items()

    def __iter__(self):
        return iter(self.properties)


class GPath:
    """A path read over Bolt: its nodes and links, as a Relate path has them."""

    def __init__(self, p):
        self.nodes = [GNode(n) for n in p.nodes]
        self.relationships = [GRel(r) for r in p.relationships]

    def __iter__(self):
        """Node, link, node, … as the path runs."""
        for i, n in enumerate(self.nodes):
            yield n
            if i < len(self.relationships):
                yield self.relationships[i]


class QueryError(Exception):
    """A query the office store refused: `kind` is "write" (a write in a read transaction), "timeout" or "syntax"."""

    def __init__(self, kind, message):
        super().__init__(message)
        self.kind = kind


def native(v):
    """Bolt values -> the same Python values Relate gives: dates as datetime.date, lists and maps walked, and nodes,
    links and paths as objects with a Relate node's, relationship's and path's attributes."""
    from neo4j import graph as ng

    if isinstance(v, ng.Node):
        return GNode(v)
    if isinstance(v, ng.Relationship):
        return GRel(v)
    if isinstance(v, ng.Path):
        return GPath(v)
    if hasattr(v, "to_native") and not isinstance(v, (dt.date, dt.datetime)):
        return v.to_native()
    if isinstance(v, list):
        return [native(x) for x in v]
    if isinstance(v, dict):
        return {k: native(x) for k, x in v.items()}
    return v


class Bolt:
    """A Bolt graph server behind the same `execute(query, params)` the Relate store has, so checks/run.py and
    world/generate.py run on it unchanged. Rows come back as dicts. `read_only=True` runs every query in a read
    transaction, so the server itself refuses a write."""

    engine = "Neo4j"

    def __init__(self, uri, user, password, read_only=True, timeout=3.0):
        import neo4j  # only needed when an office store is in use

        self.uri, self.read_only = uri, read_only
        self.driver = neo4j.GraphDatabase.driver(uri, auth=(user, password), connection_timeout=timeout,
                                                 max_transaction_retry_time=timeout,
                                                 notifications_min_severity="OFF")
        self.driver.verify_connectivity()
        self.version = self.driver.get_server_info().agent       # e.g. "Neo4j/5.26.0"
        if "nornicdb" in self.version.lower():
            self.engine = "NornicDB"

    def execute(self, query, params=None):
        def work(tx):
            return [{k: native(v) for k, v in r.items()} for r in tx.run(query, params or {})]

        with self.driver.session() as s:
            return s.execute_read(work) if self.read_only else s.execute_write(work)

    def capped(self, query, most, timeout):
        """The Cypher box's read: (columns, at most `most` rows as value lists), in a read transaction the server stops
        after `timeout` seconds. Raises QueryError with the server's own first line."""
        import neo4j

        @neo4j.unit_of_work(timeout=timeout)
        def work(tx):
            res = tx.run(query)
            rows = []
            for rec in res:
                rows.append([native(x) for x in rec.values()])
                if len(rows) >= most:
                    break
            return list(res.keys()), rows

        try:
            with self.driver.session() as s:
                return s.execute_read(work)
        except neo4j.exceptions.Neo4jError as e:
            code, msg = e.code or "", (e.message or str(e)).strip().splitlines()[0][:300]
            kind = ("write" if "AccessMode" in code or "Forbidden" in code or "write" in msg.lower() and "read" in msg.lower()
                    else "timeout" if "Timed" in code or "Terminated" in code else "syntax")
            raise QueryError(kind, msg) from None

    def close(self):
        self.driver.close()


def connect(read_only=True, uri=None):
    """The office graph server if it answers, else None (then data/demo.rl plays the office store)."""
    u, user, pw = settings()
    uri = uri or u
    if uri.lower() in ("off", "none", ""):
        return None
    try:
        return Bolt(uri, user, pw, read_only=read_only)
    except Exception:  # noqa: BLE001 - not running, wrong password, no driver: all mean "use the demo file"
        return None


def has_world(db):
    """True when the office store holds a loaded world (its GraphMeta node)."""
    try:
        return bool(db.execute("MATCH (g:GraphMeta) RETURN count(g) AS n")[0]["n"])
    except Exception:  # noqa: BLE001
        return False


def totals(db):
    n = list(db.execute("MATCH (n) RETURN count(n) AS n"))[0]["n"]
    m = list(db.execute("MATCH ()-[r]->() RETURN count(r) AS n"))[0]["n"]
    return {"nodes": n, "relationships": m}


def same_hits(a, b):
    """The same findings: check, members, value and sentence equal, and the same records cited (order aside)."""
    key = lambda hs: sorted((h["check"], tuple(h["members"]), h["value"], h["why"], tuple(sorted(h["refs"]))) for h in hs)  # noqa: E731
    return key(a) == key(b)


def worklist_source(name, mine, file_hits, uri=None):
    """Where the worklist's findings come from, as /api/health reports it, plus the findings themselves ('hits').

    When the office store runs and holds the same world as the demo file `name` (its totals `mine`: same node and
    link counts), the nine checks
    run on it over Bolt and their findings build the worklist; `same` says whether they match the demo file's run.
    Otherwise the demo file plays the office store and its findings are used, with a note saying why."""
    import time

    from checks import run as checks

    demo = {"engine": "demo file", "name": "demo file", "version": None, "checksMs": None, "same": None,
            "hits": file_hits}
    if (uri or settings()[0]).lower() in ("off", "none", ""):
        return {**demo, "note": "office store turned off"}
    db = connect(uri=uri)
    if db is None:
        return {**demo, "note": "no office store running"}
    try:
        if not has_world(db):
            return {**demo, "note": "the office store is empty: run python -m tracelink.load_office"}
        theirs = totals(db)
        if mine != theirs:
            return {**demo, "note": f"the office store holds a different world ({theirs['nodes']:,} nodes) "
                                    f"from {name}"}
        t0 = time.perf_counter()
        hits = checks.run(db)
        ms = round((time.perf_counter() - t0) * 1000)
        return {"engine": db.engine, "name": db.engine, "version": db.version, "checksMs": ms,
                "same": same_hits(hits, file_hits), "note": None, "hits": hits}
    finally:
        db.close()
