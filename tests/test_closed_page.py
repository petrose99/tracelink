"""sh1 part 6: the closed case page. The re-check carries what the amendment fold and the gone-finding line need
(the record it replaces, where it came from, which check's finding is gone), /api/closed hands it with every re-check
line, and the seal keeps the decisions the "Decisions on this case" fold lists."""

import pathlib
import sys
import threading

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tracelink import recheck as RC  # noqa: E402
from world.generate import build, write  # noqa: E402


def test_closed_case_carries_the_amendment_the_gone_finding_and_the_decisions(monkeypatch, tmp_path):
    import server
    from agent import brief as B
    from tests.test_casecopy import call

    monkeypatch.setattr(B, "config", lambda: None)
    write(build(7), tmp_path / "w.rl").close()
    srv, world = server.serve(tmp_path / "w.rl", 0, quiet=True, office_uri="off", cases_dir=tmp_path / "cases")
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    try:
        ref = "NV-T-047"
        assert call(base, f"/api/case/{ref}/copy", "POST", {})[0] == 200
        assert call(base, f"/api/case/{ref}/brief", "POST", {})[0] == 200
        from tests.test_parts import ready
        ready(base, world, ref)
        st, s = call(base, f"/api/case/{ref}/close", "POST", {"outcome": "explained", "reason": "Shown the agreement"})
        assert st == 200 and s["state"] == "sealed"
        assert "decisions" in s["seal"] and isinstance(s["seal"]["decisions"], list)
        assert RC.main(["--cases", str(tmp_path / "cases"), "--demo"]) == 0
        r = call(base, "/api/closed")[1]["closed"][ref]["recheck"]
        assert r["holds"] is False
        (a,) = [c for c in r["changes"] if c["cause"]]
        assert a["supersedes"] and a["replacement"] == a["supersedes"] + "-A1"
        assert a["source"] == "tax-returns" and a["label"] == "CitReturn"
        assert a["what"].startswith("Elm Minerals amended its company tax return")
        gone = [d for d in r["differences"] if d["what"] == "gone"]
        assert gone and gone[0]["check"] == "R4" and "NV-T-048" in gone[0]["members"]
        assert [h["line"] for h in r["history"]] == [r["line"]]
        # The case page's status call still hands the seal (with its decisions) to the Case closed card.
        cp = call(base, f"/api/case/{ref}/copy")[1]
        assert cp["state"] == "sealed" and cp["seal"]["outcome"]["outcome"] == "explained"
    finally:
        srv.shutdown()
        world.copies.close()


def test_closed_page_hides_next_step_and_shows_the_folds():
    page = (ROOT / "web" / "src" / "pages" / "CasePage.tsx").read_text()
    assert "{!closing.sealed && pc.loaded && (!parted || (inPart(\"decide\") && lookDone)) && lockFor(\"officer\", <NextStep" in page
    assert '"Asked · case closed"' in page and "Gone after an amendment on" in page
    card = (ROOT / "web" / "src" / "pages" / "CloseCase.tsx").read_text()
    assert "The amendment" in card and "Decisions on this case" in card and "After the seal" in card
    copy = (ROOT / "web" / "src" / "pages" / "CaseCopyCard.tsx").read_text()
    assert "Pull it in" in copy and "It was not pulled in:" in copy and "The nine checks on the copy, with" in copy
