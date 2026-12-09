""""Check this case again" on a closed case (sh1 part 5): POST /api/case/<ref>/verify runs the same code as
`python -m tracelink.verify_case cases/<ref>.seal.json --expect <seal fingerprint>`, and {altered: true} checks the
shipped altered demo copy, which fails ("See a check fail")."""

import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tracelink import verify_case as V  # noqa: E402
from tests.test_casecopy import call  # noqa: E402
from tests.test_parts import ready  # noqa: E402
from tests.test_review import site  # noqa: E402,F401


def _quiet(world):
    return next(t for t in sorted(world.cases.taxpayers) if not any(t in h["members"] for h in world.cases.hits))


def test_check_this_case_again_gives_the_officers_result_then_a_difference_once_the_export_is_altered(site):
    base, world, folder = site
    ref = _quiet(world)
    assert call(base, f"/api/case/{ref}/verify", "POST", {})[0] == 409            # no copy: nothing sealed
    assert call(base, f"/api/case/{ref}/copy", "POST", {})[0] == 200
    assert call(base, f"/api/case/{ref}/verify", "POST", {})[0] == 409            # open: not sealed yet
    ready(base, world, ref)
    st, s = call(base, f"/api/case/{ref}/close", "POST", {"outcome": "explained", "reason": "Nothing to ask"})
    assert st == 200
    fp = s["seal"]["sealSha256"]
    st, r = call(base, f"/api/case/{ref}/verify", "POST", {})
    assert st == 200 and r["ok"] is True and r["problems"] == [], r
    assert r["seal"] == fp and r["case"] == ref and r["found"] == []
    assert r["command"].startswith("python -m tracelink.verify_case ")
    assert r["command"].endswith(f"{ref}.seal.json --expect {fp}")
    assert any(x.startswith("matches    fingerprint you were given") for x in r["lines"])
    assert any("nine checks again on the plain export: same result" in x for x in r["lines"])
    # the same answer as the terminal command
    assert V.verify(folder / f"{ref}.seal.json", fp)["lines"] == r["lines"]
    # someone changes the plain export after the seal: the check says so, it does not crash
    ex = folder / f"{ref}.json"
    ex.write_text(ex.read_text().replace("}", "} ", 1))
    st, r = call(base, f"/api/case/{ref}/verify", "POST", {})
    assert st == 200 and r["ok"] is False and any(p.startswith("plain export:") for p in r["problems"])


def test_see_a_check_fail_checks_the_shipped_altered_copy(site):
    base, world, folder = site
    st, r = call(base, "/api/case/NV-T-047/verify", "POST", {"altered": True})
    assert st == 200 and r["ok"] is False and r["altered"] is True
    assert any(p.startswith("plain export:") for p in r["problems"])
    assert any(p.startswith("nine checks again on the plain export") for p in r["problems"])
    assert [h["check"] for h in r["found"]] == [h["check"] for h in json.loads(
        (V.DEMO / "NV-T-047-altered" / "NV-T-047.seal.json").read_text())["result"]]
    assert "NV-T-047-altered/NV-T-047.seal.json" in r["command"] and "--expect" not in r["command"]


def test_verify_refuses_what_is_not_a_firm(site):
    base, world, folder = site
    assert call(base, "/api/case/../etc/verify", "POST", {})[0] in (400, 404, 405)
