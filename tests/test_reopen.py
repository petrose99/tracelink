"""ro2: a sealed case that came back is opened again as a second review. The demo state closes NV-T-048 and an
amendment answers it ("No longer holds"); the officer opens a second review, a new copy made from the office store as
it is now (the amendment included) under its own file name. The first review's files are never written again and
verify_case still passes on them; the second review closes with its own seal, which names the first."""

import hashlib
import json
import pathlib
import sys
import threading

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from tracelink import casecopy as C  # noqa: E402
from tracelink import demo_state as Demo  # noqa: E402
from tracelink import recheck as Recheck  # noqa: E402

DEMO = ROOT / "data" / "demo.rl"
FIRST = ("NV-T-048.rl", "NV-T-048.json", "NV-T-048.seal.json", "NV-T-048.info.json")


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def test_stems():
    assert C.stem("NV-T-048") == "NV-T-048" and C.stem("NV-T-048", 2) == "NV-T-048.r2"
    assert C.split_stem("NV-T-048") == ("NV-T-048", 1)
    assert C.split_stem("NV-T-048.r2") == ("NV-T-048", 2) and C.split_stem("NV-T-048.r12") == ("NV-T-048", 12)
    lines = [{"case": "A", "decision": "part"}, {"case": "B", "decision": "part"}, {"case": "A", "decision": "close"},
             {"case": "A", "decision": "reopen"}, {"case": "A", "decision": "part"}]
    assert C.this_review(lines, "A") == lines[3:]
    assert C.this_review(lines, "B") == [lines[1]]


@pytest.fixture(scope="module")
def demo(tmp_path_factory):
    import server
    mp = pytest.MonkeyPatch()
    mp.setenv("LLM_API_KEY", "")
    cases = tmp_path_factory.mktemp("ro2") / "cases"
    srv, world = server.serve(DEMO, 0, quiet=True, cases_dir=cases, office_uri="off")
    try:
        Demo.run(world, say=lambda *_: None)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        yield f"http://127.0.0.1:{srv.server_address[1]}", world, cases
    finally:
        srv.shutdown()
        world.close()
        mp.undo()


def test_second_review(demo):
    from test_casecopy import call
    base, world, cases = demo
    before = {f: sha(cases / f) for f in FIRST}
    first_seal = json.loads((cases / "NV-T-048.seal.json").read_text())

    # Refused: as the analyst, on a case that still holds, on a case with no copy.
    st, b = call(base, "/api/case/NV-T-048/reopen", "POST", {"as": "analyst"})
    assert st == 403 and "officer" in b["error"]
    st, b = call(base, "/api/case/NV-T-067/reopen", "POST", {"as": "officer"})
    assert st == 409 and "still holds" in b["error"]
    st, b = call(base, "/api/case/NV-T-061/reopen", "POST", {"as": "officer"})
    assert st == 409

    st, b = call(base, "/api/case/NV-T-048/reopen", "POST", {"as": "officer"})
    assert st == 200, b
    assert b["state"] == "open" and b["review"] == 2 and b["file"].endswith("NV-T-048.r2.rl")
    assert b["reopened"]["after"]["sealSha256"] == first_seal["sealSha256"]
    assert b["reopened"]["officer"] == "Ben Okoro, officer" and "Elm Minerals" in b["reopened"]["why"]
    assert (cases / "NV-T-048.r2.rl").is_file() and (cases / "NV-T-048.r2.reopen.json").is_file()
    # The new copy is the office as it is now: the amendment is in it, so the common-director finding is gone.
    info = json.loads((cases / "NV-T-048.r2.info.json").read_text())
    assert info["amendmentsApplied"] and info["review"] == 2
    assert world.copies.run("NV-T-048", lambda db: [dict(r) for r in db.execute(
        "MATCH (c:CaseCopy) RETURN c.review AS n, c.follows AS f")]) == [{"n": 2, "f": first_seal["sealSha256"]}]

    # Not twice: the second review is open.
    st, b = call(base, "/api/case/NV-T-048/reopen", "POST", {"as": "officer"})
    assert st == 409

    # The first review is untouched and still checks out.
    assert {f: sha(cases / f) for f in FIRST} == before
    st, v = call(base, "/api/case/NV-T-048/verify", "POST", {"review": 1})
    assert st == 200 and v["ok"] is True, v

    # The ledger says who, when, why and which seal; the worklist sees an open case in its second review.
    lines = [json.loads(x) for x in (cases / "ledger.jsonl").read_text().splitlines()]
    ro = [e for e in lines if e["decision"] == "reopen"]
    assert len(ro) == 1 and ro[0]["follows"] == first_seal["sealSha256"] and ro[0]["review"] == 2
    assert "NV-T-048" not in call(base, "/api/closed")[1]["closed"]
    parts = call(base, "/api/parts")[1]["parts"]
    assert parts["NV-T-048"]["review"] == 2 and parts["NV-T-048"]["part"] in ("prepare", "decide")
    st, part = call(base, "/api/case/NV-T-048/part")
    assert st == 200 and part["copy"] == "open" and part["closed"] is None
    assert all(m["at"] >= ro[0]["at"] for m in part["moves"])      # the first review's moves stay with it
    st, rv = call(base, "/api/case/NV-T-048/reviews")
    assert st == 200 and rv["review"] == 2 and [r["review"] for r in rv["earlier"]] == [1]
    assert rv["earlier"][0]["closed"]["outcome"] == "request-sent"
    assert rv["earlier"][0]["rechecks"][-1]["holds"] is False

    # A re-check run now leaves the first review alone: the second review answered it.
    assert [s["case"] for s, _ in Recheck.sealed(cases)].count("NV-T-048") == 0

    # The second review closes like any case, with its own seal that names the first.
    if part["part"] == "prepare":
        assert call(base, "/api/case/NV-T-048/part", "POST", {"as": "analyst", "action": "handover",
                                                              "wrong": Demo.HANDOVER_LINE})[0] == 200
    st, b = call(base, "/api/case/NV-T-048/part", "POST", {"as": "officer", "action": "firstlook",
                                                           "seen": world._refs("NV-T-048")[:1]})
    assert st == 200, b
    st, b = call(base, "/api/case/NV-T-048/close", "POST", {"as": "officer", "outcome": "no-risk",
                                                            "reason": "The amended return declares the related party",
                                                            "seen": world._refs("NV-T-048")[:1]})
    assert st == 200, b
    seal2 = json.loads((cases / "NV-T-048.r2.seal.json").read_text())
    assert seal2["review"] == 2 and seal2["follows"]["sealSha256"] == first_seal["sealSha256"]
    assert seal2["file"] == "NV-T-048.r2.rl" and seal2["case"] == "NV-T-048"
    assert all(d["at"] >= ro[0]["at"] for d in seal2["decisions"])
    assert {f: sha(cases / f) for f in FIRST} == before
    st, v = call(base, "/api/case/NV-T-048/verify", "POST", {})
    assert st == 200 and v["ok"] is True, v
    closed = call(base, "/api/closed")[1]["closed"]["NV-T-048"]
    assert closed["outcome"] == "no-risk" and closed["recheck"] is None and closed["review"] == 2
    assert [s["case"] for s, _ in Recheck.sealed(cases)].count("NV-T-048") == 1
