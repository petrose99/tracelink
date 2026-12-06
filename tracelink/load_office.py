"""Load the Norvale economy into the office's graph server over Bolt (start it first: `docker compose up -d office`).

    python -m tracelink.load_office                  # seed 7: the same world as data/demo.rl (with the register
                                                     # mess and its record linkage, read from data/linkage.json)
    python -m tracelink.load_office --firms 2000     # a bigger economy around the same planted cases (needs Splink)
    python -m tracelink.load_office --plain          # without the register mess and the linkage
    python -m tracelink.load_office --if-needed      # load only when the office store does not hold data/demo.rl's
                                                     # world yet (what `python -m tracelink.up` and docker compose run)

The world comes from the same generator and the same Cypher that write data/demo.rl (world/generate.py), so the
office store and the demo file hold the same records. Whatever the office store held before is removed first.
"""

import argparse
import pathlib
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from world import generate as gen  # noqa: E402
from tracelink import office  # noqa: E402

LABELS = sorted({"Return", "CitReturn", "VatReturn", "WhtReturn", "GraphMeta", "Entity", "LinkageRun"})


def clear(db):
    """Empty the office store: every node and link, and the indexes this loader made."""
    while db.execute("MATCH (n) WITH n LIMIT 20000 DETACH DELETE n RETURN count(*) AS n")[0]["n"]:
        pass
    for r in db.execute("SHOW INDEXES YIELD name, type WHERE type <> 'LOOKUP' RETURN name"):
        db.execute(f"DROP INDEX `{r['name']}` IF EXISTS")


def load(db, seed=7, firms=None, linkage=True):
    """Build the world and write it into `db` (a writable office.Bolt). Returns (world, timings). With `linkage`
    (the default, as data/demo.rl) the world has the register mess and the record-linkage layer."""
    w = gen.build(seed, firms, registers=linkage, linkage=linkage)
    clear(db)
    for label in sorted(set(w.nodes) | set(LABELS)):     # the loader matches links on id: index it per label
        db.execute(f"CREATE INDEX `{label.lower()}_id` IF NOT EXISTS FOR (n:{label}) ON (n.id)")
    db.execute("CALL db.awaitIndexes(60)")
    tm = {}
    gen.write_into(db, w, tm)
    return w, tm


def holds_demo(db, store=ROOT / "data" / "demo.rl"):
    """True when the office store holds the same world as the demo file (the test the server makes before it lets the
    office store build the worklist)."""
    import relate

    if not office.has_world(db):
        return False
    demo = relate.connect(str(store), read_only=True)
    try:
        return office.totals(demo) == office.totals(db)
    finally:
        demo.close()


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--firms", type=int, default=gen.BASE_FIRMS)
    ap.add_argument("--uri", default=None, help=f"Bolt address (default $TRACELINK_OFFICE or {office.DEFAULT_URI})")
    ap.add_argument("--plain", action="store_true", help="no register mess, no record linkage")
    ap.add_argument("--if-needed", action="store_true",
                    help="skip the load when the office store already holds the demo file's world (same totals)")
    a = ap.parse_args(argv)
    db = office.connect(read_only=False, uri=a.uri)
    if db is None:
        sys.exit(f"No office store at {a.uri or office.settings()[0]}: start it with `docker compose up -d office` "
                 "(it takes about 20 s to open)")
    if a.if_needed and holds_demo(db):
        print(f"Office store ({db.version} at {db.uri}) already holds the demo world: not loaded again")
        db.close()
        return
    t0 = time.perf_counter()
    w, tm = load(db, a.seed, a.firms, linkage=not a.plain)
    n = db.execute("MATCH (n) RETURN count(n) AS n")[0]["n"]
    m = db.execute("MATCH ()-[r]->() RETURN count(r) AS n")[0]["n"]
    print(f"Office store ({db.version} at {db.uri}): Norvale, seed {a.seed}, {len(w.nodes['Taxpayer'])} firms, "
          f"{n:,} nodes, {m:,} links in {time.perf_counter() - t0:.1f} s")
    db.close()


if __name__ == "__main__":
    main()
