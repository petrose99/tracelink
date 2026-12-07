"""Tracelink's own model (tm1): the generated files match what the code writes, every type the code names is in
them, and the stores the code makes fit the shapes, while bad rows are caught."""

import datetime as dt
import pathlib
import shutil

import pytest
import relate

pytest.importorskip("pyshacl")

from tracelink import model as M  # noqa: E402
from world import corrections as C  # noqa: E402
from world import generate as G  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[1]


def test_generated_files_match_the_code():
    assert M.stale() == [], "run: python -m tracelink.model --write"


def test_every_type_the_code_names_is_in_the_model():
    ttl = M.TTL.read_text()
    code = M.scan_code()
    assert "Taxpayer" in code["labels"] and "FILED" in code["links"]      # the scan reads the Cypher at all
    missing = [x for x in list(code["labels"]) + list(code["links"]) if f"tl:{x} a " not in ttl]
    assert missing == []


def test_the_model_refuses_a_term_with_no_definition():
    schema = M.read_schema(M.observed_store())
    schema["nodes"][("Spaceship",)] = {"count": 1, "props": {}}
    with pytest.raises(KeyError, match="Spaceship"):
        M.build_model(schema, M.scan_code())
    code = M.scan_code()
    code["links"]["ORBITS"] = ["somewhere.cypher"]
    with pytest.raises(KeyError, match="ORBITS"):
        M.build_model(M.read_schema(M.observed_store()), code)


def test_demo_store_fits_the_shapes():
    assert M.validate(relate.connect(str(ROOT / "data" / "demo.rl"), read_only=True)) == []


def test_another_world_fits_the_shapes():
    w = G.build(23, registers=True)
    db = relate.connect(":memory:")
    G.write_into(db, w)
    C.write(db, C.corrections(w, 23))
    assert M.validate(db) == []


def test_a_sealed_case_file_fits_the_shapes():
    store = ROOT / "examples" / "case-file" / "NV-T-047" / "NV-T-047.rl"
    assert M.validate(relate.connect(str(store), read_only=True)) == []


def test_bad_rows_are_caught(tmp_path):
    # In memory, from the demo's plain export: data/demo.rl carries the model in Relate's db.ontology, which would
    # refuse most of these rows itself (tests/test_ontology.py); here SHACL has to find them.
    from tracelink import casecopy, dump
    src = relate.connect(str(ROOT / "data" / "demo.rl"), read_only=True)
    db = relate.connect(":memory:")
    casecopy.load(db, dump.dump(src))
    src.close()
    # a firm with a status no register writes, and a return filed by a person instead of a firm
    db.execute("CREATE (:Taxpayer {id: 'NV-T-990', label: 'Odd Trading', regDate: date('2020-01-01'), "
               "sector: 'retail', status: 'bankrupt'})")
    db.execute("MATCH (p:Person {id: 'NV-P-001'}), (r:Return) WITH p, r ORDER BY r.id LIMIT 1 "
               "CREATE (p)-[:FILED {status: 'observed', sourcePk: 'bad:1'}]->(r)")
    # a VAT return without the Return label, a payment with no amount, and a type the model lacks
    db.execute("CREATE (:VatReturn {id: 'RET-990', tax: 'VAT', kind: 'VatReturn', period: 202501, "
               "filedAt: date('2025-02-20')})")
    db.execute("CREATE (:Payment {id: 'PAY-990', currency: 'XTS', remittanceInfo: 'x', valueDate: date('2025-03-01')})")
    db.execute("CREATE (:Spaceship {id: 'S-1'})")
    problems = M.validate(db)
    text = "\n".join(problems)
    assert "Taxpayer NV-T-990 status" in text
    assert "FILED bad:1" in text
    assert "VatReturn RET-990" in text
    assert "Payment PAY-990 amount" in text
    assert "not in the model: type Spaceship" in text
    assert len(problems) == 5, text


def test_check_reports_the_version_it_wrote():
    assert M.written_version().startswith("1.")
    assert M.written_version() in M.DOC.read_text()
    assert M.written_version() in M.SHAPES.read_text()


def test_export_keeps_every_value():
    db = relate.connect(":memory:")
    db.execute("CREATE (:Person {id: 'NV-P-1', label: 'Ama Osei', nameKeys: ['ama osei|-1|']})"
               "-[:LIVES_AT {status: 'observed', sourcePk: 's:1'}]->"
               "(:Address {id: 'ADR-1', label: '1 Market Street, Norvale'})")
    g, unknown = M.export_rdf(db)
    assert unknown == []
    assert len(g) == 4 + 3 + 5      # Person: type and 3 values; Address: type and 2; the link: type, from, to, 2
    assert M.validate(db) == []


def test_date_values_keep_their_type():
    db = relate.connect(":memory:")
    db.execute("CREATE (:Invoice {id: 'I-1', invoiceNumber: '9', issueDate: date('2025-01-02'), amount: 1.5})")
    g, _ = M.export_rdf(db)
    vals = {str(p).rsplit('#', 1)[-1]: o for _, p, o in g}
    assert vals["issueDate"].toPython() == dt.date(2025, 1, 2)
    assert vals["amount"].toPython() == 1.5
