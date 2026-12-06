"""Start Tracelink the way an office runs it, in one command: the office graph server, its data, then the app.

    python -m tracelink.up                   # Neo4j in Docker, the Norvale economy loaded once, then server.py
    python -m tracelink.up --port 8080       # anything after the options goes to server.py
    python -m tracelink.up --stop            # stop the office server (its data volume is kept)

1. `docker compose up -d office` starts Neo4j Community (docker-compose.yml: 127.0.0.1:17687, 1 GB cap).
2. It waits until Neo4j answers over Bolt (about 20 s the first time).
3. `python -m tracelink.load_office --if-needed` loads the economy only when the office store does not hold it yet.
4. server.py starts; the worklist, Explore and Brief me's office reads come from the office server.

Without Docker, or when Neo4j does not open, it says so and starts server.py anyway: the demo file then plays the
office store, as `python server.py` does on its own.
"""

import argparse
import os
import pathlib
import shutil
import subprocess
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tracelink import load_office  # noqa: E402
from tracelink import office  # noqa: E402

WAIT_S = 120


def compose(*args):
    """`docker compose …` in the repo folder; (ok, last line of its output)."""
    if shutil.which("docker") is None:
        return False, "Docker is not installed"
    try:
        p = subprocess.run(["docker", "compose", *args], cwd=ROOT, capture_output=True, text=True, timeout=600)
    except (OSError, subprocess.TimeoutExpired) as e:
        return False, f"docker compose {' '.join(args)}: {type(e).__name__}"
    lines = (p.stderr or p.stdout or "").strip().splitlines()
    return p.returncode == 0, (lines[-1] if lines else "")


def wait_for_office(uri, wait_s=WAIT_S, say=print):
    """The office server over Bolt once it answers (read-only), or None after `wait_s` seconds."""
    t0 = time.monotonic()
    said = False
    while time.monotonic() - t0 < wait_s:
        db = office.connect(uri=uri)
        if db is not None:
            return db
        if not said:
            say("Waiting for the office server to open (about 20 s the first time) …")
            said = True
        time.sleep(2)
    return None


def start_office(uri=None, wait_s=WAIT_S, say=print):
    """Steps 1–3. Returns None when the office server is up and holds the demo world, else the reason it is not."""
    uri = uri or office.settings()[0]
    if uri.lower() in ("off", "none", ""):
        return "the office store is turned off (TRACELINK_OFFICE=off)"
    if uri == office.DEFAULT_URI:        # our own compose service; another address is someone else's server
        ok, line = compose("up", "-d", "office")
        if not ok:
            return f"could not start it with docker compose ({line})"
    db = wait_for_office(uri, wait_s, say)
    if db is None:
        return f"no answer from {uri} after {wait_s} s"
    try:
        loaded = load_office.holds_demo(db)
    finally:
        db.close()
    if not loaded:
        say("Loading the Norvale economy into the office server (about 15 s) …")
        p = subprocess.run([sys.executable, "-m", "tracelink.load_office", "--uri", uri], cwd=ROOT)
        if p.returncode != 0:
            return "the load into the office server failed (see above)"
    return None


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--stop", action="store_true", help="stop the office server (docker compose stop office)")
    ap.add_argument("--office", default=None, help=f"Bolt address (default $TRACELINK_OFFICE or {office.DEFAULT_URI})")
    a, rest = ap.parse_known_args(argv)
    if a.stop:
        ok, line = compose("stop", "office")
        print("Office server stopped; its data is kept." if ok else f"Could not stop it: {line}")
        return 0 if ok else 1
    why = start_office(a.office)
    if why:
        print(f"\n*** No office server: {why}.\n*** Starting with the demo file playing the office store.\n",
              file=sys.stderr, flush=True)
    else:
        print("Office server ready: Neo4j holds the Norvale economy.", flush=True)
    args = [sys.executable, str(ROOT / "server.py"), *rest]
    if a.office:
        args += ["--office", a.office]
    os.execv(sys.executable, args)


if __name__ == "__main__":
    sys.exit(main())
