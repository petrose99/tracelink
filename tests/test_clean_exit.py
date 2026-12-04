"""World.close() closes every Relate connection on its own thread, so a script that builds a World (the static-site
build, the self-check) exits without the pyo3 'interpreter is not initialized' panic (4z)."""
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]


def test_world_close_exits_quietly(tmp_path):
    code = ("import sys; sys.path.insert(0, '.'); import server; "
            f"w = server.World('data/demo.rl', cases_dir={str(tmp_path)!r}); w.close(); print('closed')")
    r = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True, timeout=300)
    assert r.returncode == 0, r.stderr
    assert "closed" in r.stdout
    assert "panicked" not in r.stderr and "Exception ignored" not in r.stderr, r.stderr
