"""Step 4zu part 0: the mess real registers have (world/registers.py). The stage only adds records; the nine checks
find the same as before; each duplicate director entry hides exactly the finding it was placed to hide until the two
entries are merged; namesakes and the other duplicates change nothing. All of it is a self-test, not evidence."""

import pathlib
import sys

import pytest
import relate

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from checks.run import run  # noqa: E402
from tracelink.guesses import apply  # noqa: E402
from world.generate import build, name_keys, write  # noqa: E402


@pytest.mark.parametrize("seed,firms", [(7, None), (23, 600)])
def test_adds_records_and_changes_none(seed, firms):
    old, new = build(seed, firms), build(seed, firms, registers=True)
    for k, rows in old.nodes.items():
        assert new.nodes[k][:len(rows)] == rows, k
    assert new.links[:len(old.links)] == old.links
    assert len(new.nodes["Person"]) > len(old.nodes["Person"]) and old.linkage == []
    again = build(seed, firms, registers=True)
    assert again.nodes == new.nodes and again.links == new.links and again.linkage == new.linkage


def _hits(db):
    return {(h["check"], tuple(h["members"])) for h in run(db)}


@pytest.fixture(scope="module")
def demo(tmp_path_factory):
    d = tmp_path_factory.mktemp("reg")
    old, new = build(7), build(7, registers=True)
    write(old, d / "old.rl").close()
    write(new, d / "new.rl").close()
    return d, new


def test_the_checks_find_the_same(demo):
    d, _ = demo
    dbs = [relate.connect(str(d / f), read_only=True) for f in ("old.rl", "new.rl")]
    try:
        assert _hits(dbs[0]) == _hits(dbs[1])
    finally:
        for db in dbs:
            db.close()


def test_what_the_stage_adds(demo):
    _, w = demo
    kinds = [x["kind"] for x in w.linkage]
    assert kinds.count("same_person") == 4 and kinds.count("namesake") == 2 and kinds.count("unkeyed_payee") == 4
    assert {x["check"] for x in w.linkage if x["kind"] == "hidden_pair"} == {"R4", "R8"}
    label = {p["id"]: p["label"] for p in w.nodes["Person"]}
    for x in w.linkage:
        if x["kind"] == "same_person":        # more than one slip of the pen apart: R4's SAME_NAME cannot join them
            a, b = (name_keys(label[i]) for i in x["ids"])
            assert label[x["ids"][0]] != label[x["ids"][1]] and not set(a) & set(b), x
        if x["kind"] == "namesake":
            assert label[x["ids"][0]] == label[x["ids"][1]]
    holders = {l[4] for l in w.links if l[0] == "HOLDS"}
    accs = {a["id"]: a for a in w.nodes["BankAccount"]}
    for x in w.linkage:
        if x["kind"] == "unkeyed_payee":
            assert x["ids"][1] not in holders and accs[x["ids"][1]]["holderName"]
    lives = {l[2] for l in w.links if l[0] == "LIVES_AT"}
    assert lives == {p["id"] for p in w.nodes["Person"]}


def test_merging_shows_what_each_entry_hid(demo, tmp_path):
    d, w = demo
    hidden = {tuple(x["via"]): (x["check"], tuple(x["members"])) for x in w.linkage if x["kind"] == "hidden_pair"}
    for x in w.linkage:
        if x["kind"] not in ("same_person", "namesake"):
            continue
        out = tmp_path / f"{x['ids'][1]}.rl"
        write(w, out).close()
        db = relate.connect(str(out))
        try:
            before = _hits(db)
            apply(db, {"kind": "same", "a": x["ids"][0], "b": x["ids"][1]})
            after = _hits(db)
        finally:
            db.close()
        assert before <= after
        want = {hidden[tuple(x["ids"])]} if tuple(x["ids"]) in hidden else set()
        assert after - before == want, x
