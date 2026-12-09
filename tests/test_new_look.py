"""A judgment that needs a new look (step pd1 part 2c, two-part-case-ux.md §6). When "Get changes" or "Pull them in"
finds that a record an accepted link rests on changed in the office after the hand-over, that judgment is marked;
a judgment whose records did not change is untouched; the case cannot close until the link is sent back and judged
again in Prepare, and the next hand-over clears the marks."""

import pathlib
import shutil
import sys
import threading

import relate

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from checks import run as checks  # noqa: E402
from tracelink import casecopy as C  # noqa: E402
from tracelink import parts as PT  # noqa: E402

DEMO = ROOT / "data" / "demo.rl"
ROUTE = {"part": "decide", "why": []}


def decided(st=None):
    st, _ = PT.handover({**PT.opening({"part": "prepare", "why": []}), **(st or {})}, "A contract would show it", "Ana")
    return st


def test_only_an_accepted_link_resting_on_a_changed_record_is_marked_and_only_in_decide():
    gs = [{"guessId": "g-1", "status": "accepted", "refs": ["R1"], "a": "A", "b": "B"},
          {"guessId": "g-2", "status": "accepted", "refs": ["R2"], "a": "C", "b": "D"},
          {"guessId": "g-3", "status": "rejected", "refs": ["R1"], "a": "E", "b": "F"},
          {"guessId": "g-4", "status": "proposed", "refs": ["R1"], "a": "G", "b": "H"}]
    st = PT.mark_new_look(decided(), gs, {"R1"}, at="2026-12-09T10:00:00Z")
    assert st["newLook"] == {"g-1": {"records": ["R1"], "at": "2026-12-09T10:00:00Z"}}
    # an end of the link changing counts too, and marks add up
    st = PT.mark_new_look(st, gs, {"B"})
    assert st["newLook"]["g-1"]["records"] == ["B", "R1"] and set(st["newLook"]) == {"g-1"}
    # in Prepare the links are being judged anyway
    prep = PT.opening({"part": "prepare", "why": []})
    assert PT.mark_new_look(prep, gs, {"R1"})["newLook"] == {}
    # it survives the CaseCopy note's round trip, and the case cannot close while it stands
    assert PT.state(PT.props(st))["newLook"] == st["newLook"]
    st = {**st, "firstLook": {"answer": "yes", "by": "Ana", "at": "x"}}
    assert "needs a new look" in PT.close_ready(st, "explained", [], [])
    assert "needs a new look" in PT.close_ready(st, "no-risk", ["R1"], ["R1"])
    # sent back and handed over again: judged again, nothing needs a new look
    back, _ = PT.send_back(st, "The register entry changed", "Ben", "g-1")
    again, _ = PT.handover(back, "A contract would show it", "Ana")
    assert again["newLook"] == {}


def test_pull_them_in_and_get_changes_mark_the_judgment_whose_record_changed(tmp_path):
    office_path = tmp_path / "office.rl"
    shutil.copyfile(DEMO, office_path)
    office = relate.connect(str(office_path))
    hits = checks.run(office)
    lock = threading.Lock()

    def read(fn):
        with lock:
            return fn(office, "demo file")

    desk = C.Desk(tmp_path / "cases", read, hits)
    ref = "NV-T-072"
    try:
        desk.open(ref)
        desk.part(ref, lambda cur: (decided({"route": ROUTE}), None))
        other = desk.run(ref, lambda db: [r["id"] for r in db.execute(
            "MATCH (n:Taxpayer) WHERE n.id <> $ref RETURN n.id AS id ORDER BY id LIMIT 1", {"ref": ref})])[0]

        def put(db):
            for gid, refs in (("g-1", [ref]), ("g-2", [other])):
                db.execute("CREATE (x:Guess {guessId: $id, kind: 'link', type: 'OWNS', a: $a, b: 'NV-P-001', "
                           "refs: $refs, status: 'accepted', decidedBy: 'Ana', decidedAt: '2026-12-09T09:00:00Z'})",
                           {"id": gid, "a": refs[0], "refs": refs})
            db.flush()
        desk.run(ref, put)
        with lock:
            office.execute("MATCH (t:Taxpayer {id: $ref}) SET t.label = t.label + ' (renamed)'", {"ref": ref})
            office.flush()
        desk.pull_changes(ref)
        st = desk.part(ref)
        assert set(st["newLook"]) == {"g-1"} and st["newLook"]["g-1"]["records"] == [ref]
        assert PT.close_ready({**st, "firstLook": {"answer": "yes"}}, "explained", [], [])

        # "Get changes" (the copy made again) marks too, and keeps the marks it had
        desk.part(ref, lambda cur: ({**cur, "newLook": {}}, None))
        with lock:
            office.execute("MATCH (t:Taxpayer {id: $ref}) SET t.label = 'Renamed again'", {"ref": ref})
            office.flush()
        desk.refresh(ref)
        st = desk.part(ref)
        assert set(st["newLook"]) == {"g-1"} and st["part"] == "decide"
        # nothing changed since: a second Get changes marks nothing new
        desk.part(ref, lambda cur: ({**cur, "newLook": {}}, None))
        desk.refresh(ref)
        assert desk.part(ref)["newLook"] == {}
    finally:
        desk.close()
        office.close()


def test_the_page_marks_the_judgment_says_it_on_the_strip_and_reloads_after_a_pull():
    web = ROOT / "web" / "src"
    judged = (web / "pages" / "JudgedCard.tsx").read_text()
    assert "Needs a new look:" in judged and "newLook?.[g.guessId]" in judged
    parts = (web / "pages" / "CaseParts.tsx").read_text()
    assert "a new look · Open" in parts and "export function NewLookWaits" in parts
    assert "<NewLookWaits />" in (web / "pages" / "CasePage.tsx").read_text()
    assert "pc?.reload()" in (web / "pages" / "CaseCopyCard.tsx").read_text()
    assert "partCtx?.reload()" in (web / "pages" / "GuessesCard.tsx").read_text()
    # a link sent back from Decide says so in Prepare
    assert "Sent back from Decide" in (web / "pages" / "GuessesCard.tsx").read_text()
