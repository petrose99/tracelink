"""sh1 part 7: the worklist shows open, closed and changed cases. GET /api/waiting compares only the open case copies
with the office (a case with no copy is never compared); a sealed copy is left to the re-check. The page carries the
three Status options, the badges and the "After a case is decided" strip (showcase-ux.md §3, §4.1)."""

import pathlib
import sys
import threading

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from tracelink import recheck as RC  # noqa: E402
from world import corrections as K  # noqa: E402
from world.generate import build  # noqa: E402

DEMO = ROOT / "data" / "demo.rl"


def test_waiting_lists_only_open_copies_with_something_new(tmp_path):
    import server
    from test_casecopy import call
    stage = {a["id"]: a for a in K.corrections(build(7, registers=True), 7)}
    cases = tmp_path / "cases"
    srv, world = server.serve(DEMO, 0, quiet=True, cases_dir=cases)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    def waiting():
        st, b = call(base, "/api/waiting")
        return st, b["waiting"]

    try:
        assert waiting() == (200, {})                                        # no copy: nothing compared
        assert call(base, "/api/case/NV-T-043/copy", "POST", {})[0] == 200
        assert call(base, "/api/case/NV-T-061/copy", "POST", {})[0] == 200
        assert waiting() == (200, {})                                        # copies, nothing new yet
        db = RC.open_store(cases)
        try:
            RC.write(db, [stage["AMD-7-010"]])                               # corrects a record in NV-T-043's copy
        finally:
            db.close()
        assert waiting() == (200, {"NV-T-043": 1})
        assert call(base, "/api/case/NV-T-043/pull", "POST", {})[0] == 200
        assert waiting() == (200, {})
        assert world.copies.open_copies() == ["NV-T-043", "NV-T-061"]
    finally:
        srv.shutdown()
        world.copies.close()


def test_worklist_page_has_the_statuses_badges_and_second_strip():
    page = (ROOT / "web" / "src" / "pages" / "Worklist.tsx").read_text()
    for s in ('closed: "Closed"', 'back: "Back with you: no longer holds"', 'changes: "New records since the copy"',
              "After a case is decided", "A closed case that came back", "`Closed · ${c.outcomeLabel}`",
              'badge outline">New records since the copy'):
        assert s in page, s
    css = (ROOT / "web" / "src" / "styles.css").read_text()
    assert ".closed-status { color: var(--ink); }" in css       # closed reads in plain ink; green is for Still holds
    assert "waitingCases" in (ROOT / "web" / "src" / "data.ts").read_text()
