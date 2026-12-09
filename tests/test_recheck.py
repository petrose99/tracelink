"""Sealed cases that re-check themselves (step rc1): the corrections stage, the re-check, and its ledger lines."""

import json
import pathlib
import re
import shutil

import pytest
import relate

from checks import run as checks
from tracelink import casecopy as C
from tracelink import dump as D
from tracelink import recheck as RC
from tracelink import review as R
from world import corrections as K
from world.generate import build, write_into

ROOT = pathlib.Path(__file__).resolve().parents[1]
DEMO = ROOT / "data" / "demo.rl"


def shape(hits, swaps=None):
    """Each finding as (check, firms, value, why, refs), new records named as the ones they replaced."""
    swaps = swaps or {}
    out = []
    for h in hits:
        why = h["why"]
        for new, old in swaps.items():
            why = why.replace(new, old)
        out.append((h["check"], tuple(h["members"]), round(h["value"], 2), why,
                    tuple(sorted(swaps.get(x, x) for x in h["refs"]))))
    return sorted(out)


def amended_hits(db, amds):
    nodes, links = RC.graph_rows(db)
    nodes, links, done = K.apply_all(nodes, links, amds)
    mem = relate.connect(":memory:")
    try:
        C.load(mem, D.build(nodes, links))
        return checks.run(mem), done
    finally:
        mem.close()


def test_stage_is_seeded_and_has_every_kind():
    w = build(7, registers=True)
    a, b = K.corrections(w, 7), K.corrections(build(7, registers=True), 7)
    assert a == b
    assert {x["kind"] for x in a} == set(K.KINDS)
    assert len({x["id"] for x in a}) == len(a) and len({x["supersedes"] for x in a}) == len(a)
    assert all(x["on"] > "2025-12-31" for x in a)       # after the year the checks read
    planted = {m for p in w.planted for m in p["members"]}
    assert any(set(re.findall(r"NV-T-\d+", x["supersedes"])) & planted or x["kind"] != "corrected-director"
               for x in a)


def test_changed_properties_are_not_read_by_any_check():
    """What the stage changes (beyond the record's new id) is no property a check reads: no planted case can move."""
    text = "\n".join(checks.load(i)[2] for i in checks.IDS)
    changed = {k for x in K.corrections(build(7, registers=True), 7) for k in x["set"]}
    assert changed and not [k for k in changed if re.search(r"\." + k + r"\b", text)]


def test_stage_changes_no_planted_case_on_the_demo_world():
    db = relate.connect(str(DEMO), read_only=True)
    try:
        before = checks.run(db)
        amds = K.corrections(build(7, registers=True), 7)
        after, done = amended_hits(db, amds)
    finally:
        db.close()
    assert len(done) == len(amds)
    assert shape(after, {a["replacement"]: a["supersedes"] for a in amds}) == shape(before)


def test_stage_changes_no_blind_plant():
    from world.blind.plants_a import plant

    w = build(201, 400)
    key = plant(w, 201)
    amds = K.corrections(w, 201, per_kind=4, focus=[m for k in key for m in k["members"]])
    db = relate.connect(":memory:")
    try:
        write_into(db, w)
        before = checks.run(db)
        after, done = amended_hits(db, amds)
    finally:
        db.close()
    assert len(done) == len(amds)
    touched = {m for k in key for m in k["members"]} & {m for h in before for m in h["members"]}
    assert touched                                      # the stage did land on firms the blind plants put on the list
    assert shape(after, {a["replacement"]: a["supersedes"] for a in amds}) == shape(before)


def test_apply_replaces_the_record_and_renames_every_mention():
    nodes = [{"labels": ["Taxpayer"], "props": {"id": "T1", "label": "A"}},
             {"labels": ["Person"], "props": {"id": "P1", "label": "P"}},
             {"labels": ["BankAccount"], "props": {"id": "ACC-1", "bankBic": "X"}}]
    links = [{"s": "T1", "al": ["Taxpayer"], "type": "HOLDS", "props": {"sourcePk": "bank-registry:ACC-1"}, "e": "ACC-1",
              "bl": ["BankAccount"]},
             {"s": "P1", "al": ["Person"], "type": "DIRECTS", "props": {"sourcePk": "reg:T1:P1", "validFrom": "2020-01-01"},
              "e": "T1", "bl": ["Taxpayer"]},
             {"s": "T1", "al": ["Taxpayer"], "type": "SHARES_DIRECTOR",
              "props": {"evidenceIds": ["reg:T1:P1", "x"], "via": "ACC-1"}, "e": "T1", "bl": ["Taxpayer"]}]
    acc = {"id": "a1", "record": "node", "label": "BankAccount", "supersedes": "ACC-1", "replacement": "ACC-1-M1",
           "set": {"bankBic": "Y"}, "on": "2026-02-01"}
    row = {"id": "a2", "record": "link", "label": "DIRECTS", "supersedes": "reg:T1:P1", "replacement": "reg:T1:P1:C1",
           "set": {"validFrom": "2019-12-01"}, "on": "2026-02-02"}
    n2, l2, done = K.apply_all(nodes, links, [row, acc])
    assert done == ["a1", "a2"]
    a = next(n for n in n2 if "BankAccount" in n["labels"])["props"]
    assert a == {"id": "ACC-1-M1", "bankBic": "Y", "supersedes": "ACC-1", "amendedOn": "2026-02-01"}
    assert l2[0]["e"] == "ACC-1-M1" and l2[2]["props"]["via"] == "ACC-1-M1"
    assert l2[1]["props"]["sourcePk"] == "reg:T1:P1:C1" and l2[1]["props"]["validFrom"] == "2019-12-01"
    assert l2[2]["props"]["evidenceIds"] == ["reg:T1:P1:C1", "x"]
    assert nodes[2]["props"]["id"] == "ACC-1"         # the input is not changed
    _, _, none = K.apply_all(nodes, links, [{**acc, "supersedes": "ACC-9"}])
    assert none == []


def test_amendments_round_trip_through_a_store(tmp_path):
    amds = K.corrections(build(7, registers=True), 7)[:3]
    db = RC.open_store(tmp_path)
    try:
        RC.write(db, amds)
        RC.write(db, amds)                              # idempotent
        assert len(RC.rows_of(db, "MATCH (a:Amendment) RETURN a.id AS id")) == 3
        got = RC.amendments_for(db, {amds[1]["supersedes"], "nothing"})
    finally:
        db.close()
    assert got == [{k: v for k, v in amds[1].items() if k != "adds"} | {"adds": []}]


@pytest.fixture(scope="module")
def sealed_demo(tmp_path_factory):
    """Every firm on the demo worklist copied out of data/demo.rl and sealed (as closing does)."""
    folder = tmp_path_factory.mktemp("sealed")
    src = relate.connect(str(DEMO), read_only=True)
    try:
        hits = checks.run(src)
        refs = sorted({m for h in hits for m in h["members"]})
        for ref in refs:
            cc = C.CaseCopy(ref, folder)
            cc.make(src, "demo file", hits)
            cc.seal()
            cc.close()
    finally:
        src.close()
    return folder, refs


def _shas(folder):
    return {p.name: C.sha256(p) for p in sorted(folder.glob("NV-T-*"))}


def test_only_cases_resting_on_an_amended_record_come_back(sealed_demo, tmp_path):
    src, refs = sealed_demo
    folder = tmp_path / "cases"
    shutil.copytree(src, folder)
    before = _shas(folder)
    stage = K.corrections(build(7, registers=True), 7)
    demo = RC.demo_amendment(folder)
    assert demo is not None and {demo["case"], demo["adds"][0]["to"]} <= set(refs)
    ledger = R.Ledger(folder / "ledger.jsonl")
    db = RC.open_store(folder)
    try:
        RC.write(db, stage + [demo])
        out = RC.run(folder, db, ledger)
        again = RC.run(folder, db, ledger)
    finally:
        db.close()
    every = {a["supersedes"] for a in stage + [demo]}
    rests = {ref for ref in refs
             if RC.keys_of(json.loads((folder / f"{ref}.json").read_text())) & every}
    checked = {r["case"] for r in out["checked"]}
    assert checked == rests and set(out["quiet"]) == set(refs) - rests
    assert rests and set(out["quiet"])                 # some come back, some stay quiet
    back = {r["case"] for r in out["checked"] if not r["holds"]}
    assert back == {demo["case"], demo["adds"][0]["to"]}                               # only the case the demo amendment answers, and its partner
    for r in out["checked"]:
        if r["holds"]:
            assert r["line"].startswith("Still holds after ")
        else:
            assert r["line"].startswith("No longer holds: ") and "is gone" in r["line"] and "February 2026" in r["line"]
            assert "NV-" not in r["line"].split(",", 1)[1]      # names firms by name, not by id
    assert again["checked"] == [] and set(again["skipped"]) == rests       # not run twice on the same amendments
    lines = [e for e in ledger.entries() if e["decision"] == "recheck"]
    assert len(lines) == len(rests)
    assert RC.latest(ledger.entries())[sorted(back)[0]]["holds"] is False
    assert _shas(folder) == before                     # the sealed files are never changed


def test_blind_world_sealed_cases_untouched_stay_quiet(tmp_path):
    from world.blind.plants_a import plant

    w = build(202, 400)
    key = plant(w, 202)
    members = sorted({m for k in key if k["role"] == "scheme" for m in k["members"]})
    db = relate.connect(":memory:")
    try:
        write_into(db, w)
        hits = checks.run(db)
        flagged = sorted({m for h in hits for m in h["members"]} & set(members))[:6]
        for ref in flagged:
            cc = C.CaseCopy(ref, tmp_path)
            cc.make(db, "blind world", hits)
            cc.seal()
            cc.close()
    finally:
        db.close()
    amds = K.corrections(w, 202, per_kind=6, focus=flagged[:2])
    store = RC.open_store(tmp_path)
    try:
        RC.write(store, amds)
        out = RC.run(tmp_path, store, None)
    finally:
        store.close()
    every = {a["supersedes"] for a in amds}
    for ref in flagged:
        rests = bool(RC.keys_of(json.loads((tmp_path / f"{ref}.json").read_text())) & every)
        assert (ref in out["quiet"]) == (not rests)
    assert all(r["holds"] for r in out["checked"])     # the stage alone changes no finding


def test_server_shows_the_recheck_on_the_closed_case(monkeypatch, tmp_path):
    """Close NV-T-047 through the server, amend its company tax return (the demo path), re-check: /api/closed says
    it no longer holds, with the reason; the worklist and the case page read it from there."""
    import threading

    import server
    from agent import brief as B
    from tests.test_casecopy import call
    from world.generate import write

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
        assert call(base, "/api/closed")[1]["closed"][ref]["recheck"] is None
        folder = tmp_path / "cases"
        assert RC.main(["--cases", str(folder), "--demo"]) == 0
        c = call(base, "/api/closed")[1]["closed"][ref]["recheck"]
        assert c["holds"] is False and c["line"].startswith("No longer holds: Elm Minerals amended its company tax")
        assert "with Zephyr Pharma is gone" in c["line"]
        assert json.loads((folder / f"{ref}.seal.json").read_text())["sealSha256"] == s["seal"]["sealSha256"]
    finally:
        srv.shutdown()
        world.copies.close()
    page = (ROOT / "web" / "src" / "pages" / "Worklist.tsx").read_text()
    assert '"No longer holds"' in page and '"Still holds"' in page
