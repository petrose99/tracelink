"""Every planted pattern is caught, every lawful lookalike is left alone, and nothing else fires."""

import json
import pathlib
import sys

import pytest
import relate

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from checks.run import run  # noqa: E402
from world.generate import build, write  # noqa: E402


@pytest.fixture(scope="module", params=[7, 11, 23])
def world(request, tmp_path_factory):
    out = tmp_path_factory.mktemp(f"w{request.param}") / "w.rl"
    w = build(request.param)
    write(w, out).close()
    return w.planted, run(relate.connect(str(out)))


def test_planted_hits_caught(world):
    planted, hits = world
    got = {(h["check"], tuple(h["members"])) for h in hits}
    for p in planted:
        if p["role"] == "hit":
            assert (p["check"], tuple(p["members"])) in got, p


def test_lookalikes_left_alone(world):
    planted, hits = world
    got = {(h["check"], tuple(h["members"])) for h in hits}
    for p in planted:
        if p["role"] == "lookalike":
            assert (p["check"], tuple(p["members"])) not in got, p


def test_nothing_else_fires(world):
    planted, hits = world
    want = {(p["check"], tuple(p["members"])) for p in planted if p["role"] == "hit"}
    extra = [h for h in hits if (h["check"], tuple(h["members"])) not in want]
    assert not extra, json.dumps(extra, indent=1)


def test_every_hit_cites_records(world):
    _, hits = world
    for h in hits:
        assert h["refs"] and h["why"]


def test_amounts_group_thousands_but_leave_dates_and_codes():
    from checks.run import amounts
    s = "import HS 6204.62 at 1234.5 XTS; filed on 2025-04-15 leaving 240000 XTS; 316067, 312906 and 309746 XTS; 55% more"
    assert amounts(s) == ("import HS 6204.62 at 1,234.5 XTS; filed on 2025-04-15 leaving 240,000 XTS; "
                          "316,067, 312,906 and 309,746 XTS; 55% more")
