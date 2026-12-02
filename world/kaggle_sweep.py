"""Run world/sweep.py on Kaggle as a private script kernel, then fetch results/sweep.json.

    python -m world.kaggle_sweep push  [--seeds 1-40 --firms 2000 --workers 4]
    python -m world.kaggle_sweep wait          # poll until the run ends, then fetch
    python -m world.kaggle_sweep fetch         # copy the kernel's sweep.json to results/sweep.json

Needs the `kaggle` command with a token (KAGGLE_CLI picks a path). What goes up: the world generator, the nine
.cypher checks and their runner, packed into the kernel script. Synthetic data only; no .env, no model key, no data/.
The kernel is pushed with is_private true and the push stops if Kaggle does not report it private afterwards.
"""

import argparse
import base64
import io
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time

from world.sweep import SCHEMA

ROOT = pathlib.Path(__file__).resolve().parent.parent
SLUG = "tracelink-seed-sweep"
FILES = ["world/generate.py", "world/scale.py", "world/sweep.py", "world/usualpick.py", "checks/__init__.py", "checks/run.py",
         *[f"checks/R{i}.cypher" for i in range(1, 10)]]
KAGGLE = os.environ.get("KAGGLE_CLI") or shutil.which("kaggle") or "kaggle"

KERNEL = '''"""Tracelink seed sweep (synthetic worlds only). Unpacks the code, installs relate-db, runs world/sweep.py."""
import base64, io, os, subprocess, sys, tarfile
CODE = "{code}"
ARGS = {args}
work = "/tmp/tracelink"
os.makedirs(work, exist_ok=True)
t = tarfile.open(fileobj=io.BytesIO(base64.b64decode(CODE)), mode="r:gz")
try:
    t.extractall(work, filter="data")
except TypeError:  # Python before 3.11.4
    t.extractall(work)
subprocess.run([sys.executable, "-m", "pip", "install", "-q", "relate-db=={relate}"], check=True)
r = subprocess.run([sys.executable, "-m", "world.sweep", *ARGS, "--out", "/kaggle/working/sweep.json"], cwd=work)
sys.exit(r.returncode)
'''


def k(*args, check=True, timeout=600):
    r = subprocess.run([KAGGLE, *args], capture_output=True, text=True, timeout=timeout)
    if check and r.returncode != 0:
        raise SystemExit(f"kaggle {' '.join(args[:2])} failed: {(r.stdout + r.stderr)[-1500:]}")
    return r.stdout + r.stderr


def user():
    m = re.search(r"username:\s*(\S+)", k("config", "view", check=False))
    if not m:
        raise SystemExit("cannot resolve the Kaggle username (kaggle config view)")
    return m.group(1)


def pack():
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as t:
        for f in FILES:
            p = ROOT / f
            if not p.is_file():
                raise SystemExit(f"missing {f}")
            t.add(p, arcname=f)
    return base64.b64encode(buf.getvalue()).decode()


def kernel_source(seeds, firms, workers):
    import importlib.metadata as md
    args = ["--seeds", seeds, "--firms", str(firms), "--workers", str(workers)]
    return KERNEL.format(code=pack(), args=json.dumps(args), relate=md.version("relate-db"))


def is_private(ref):
    with tempfile.TemporaryDirectory() as d:
        k("kernels", "pull", ref, "-p", d, "-m")
        meta = json.loads((pathlib.Path(d) / "kernel-metadata.json").read_text())
    return meta.get("is_private") in (True, "true", "True")


def push(a):
    u = user()
    ref = f"{u}/{SLUG}"
    with tempfile.TemporaryDirectory() as d:
        kd = pathlib.Path(d)
        (kd / "sweep_job.py").write_text(kernel_source(a.seeds, a.firms, a.workers))
        meta = {"id": ref, "title": SLUG, "code_file": "sweep_job.py", "language": "python", "kernel_type": "script",
                "is_private": True, "enable_gpu": False, "enable_internet": True,
                "dataset_sources": [], "competition_sources": [], "kernel_sources": []}
        (kd / "kernel-metadata.json").write_text(json.dumps(meta, indent=2))
        out = k("kernels", "push", "-p", str(kd), timeout=900)
    print(out.strip()[-400:])
    if not is_private(ref):
        raise SystemExit(f"{ref} is NOT private on Kaggle: stop and make it private by hand")
    print(f"{ref}: verified private")


def status():
    return k("kernels", "status", f"{user()}/{SLUG}", check=False)


def fetch(out=ROOT / "results/sweep.json"):
    with tempfile.TemporaryDirectory() as d:
        k("kernels", "output", f"{user()}/{SLUG}", "-p", d, timeout=1800)
        src = pathlib.Path(d) / "sweep.json"
        if not src.exists():
            logs = list(pathlib.Path(d).glob("*.log"))
            tail = logs[0].read_text()[-2000:] if logs else "(no log)"
            raise SystemExit(f"no sweep.json in the kernel output; log tail:\n{tail}")
        res = json.loads(src.read_text())
        if res.get("schema") != SCHEMA:
            raise SystemExit("unexpected sweep.json")
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(res, indent=1) + "\n")
    s = res["summary"]
    print(f"fetched {out}: {s['worlds']} worlds, {s['firmsScanned']:,} firms, caught {s['caught']}/{s['planted']}, "
          f"lookalikes flagged {s['lookalikesFlagged']}/{s['lookalikes']}, other {s['otherFlags']}")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("cmd", choices=["push", "wait", "fetch", "status", "source"])
    ap.add_argument("--seeds", default="1-40")
    ap.add_argument("--firms", type=int, default=2000)
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args(argv)
    if a.cmd == "push":
        push(a)
    elif a.cmd == "status":
        print(status().strip())
    elif a.cmd == "source":
        sys.stdout.write(kernel_source(a.seeds, a.firms, a.workers))
    elif a.cmd == "fetch":
        fetch()
    else:
        while True:
            st = status().lower()
            print(st.strip()[-200:], flush=True)
            if "complete" in st:
                fetch()
                return
            if "error" in st or "cancel" in st:
                raise SystemExit("kernel run failed; see `kaggle kernels output` for the log")
            time.sleep(60)


if __name__ == "__main__":
    main()
