"""sh1 parts 1-3 (showcase-ux.md §4.4-§4.7, §5): the Checks and About pages are gone and old links land on the
worklist; the footer reads the blind result; each fired check explains itself on its card; the copy card names the
model version Relate holds the file to; Ask says what it needs with no key; the search hints at a misspelling."""
import pathlib
import re
import threading

import relate

from checks import run as checks
from tracelink import casecopy as C
from tracelink import ontology as MODEL

ROOT = pathlib.Path(__file__).resolve().parents[1]
SRC = ROOT / "web" / "src"


def test_checks_and_about_pages_are_gone_and_old_links_redirect():
    assert not (SRC / "pages" / "ChecksPage.tsx").exists() and not (SRC / "pages" / "AboutPage.tsx").exists()
    app = (SRC / "App.tsx").read_text()
    nav = re.search(r"const NAV[^;]*;", app, re.S).group(0)
    assert re.findall(r'"(#/[a-z]*)"', nav) == ["#/", "#/graph"]
    assert 'page === "checks"' in app and '`#/?check=${arg}`' in app and 'page === "about") return "#/"' in app
    for f in SRC.rglob("*.ts*"):
        text = f.read_text()
        assert not re.search(r'href=\{?[`"]#/(checks|about)', text), f


def test_footer_reads_the_blind_result_and_links_the_repository():
    footer = (SRC / "footer.tsx").read_text()
    assert 'from "../../results/blind-2.json"' in footer and re.search(r"\d+ of \d+ hidden", footer) is None
    for path in ("docs/BLIND-TEST.md", "docs/LIMITS.md", "web/THIRD-PARTY.md"):
        assert f'path="{path}"' in footer and (ROOT / path).is_file()
    assert "VITE_REPO_URL" in (SRC / "repo.ts").read_text()


def test_hit_card_explains_its_check_and_route_badge_stays_on_the_page():
    case = (SRC / "pages" / "CasePage.tsx").read_text()
    assert "How this check works" in case and "REL_READS[id]" in case and "checks/{id}.cypher" in case
    assert "#/?check=${id}" in case and 'path="docs/LIMITS.md"' in case
    route = (SRC / "pages" / "RouteJourney.tsx").read_text()
    assert "jumpToCard(e, f.check)" in route
    wl = (SRC / "pages" / "Worklist.tsx").read_text()
    assert 'className="small check-line"' in wl and "REL_READS[check]" in wl


def test_ask_needs_a_key_line_and_the_search_hint():
    brief = (SRC / "pages" / "BriefPanel.tsx").read_text()
    assert "Asking the agent needs a model key. Set <span" in brief
    assert "Asking the agent needs the installed app with a model key." in brief
    search = (SRC / "pages" / "GraphSearch.tsx").read_text()
    assert "A firm, person or record, or a misspelling: Elm Minrals" in search and "misspelling: Elm Minrals\"" in search


def test_copy_status_names_the_model_version(tmp_path):
    db = relate.connect(str(ROOT / "data" / "demo.rl"), read_only=True)
    hits = checks.run(db)
    lock = threading.Lock()

    def read(fn):
        with lock:
            return fn(db, "demo file")

    desk = C.Desk(tmp_path, read, hits)
    try:
        st = desk.open("NV-T-047")
        assert st["model"] == MODEL.written()["version"] and st.get("modelProblem") is None
        assert desk.status("NV-T-047")["model"] == st["model"]
    finally:
        desk.close()
    assert "Tracelink&rsquo;s model (version" in (SRC / "pages" / "CaseCopyCard.tsx").read_text()
