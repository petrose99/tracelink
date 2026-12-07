"""Step 4zx2: the drawing's look. An outline icon inside each dot (Lucide, stroked on Tracelink's own canvas layer),
the name under the dot, the case 65px against 50px with a "This case" line, arrows only on lines with a direction,
1.5px shafts and 10px captions. The rules live in web/src/graphStyle.ts and graphIcons.ts; web/scripts/drawing-look.mjs
prints what they decide."""

import json
import pathlib
import shutil
import subprocess

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
WEB = ROOT / "web"

pytestmark = pytest.mark.skipif(not shutil.which("node") or not (WEB / "node_modules" / "esbuild").exists(),
                                reason="needs node and web/node_modules")


@pytest.fixture(scope="module")
def look():
    out = subprocess.run(["node", str(WEB / "scripts" / "drawing-look.mjs")], capture_output=True, text=True, timeout=60,
                         cwd=WEB)
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


def test_sizes_follow_the_spec(look):
    s = look["sizes"]
    assert (s["node"], s["case"], s["seedStyle"], s["firmStyle"]) == (50, 65, 65, 50)
    assert (s["nodeFont"], s["relFont"], s["relWidth"], s["head"]) == (11, 10, 1.5, 9)


def test_every_drawn_kind_has_its_icon_and_other_labels_none(look):
    i = look["icons"]
    assert i["seed"] == i["firm"] == "building-2"
    assert (i["person"], i["foreign"], i["account"], i["address"], i["agent"], i["party"]) == (
        "user", "globe", "landmark", "map-pin", "stamp", "handshake")
    assert (i["l:Payment"], i["l:Declaration"], i["l:Invoice"], i["l:LedgerEntry"]) == (
        "banknote", "package", "receipt", "book-open")
    assert i["l:VatReturn"] == i["l:CitReturn"] == i["l:WhtReturn"] == "file-text"
    assert i["l:Vessel"] is None
    assert set(v for v in i.values() if v) <= set(look["iconNames"])


def test_names_go_under_the_dot_in_two_lines_at_most(look):
    n = look["names"]
    assert [x["text"] for x in n["short"]] == ["Rosa Lima"]
    assert [x["text"] for x in n["two"]] == ["Elm Minerals", "Trading Company"]
    assert len(n["long"]) == 2 and n["long"][-1]["text"].endswith("…")
    assert n["word"][0]["text"].endswith("…")
    assert all(x["y"] > 0 for v in n.values() for x in v)          # below the rim


def test_arrows_only_where_the_link_has_a_direction(look):
    a = look["arrows"]
    assert a["Director"] and a["Pays"] and a["Holds this bank account"]
    assert not a["Same director"] and not a["Same bank account"]
    assert not a["May be the same entry (record linkage)"] and not a["check line"]
    g = look["geom"]
    assert g["withHead"]["arrow"] and not g["noHead"]["arrow"]
    assert g["withHead"]["end"] == g["noHead"]["end"] == 175        # both end on the far rim; the head is drawn inside


def test_icons_drawn_while_8px_or_more_on_screen(look):
    assert look["icon"] == {"at40": True, "at39": False, "at100": True}


def test_the_icon_licence_is_noted():
    text = (WEB / "THIRD-PARTY.md").read_text()
    assert "Lucide" in text and "ISC" in text


def test_a_cut_caption_takes_its_short_wording_first(look):
    """fx1: "Holds this bank acco…" on a short line reads "Holds account"; a long line keeps the whole caption."""
    c = look["caption"]
    assert c["short"] == "Holds account"
    assert c["long"] == "Holds this bank account"
    assert c["step"] == "2 · Address"
