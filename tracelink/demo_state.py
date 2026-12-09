"""The demo's starting state: a closed case that came back, one that still holds, and an open case with a change waiting.

On a fresh start (an empty cases/ folder) the server runs this once before it answers, so everything built can be seen
without preparing anything by hand. It drives the same functions the case page's buttons call, in this order:

  1. copy NV-T-048 (the addressee of NV-T-047 + NV-T-048), NV-T-067 and NV-T-044 (the addressee of NV-T-043 + NV-T-044);
  2. Brief me on NV-T-048 and NV-T-067, written offline (no model call, whatever key is set);
  3. NV-T-048: the information request signed off and marked sent, then closed "Information request sent" and sealed;
     NV-T-067: closed "Explained by records, no further action" and sealed;
  4. the later batch: the corrections stage for seed 7 and the demo amendment (NV-T-048's company tax return, amended to
     declare Elm Minerals a related party), dated the day the setup runs, since that is when it arrives; written to
     cases/office-amendments.rl, or to the office graph server over Bolt when it built the worklist;
  5. the re-check (python -m tracelink.recheck): NV-T-048 no longer holds, NV-T-067 still holds, and NV-T-044's open
     copy has one amendment waiting.

Nothing is faked: each result is what the real code path gives. Every copy note and ledger line it writes carries
`madeBy: "demo setup"`, and cases/demo-state.json records what was done, when, and on which commit.

    python -m tracelink.demo_state                 # into cases/ (refuses a folder that already holds case files)
    python -m tracelink.demo_state --cases /tmp/c  # any empty folder
    python server.py --fresh-demo                  # moves cases/ aside to cases.old-<time>/ and runs this again
    python server.py --no-demo-state               # starts with an empty folder, as before
"""

import argparse
import datetime as dt
import json
import os
import pathlib
import shutil
import subprocess
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from tracelink import recheck as Recheck  # noqa: E402
from tracelink import staff as Staff  # noqa: E402
from tracelink.verify_case import DEMO_LETTER  # noqa: E402
from world import corrections as K  # noqa: E402

MADE_BY = "demo setup"
# Step ro1: the two demo staff do their own parts: the analyst hands over, the officer decides and closes.
ANALYST, OFFICER = Staff.label("analyst"), Staff.label("officer")
STATE_FILE = "demo-state.json"
SEED = 7
COPY = ("NV-T-048", "NV-T-067", "NV-T-044")
# The line the demo officer writes when handing a Prepare case over (step pd1).
HANDOVER_LINE = "A contract or price list showing the dealings were at arm's length"
CLOSE = (
    ("NV-T-048", {"outcome": "request-sent", "reason": "Asked the firm to explain the payments to Elm Minerals"}),
    ("NV-T-067", {"outcome": "explained", "reason": "The records explain the trade"}),
)
LETTER = ("NV-T-048", ({"action": "signoff", "text": DEMO_LETTER}, {"action": "sent"}))


class Marked:
    """The review ledger, with every line the setup writes marked `madeBy: "demo setup"`."""

    def __init__(self, ledger):
        self.ledger = ledger

    def entries(self):
        return self.ledger.entries()

    def rejections(self):
        return self.ledger.rejections()

    def append(self, entry):
        return self.ledger.append({**entry, "madeBy": MADE_BY})


def is_empty(folder):
    """True when the folder holds no file at all (a missing folder counts as empty)."""
    folder = pathlib.Path(folder)
    return not folder.exists() or not any(p.is_file() for p in folder.rglob("*"))


def move_aside(folder):
    """--fresh-demo: move the folder to <folder>.old-<time>/ and return where it went (None if there was nothing)."""
    folder = pathlib.Path(folder)
    if not folder.exists():
        return None
    to = folder.with_name(f"{folder.name}.old-{time.strftime('%Y%m%d-%H%M%S')}")
    shutil.move(str(folder), str(to))
    return to


def commit():
    try:
        return subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True,
                              timeout=10).stdout.strip() or None
    except (OSError, subprocess.SubprocessError):
        return None


def later_batch(folder, day, seed=SEED):
    """The corrections stage for `seed` plus the demo amendment, every one dated `day` (when the batch arrives)."""
    from world.generate import build

    batch = K.corrections(build(seed, registers=True), seed)
    demo = Recheck.demo_amendment(folder, seed)
    if demo is not None:
        batch.append(demo)
    return [{**a, "on": day} for a in batch]


def _ok(what, got):
    code, body = got
    if code != 200:
        raise RuntimeError(f"demo setup: {what} answered {code}: {body.get('error') if isinstance(body, dict) else body}")
    return body


def _as(world, role, ref, kind, body):
    """The body as the page sends it for `role`, passed through the server's role gate (step ro1)."""
    body = {**body, "as": role}
    refused = world.role_gate(ref, kind, body)
    if refused:
        raise RuntimeError(f"demo setup: {kind} on {ref} as the {role} answered {refused[0]}: {refused[1]['error']}")
    return body


def run(world, seed=SEED, say=print):
    """Write the demo state into the world's empty cases folder through the server's own functions (server.World)."""
    folder = world.cases_dir
    if any(folder.glob("*.info.json")):
        raise RuntimeError(f"demo setup: {folder} already holds case files; use an empty folder (or --fresh-demo)")
    t0 = time.perf_counter()
    started = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    real_ledger, key = world.ledger, os.environ.get("LLM_API_KEY")
    world.ledger = Marked(real_ledger)
    os.environ["LLM_API_KEY"] = ""          # the briefs are written offline: the setup never calls a model
    steps = []
    try:
        for ref in COPY:
            _ok(f"copy {ref}", world.copy_open(ref))
            world.copies.note(ref, madeBy=MADE_BY)
            steps.append(f"copied {ref}")
        for ref, _ in CLOSE:
            _ok(f"Brief me on {ref}", world.brief(ref))
            steps.append(f"Brief me on {ref} (offline)")
        ref, bodies = LETTER
        for b in bodies:
            _ok(f"letter {b['action']} on {ref}", world.letter_step(ref, _as(world, "officer", ref, "letter", b)))
            steps.append(f"letter {b['action']} on {ref}")
        for ref, body in CLOSE:     # step pd1: a case closes in Decide, after its first look
            if (world.copies.part(ref) or {}).get("part") == "prepare":
                _ok(f"hand over {ref}", world.part_move(ref, _as(world, "analyst", ref, "part", {
                    "action": "handover", "wrong": HANDOVER_LINE})))
                steps.append(f"handed over {ref} to Decide")
            _ok(f"first look on {ref}", world.part_move(ref, _as(world, "officer", ref, "part", {
                "action": "firstlook", "seen": world._refs(ref)[:1]})))
            steps.append(f"first look on {ref}: a risk to address")
            _ok(f"close {ref}", world.close_case(ref, _as(world, "officer", ref, "close", body)))
            steps.append(f"closed and sealed {ref}: {body['outcome']}")
        day = dt.date.today().isoformat()
        batch = later_batch(folder, day, seed)
        office = world.office["engine"] != "demo file"
        db = Recheck.open_store(folder, office=office, uri=world.office_uri)
        try:
            Recheck.write(db, batch)
            out = Recheck.run(folder, db, world.ledger)
        finally:
            db.close()
        steps.append(f"wrote {len(batch)} amendments dated {day} "
                     f"({'office graph server' if office else Recheck.STORE_NAME})")
        for r in out["checked"]:
            steps.append(f"re-checked {r['case']}: {'still holds' if r['holds'] else 'no longer holds'}")
    finally:
        world.ledger = real_ledger
        if key is None:
            os.environ.pop("LLM_API_KEY", None)
        else:
            os.environ["LLM_API_KEY"] = key
    _, waiting = world.waiting()
    state = {"madeBy": MADE_BY, "at": started, "commit": commit(), "seed": seed, "batchDated": day,
             "analyst": ANALYST, "officer": OFFICER, "steps": steps,
             "rechecked": {r["case"]: {"holds": r["holds"], "line": r["line"]} for r in out["checked"]},
             "quiet": out["quiet"], "waiting": waiting["waiting"],
             "seconds": round(time.perf_counter() - t0, 1)}
    (folder / STATE_FILE).write_text(json.dumps(state, indent=1))
    say(f"Demo setup: {len(steps)} steps in {state['seconds']} s; "
        + "; ".join(f"{k} {'still holds' if v['holds'] else 'no longer holds'}" for k, v in state["rechecked"].items())
        + (f"; changes waiting on {', '.join(waiting['waiting'])}" if waiting["waiting"] else ""))
    return state


def read(folder):
    """cases/demo-state.json, or None when the folder was not set up by the demo setup."""
    p = pathlib.Path(folder) / STATE_FILE
    try:
        return json.loads(p.read_text()) if p.is_file() else None
    except ValueError:
        return None


def main(argv=None):
    import server

    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--cases", default=str(server.CASES), help="an empty folder for the case files (default cases/)")
    ap.add_argument("--store", default=str(ROOT / "data" / "demo.rl"))
    ap.add_argument("--office", default=None, help="the office store's Bolt address, or 'off' (as server.py)")
    a = ap.parse_args(argv)
    folder = pathlib.Path(a.cases)
    if any(folder.glob("*.info.json")):
        sys.exit(f"{folder} already holds case files: use an empty folder, or `python server.py --fresh-demo`")
    world = server.World(a.store, a.office, folder)
    try:
        run(world)
    finally:
        world.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
