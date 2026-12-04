"""python -m tracelink.selfcheck: ready on the demo and on other seeds, and says why when it is not."""

import json
import pathlib
import subprocess
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tracelink import selfcheck  # noqa: E402
from world.generate import build, write  # noqa: E402


@pytest.fixture(scope="module")
def world11(tmp_path_factory):
    out = tmp_path_factory.mktemp("sc") / "w11.rl"
    write(build(11), out).close()
    return out


def test_demo_store_is_ready():
    r = selfcheck.selfcheck(ROOT / "data" / "demo.rl", 7)
    assert r["ready"], r["problems"]
    assert (r["caught"], r["planted"]) == (9, 9)
    assert (r["lookalikesLeftAlone"], r["lookalikes"]) == (9, 9)
    assert r["otherFlags"] == 0
    assert [c["check"] for c in r["checks"]] == [f"R{i}" for i in range(1, 10)]
    assert all(c["ok"] and c["caught"] for c in r["checks"])
    steps = {s["step"]: s for s in r["steps"]}
    assert steps["writes refused"]["ok"]
    assert steps["cited records"]["found"] == steps["cited records"]["records"] > 0
    assert steps["open"]["nodes"] == 1745 and steps["open"]["links"] == 1993


def test_other_seed_ready_and_wrong_seed_reported(world11):
    assert selfcheck.selfcheck(world11, 11)["ready"]
    r = selfcheck.selfcheck(world11, 7)
    assert not r["ready"]
    assert any("not the seed-7 world" in p for p in r["problems"])
    assert not any("missed" in p for p in r["problems"]), "a wrong seed must not be reported as missed cases"


def test_missed_case_is_reported(world11, monkeypatch):
    # The same store, but the answer key also expects a case nobody planted: the check must say it was missed.
    real = selfcheck.expected

    def more(seed, firms, **kw):
        fp, planted = real(seed, firms, **kw)
        return fp, planted + [{"check": "R5", "members": ["NV-T-001", "NV-T-002"], "role": "hit", "note": "x"}]

    monkeypatch.setattr(selfcheck, "expected", more)
    r = selfcheck.selfcheck(world11, 11)
    assert not r["ready"]
    assert "R5 missed its planted case NV-T-001 + NV-T-002" in r["problems"]
    assert next(c for c in r["checks"] if c["check"] == "R5")["ok"] is False


def test_command_prints_ready_and_exit_codes(tmp_path):
    py = sys.executable
    p = subprocess.run([py, "-m", "tracelink.selfcheck"], cwd=ROOT, capture_output=True, text=True, timeout=120)
    assert p.returncode == 0, p.stdout + p.stderr
    last = p.stdout.strip().splitlines()[-1]
    assert last.startswith("ready · nine checks in ")
    assert "caught NV-T-047 + NV-T-048" in p.stdout
    j = subprocess.run([py, "-m", "tracelink.selfcheck", "--json"], cwd=ROOT, capture_output=True, text=True, timeout=120)
    assert json.loads(j.stdout)["ready"] is True
    gone = subprocess.run([py, "-m", "tracelink.selfcheck", str(tmp_path / "none.rl")], cwd=ROOT,
                          capture_output=True, text=True, timeout=60)
    assert gone.returncode == 1 and gone.stdout.startswith("NOT ready: no store")


def test_selfcheck_never_reads_the_answer_file():
    src = (ROOT / "tracelink" / "selfcheck.py").read_text()
    assert "planted.json" not in src
