"""The drawing's palette (web/src/graphStyle.ts, step 4z): Tracelink's own colours, readable captions and borders."""
import re
from pathlib import Path

SRC = (Path(__file__).resolve().parents[1] / "web" / "src" / "graphStyle.ts").read_text()
PALETTE = re.findall(r'\{ fill: "(#[0-9A-F]{6})", border: "(#[0-9A-F]{6})", text: "(#[0-9A-F]{6})"', SRC)
NEO4J_BROWSER = {"#C990C0", "#F79767", "#57C7E3", "#F16667", "#D9C8AE", "#8DCC93", "#ECB5C9", "#4C8EDA", "#FFC454",
                 "#DA7194", "#569480", "#A5ABB6", "#6AC6FF", "#FDCC59", "#604A0E", "#4077B7"}


def lum(h):
    c = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    c = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in c]
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]


def ratio(a, b):
    hi, lo = sorted((lum(a), lum(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def test_24_colours_readable():
    assert len(PALETTE) == 24
    for fill, border, text in PALETTE:
        assert ratio(fill, text) >= 4.5, (fill, text)          # caption on its fill, WCAG AA
        assert ratio(border, "#FFFFFF") >= 3.0, border         # outline on the white frame, WCAG 1.4.11


def test_no_neo4j_browser_values():
    used = {h.upper() for h in re.findall(r"#[0-9A-Fa-f]{6}", SRC)}
    assert not used & NEO4J_BROWSER


def test_only_the_case_is_orange():
    def hue(h):
        r, g, b = (int(h[i:i + 2], 16) for i in (1, 3, 5))
        mx, mn = max(r, g, b), min(r, g, b)
        if mx == mn:
            return None, 0
        hh = ((g - b) / (mx - mn)) % 6 if mx == r else (b - r) / (mx - mn) + 2 if mx == g else (r - g) / (mx - mn) + 4
        return hh * 60, (mx - mn) / mx
    orange = [i for i, (f, _, _) in enumerate(PALETTE) if (lambda h, s: h is not None and 5 <= h <= 40 and s > 0.5)(*hue(f))]
    assert orange == [0]
    assert re.search(r"seed: 0\b", SRC)
