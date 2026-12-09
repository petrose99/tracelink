"""sh1 part 8: the demo's starting state on a fresh start (showcase-ux.md §2). On an empty cases folder the setup drives
the server's own functions: NV-T-048 closed and back ("No longer holds"), NV-T-067 closed and still holding, NV-T-044
open with one change waiting, every other case untouched, everything marked `madeBy: "demo setup"`."""

import json
import os
import pathlib
import sys
import threading

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from tracelink import demo_state as Demo  # noqa: E402
from tracelink import verify_case as V  # noqa: E402

DEMO = ROOT / "data" / "demo.rl"


def test_fresh_start_has_the_closed_the_returned_and_the_waiting_case(tmp_path, monkeypatch):
    import server
    from test_casecopy import call
    monkeypatch.setenv("LLM_API_KEY", "set-but-never-called")       # the setup briefs offline whatever key is set
    cases = tmp_path / "cases"
    assert Demo.is_empty(cases)
    srv, world = server.serve(DEMO, 0, quiet=True, cases_dir=cases, office_uri="off")
    try:
        state = Demo.run(world, say=lambda *_: None)
        assert os.environ["LLM_API_KEY"] == "set-but-never-called"  # the key is put back
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{srv.server_address[1]}"

        st, closed = call(base, "/api/closed")
        closed = closed["closed"]
        assert st == 200 and sorted(closed) == ["NV-T-048", "NV-T-067"]
        assert closed["NV-T-048"]["outcome"] == "request-sent" and closed["NV-T-048"]["letterSent"] is True
        assert closed["NV-T-048"]["recheck"]["holds"] is False
        assert "Elm Minerals" in closed["NV-T-048"]["recheck"]["line"]
        assert closed["NV-T-067"]["outcome"] == "explained" and closed["NV-T-067"]["recheck"]["holds"] is True
        assert all(c["madeBy"] == "demo setup" and c["officer"] == "Ben Okoro, officer" for c in closed.values())

        assert call(base, "/api/waiting")[1]["waiting"] == {"NV-T-044": 1}
        for ref, want in (("NV-T-048", "sealed"), ("NV-T-067", "sealed"), ("NV-T-044", "open"),
                          ("NV-T-061", "none"), ("NV-T-047", "none")):
            st, cp = call(base, f"/api/case/{ref}/copy")
            assert cp["state"] == want, ref
            assert cp.get("madeBy") == ("demo setup" if want != "none" else None)

        # Every ledger line is marked; the briefs were written offline; the batch is dated the day it ran.
        lines = [json.loads(x) for x in (cases / "ledger.jsonl").read_text().splitlines()]
        assert {e["decision"] for e in lines} == {"letter", "close", "recheck", "part"}
        assert all(e["madeBy"] == "demo setup" for e in lines)
        for ref in ("NV-T-048", "NV-T-067"):
            assert json.loads((cases / f"{ref}.brief.json").read_text())["brief"]["mode"] == "offline"
        kept = Demo.read(cases)
        assert kept["batchDated"] == state["batchDated"] and kept["quiet"] == []
        assert sorted(kept["rechecked"]) == ["NV-T-048", "NV-T-067"]

        # The sealed files are an officer's would be: verify_case gives the same result.
        st, v = call(base, "/api/case/NV-T-048/verify", "POST", {})
        assert st == 200 and v["ok"] is True

        with pytest.raises(RuntimeError, match="already holds case files"):
            Demo.run(world, say=lambda *_: None)                  # never over an officer's (or an earlier) state
    finally:
        srv.shutdown()
        world.close()


def test_fresh_demo_moves_the_folder_aside(tmp_path):
    cases = tmp_path / "cases"
    assert Demo.move_aside(cases) is None
    cases.mkdir()
    assert Demo.is_empty(cases)
    (cases / "NV-T-048.info.json").write_text("{}")
    assert not Demo.is_empty(cases)
    to = Demo.move_aside(cases)
    assert not cases.exists() and (to / "NV-T-048.info.json").is_file() and to.name.startswith("cases.old-")


def test_server_runs_the_setup_only_on_an_empty_folder_and_page_marks_it():
    src = (ROOT / "server.py").read_text()
    for s in ("--fresh-demo", "--no-demo-state", "Demo.is_empty(cases)", "Demo.run(world)"):
        assert s in src, s
    page = (ROOT / "web" / "src" / "pages" / "CloseCase.tsx").read_text()
    assert "Made by the demo setup when this server first started." in page
    assert V.DEMO_LETTER in (ROOT / "tracelink" / "verify_case.py").read_text()
