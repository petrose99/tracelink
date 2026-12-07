"""Tracelink's model in Relate's own ontology feature (tm1 part 3): the document is generated from the model, data/demo.rl
and every case copy carry it, Relate refuses one bad write of each enforced kind on a store opened without the preview
switch, the seal records the version and verify_case reads it back. Key off; no model calls."""

import json
import os
import pathlib
import re
import shutil
import subprocess

import pytest
import relate

from checks import run as checks
from tracelink import casecopy as C
from tracelink import ontology as O
from tracelink import verify_case as V

ROOT = pathlib.Path(__file__).resolve().parents[1]
DEMO = ROOT / "data" / "demo.rl"
MULTI = ["DISCLOSES_RELATED", "HOLDS", "MAY_BE_SAME", "RESOLVES", "SUPERSEDES", "SUPPLIED_BY"]

# One write of each kind Relate enforces, on the demo world, each with the start of Relate's refusal.
BAD = {
    "a record without its key": ("CREATE (:Taxpayer {label: 'X', regDate: date('2020-01-01'), sector: 'food', "
                                 "status: 'active'})", "id_Taxpayer_key"),
    "a second record with the same key": ("MATCH (t:Taxpayer) WITH t LIMIT 1 CREATE (:Taxpayer {id: t.id, label: 'X', "
                                          "regDate: date('2020-01-01'), sector: 'food', status: 'active'})", "uniqueness"),
    "a required field missing": ("CREATE (:Taxpayer {id: 'NV-T-X1', label: 'X', sector: 'food', status: 'active'})",
                                 "requires properties"),
    "a value of the wrong type": ("MATCH (t:Taxpayer) WITH t LIMIT 1 SET t.regDate = 42", "property type"),
    "a VAT return without the Return label": ("CREATE (:VatReturn {id: 'RET-X1', filedAt: date('2025-01-01'), "
                                              "kind: 'VatReturn', period: 202501, tax: 'VAT'})", "must also have label Return"),
    "a link with the wrong end": ("MATCH (p:Person), (a:Address) WITH p, a LIMIT 1 CREATE (p)-[:DIRECTS {sourcePk: 'x', "
                                  "status: 'observed', validFrom: date('2020-01-01')}]->(a)", "expected Taxpayer"),
    "a link missing a required field": ("MATCH (p:Person), (t:Taxpayer) WITH p, t LIMIT 1 CREATE (p)-[:DIRECTS "
                                        "{sourcePk: 'x', validFrom: date('2020-01-01')}]->(t)", "requires properties"),
}

# What the app's case work writes and Relate must still accept: types and fields the model leaves open.
OPEN = {
    "a case-work type": "CREATE (:Guess {guessId: 'G-1', status: 'open'})",
    "a field the model does not name": "MATCH (t:Taxpayer) WITH t LIMIT 1 SET t.note = 'seen'",
    "a link of case work": "MATCH (t:Taxpayer) WITH t LIMIT 1 CREATE (:Guess {guessId: 'G-2'})-[:ABOUT]->(t)",
    "a code off the list (SHACL catches it, Relate only stores the list)": "MATCH (t:Taxpayer) WITH t LIMIT 1 "
                                                                          "SET t.status = 'bankrupt'",
}


@pytest.fixture()
def applied(tmp_path):
    """A copy of data/demo.rl, as the build makes it (the model applied), opened WITHOUT the preview switch."""
    path = tmp_path / "world.rl"
    shutil.copyfile(DEMO, path)
    O.apply(path)      # already in demo.rl: applying again replaces the document with the same one
    assert "RELATE_PREVIEW" not in os.environ
    db = relate.connect(str(path))
    yield db
    db.close()


def test_the_document_is_generated_from_the_model():
    from tracelink import model as M
    doc = O.written()
    assert doc["version"] == M.written_version()
    assert doc["schema"].startswith("https://neo4j.com/docs/ontology-graph-spec/1.1.0")
    ttl = M.TTL.read_text()
    for name in doc["nodes"]:
        assert f"tl:{name} a owl:Class" in ttl
    types = {r["type"] for r in doc["relationships"].values()}
    assert {t for t in types if f"tl:{t} a owl:ObjectProperty" not in ttl} == set()
    assert doc["nodes"]["VatReturn"]["labels"] == {"identifier": "VatReturn", "implied": ["Return"]}
    assert doc["nodes"]["Taxpayer"]["properties"]["id"]["key"] is True
    assert "id" not in doc["nodes"]["LinkageRun"]["properties"]          # a run note has no key
    for d in [doc["description"]] + [n["description"] for n in doc["nodes"].values()]:
        assert len(d) <= 1024


def test_link_types_that_join_several_pairs_keep_their_names():
    strict, loose = O.enforced()
    assert loose == MULTI
    assert "DIRECTS" in strict and not set(strict) & set(loose)


def test_demo_store_carries_the_model():
    assert O.stored(DEMO)["version"] == O.written()["version"]


def test_relate_refuses_one_bad_write_of_each_enforced_kind(applied):
    for what, (q, says) in BAD.items():
        with pytest.raises(Exception, match=re.escape(says)):
            applied.execute(q)
            pytest.fail(f"Relate accepted {what}")


def test_relate_still_accepts_the_case_work_the_model_leaves_open(applied):
    for what, q in OPEN.items():
        applied.execute(q)        # raises if Relate refuses it


def test_apply_reports_only_descriptions_code_lists_and_the_several_pair_links(tmp_path):
    path = tmp_path / "w.rl"
    shutil.copyfile(DEMO, path)
    row = O.apply(path)
    assert row["constraintsCreated"] == 0 and row["constraintsDropped"] == 0   # demo.rl holds them: applying again is a no-op
    other = [s for s in row["skipped"] if not s.startswith(("description on ", "one_of on "))]
    assert sorted(other) == [f"relationship type {t} is declared by multiple entries, none of which is applied"
                             for t in MULTI]


def test_a_store_that_does_not_fit_is_refused_and_left_alone(tmp_path):
    path = tmp_path / "bad.rl"
    db = relate.connect(str(path))
    db.execute("CREATE (:Taxpayer {id: 'NV-T-1', label: 'X', regDate: 2020, sector: 'food', status: 'active'})")
    db.close()
    with pytest.raises(RuntimeError, match="Relate refused the model"):
        O.apply(path)
    assert O.stored(path) is None or O.stored(path)["version"] == O.written()["version"]


def test_the_server_and_the_mcp_server_never_turn_the_preview_on():
    users = [p.relative_to(ROOT).as_posix() for p in ROOT.rglob("*.py")
             if not {".venv", "node_modules", "tests"} & set(p.parts) and "RELATE_PREVIEW" in p.read_text()]
    assert users == ["tracelink/ontology.py"]


def test_a_case_copy_carries_the_model_and_its_seal_records_it(tmp_path):
    src = relate.connect(str(DEMO), read_only=True)
    try:
        hits = checks.run(src)
        cc = C.CaseCopy("NV-T-047", tmp_path)
        info = cc.make(src, "demo file", hits)
    finally:
        src.close()
    assert info["model"] == O.written()["version"] and info["modelRules"] > 100
    with pytest.raises(Exception, match="expected Taxpayer"):        # the copy's own connection, no preview switch
        cc.open().execute(BAD["a link with the wrong end"][0])
    seal = cc.seal()
    assert seal["model"] == O.written()["version"]
    r = V.verify(cc.seal_path)
    assert r["ok"], r["problems"]
    assert any(x.startswith("matches    the model in the Relate file") for x in r["lines"])


def test_verify_case_says_when_the_file_holds_another_model(tmp_path):
    src = ROOT / "examples" / "case-file" / "NV-T-047"
    for p in src.iterdir():
        shutil.copyfile(p, tmp_path / p.name)
    sp = tmp_path / "NV-T-047.seal.json"
    seal = json.loads(sp.read_text())
    seal["model"] = "1.000000000000"
    seal["sealSha256"] = C.seal_sha256(seal)
    sp.write_text(json.dumps(seal, indent=1))
    r = V.verify(sp)
    assert not r["ok"]
    assert any(p.startswith("the model in the Relate file: the seal says 1.000000000000") for p in r["problems"])


def test_the_shipped_case_file_records_the_model():
    seal = json.loads((ROOT / "examples" / "case-file" / "NV-T-047" / "NV-T-047.seal.json").read_text())
    assert seal["model"] == O.written()["version"]


def test_the_world_script_stores_the_model(tmp_path):
    out = tmp_path / "w.rl"
    p = subprocess.run([str(ROOT / ".venv" / "bin" / "python"), "world/generate.py", "--seed", "11", "--out", str(out)],
                       cwd=ROOT, capture_output=True, text=True, timeout=300)
    assert p.returncode == 0, p.stderr[-500:]
    assert "applied" in p.stdout
    assert O.stored(out)["version"] == O.written()["version"]
