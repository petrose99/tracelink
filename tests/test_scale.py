"""The bigger world (--firms N): the demo is unchanged by default, N is exact, and among hundreds of ordinary firms
(groups that trade and declare each other, known shared addresses, foreign owners, firms gone quiet) the nine checks
still catch the planted cases and nothing else."""

import pathlib
import sys

import pytest
import relate

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from checks.run import run  # noqa: E402
from world.generate import BASE_FIRMS, build, noisy, typo, write  # noqa: E402


def test_default_is_the_demo():
    small, same = build(7), build(7, BASE_FIRMS)
    assert small.nodes == same.nodes and small.links == same.links
    assert len(small.nodes["Taxpayer"]) == BASE_FIRMS
    with pytest.raises(ValueError):
        build(7, 10)


def test_bigger_world_keeps_the_demo_inside_it():
    small, big = build(7), build(7, 300)
    assert len(big.nodes["Taxpayer"]) == 300
    assert big.nodes["Taxpayer"][:BASE_FIRMS] == small.nodes["Taxpayer"]
    assert big.planted == small.planted


@pytest.fixture(scope="module", params=[7, 23])
def big(request, tmp_path_factory):
    out = tmp_path_factory.mktemp(f"big{request.param}") / "w.rl"
    w = build(request.param, 600)
    write(w, out).close()
    db = relate.connect(str(out), read_only=True)
    yield w, run(db)
    db.close()


def test_at_scale_only_the_planted_cases_fire(big):
    """Nothing else fires, except (since 4zh) R4's 'one slip of the pen apart' question: two different people with
    near-identical names whose firms trade. It is the rule's lawful lookalike and stays rare."""
    w, hits = big
    got = {(h["check"], tuple(h["members"])) for h in hits}
    want = {(p["check"], tuple(p["members"])) for p in w.planted if p["role"] == "hit"}
    assert want <= got
    extra = [h for h in hits if (h["check"], tuple(h["members"])) not in want]
    assert all(h["check"] == "R4" and "slip of the pen" in h["why"] for h in extra), extra
    assert len(extra) <= 1


def test_the_background_comes_close_to_the_checks(big):
    w, _ = big
    st = w.stats
    for k in ("firms in declared groups (trade over the floor)", "foreign-owned firms, owner declared",
              "firms at a known shared address", "firms gone quiet, tax unpaid", "names misspelt or abbreviated",
              "importers"):
        assert st.get(k, 0) > 0, k
    sectors = {t["sector"] for t in w.nodes["Taxpayer"]}
    assert {"hospitality", "agriculture", "retail"} <= sectors


def test_seasons_show_in_the_payments(big):
    w, _ = big
    retail = {t["id"] for t in w.nodes["Taxpayer"][BASE_FIRMS:] if t["sector"] == "retail"}
    acc = {l[4]: l[2] for l in w.links if l[0] == "HOLDS"}
    months = [0] * 12
    paid_from = {l[2]: acc.get(l[4]) for l in w.links if l[0] == "PAID_FROM"}
    for p in w.nodes["Payment"]:
        if paid_from.get(p["id"]) in retail:
            months[int(p["valueDate"][5:7]) - 1] += 1
    assert months[11] > 1.5 * months[1]          # December busier than February


def test_noisy_names():
    import random
    r = random.Random(1)
    assert typo(r, "Kestrel Trading") != "Kestrel Trading"
    seen = {noisy(r, "Kestrel Trading Ltd") for _ in range(400)}
    assert "Kestrel Trading Ltd" in seen and "KESTREL TRADING LTD" in seen and "Kestrel Trdg Ltd" in seen and len(seen) > 5
