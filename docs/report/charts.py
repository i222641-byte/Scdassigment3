"""Figures for the A03 report, drawn from the committed result files (vector, reportlab)."""

from __future__ import annotations

from typing import Any

from reportlab.graphics.shapes import Drawing, Line, Rect, String
from reportlab.lib.colors import HexColor, white

INK, MUTED, GRID = HexColor("#1f1f1f"), HexColor("#5f5f5f"), HexColor("#dddddd")
SERIES = [HexColor("#257de0"), HexColor("#f47230"), HexColor("#00b894")]
W = 510


def _text(d: Drawing, x: float, y: float, s: str, size: float = 7, anchor: str = "start",
          color: Any = INK, bold: bool = False) -> None:
    d.add(String(x, y, s, fontSize=size, textAnchor=anchor, fillColor=color,
                 fontName="Helvetica-Bold" if bold else "Helvetica"))


def _axis(d: Drawing, x0: float, x1: float, y0: float, h: float, ticks: list[tuple[float, str]]) -> None:
    for frac, label in ticks:
        y = y0 + h * frac
        d.add(Line(x0, y, x1, y, strokeColor=GRID, strokeWidth=0.4))
        _text(d, x0 - 3, y - 2, label, 6, "end", MUTED)


def quality(base: dict, good: dict, bad: dict) -> Drawing:
    """Grouped bars: the same 0-1 metrics for baseline, c250 and c60."""
    d = Drawing(W, 132)
    metrics = [("component", "recall@5", "recall@5"), ("component", "mrr", "MRR"),
               ("e2e", "faithfulness", "faithfulness"), ("e2e", "citation_validity", "citation validity (raw)"),
               ("e2e", "answer_match", "answer match")]
    for i, n in enumerate(["baseline c400", "candidate c250", "bad c60"]):
        d.add(Rect(28 + i * 95, 122, 7, 7, fillColor=SERIES[i], strokeColor=None))
        _text(d, 38 + i * 95, 122.5, n)
    x0, y0, h = 24, 14, 98
    _axis(d, x0, W, y0, h, [(0, "0"), (0.25, "0.25"), (0.5, "0.5"), (0.75, "0.75"), (1, "1")])
    gw, bw = (W - x0) / len(metrics), 22
    for m, (lvl, key, label) in enumerate(metrics):
        left = x0 + m * gw + (gw - 3 * bw - 4) / 2
        for i, run in enumerate((base, good, bad)):
            v = run[lvl][key]
            x = left + i * (bw + 2)
            d.add(Rect(x, y0, bw, h * v, fillColor=SERIES[i], strokeColor=None))
            _text(d, x + bw / 2, y0 + h * v + 2, f"{v:.2f}", 6, "middle")
        _text(d, x0 + (m + 0.5) * gw, 4, label, 7, "middle")
    return d


def histogram(tm: dict) -> Drawing:
    """Distribution of top-1 retrieval similarity over the trace window."""
    d = Drawing(W / 2 - 8, 112)
    _text(d, 2, 103, "Top-1 similarity (traces per bin)", 7, bold=True)
    bins = list(tm["top1_similarity"]["histogram"].items())
    x0, y0, h, w = 6, 14, 78, W / 2 - 16
    top, gw = max(v for _, v in bins), w / len(bins)
    d.add(Line(x0, y0, x0 + w, y0, strokeColor=MUTED, strokeWidth=0.5))
    for i, (k, v) in enumerate(bins):
        bh = h * v / top * 0.92
        d.add(Rect(x0 + i * gw + 1, y0, gw - 2, bh, fillColor=SERIES[0], strokeColor=white))
        _text(d, x0 + (i + 0.5) * gw, y0 + bh + 2, str(v), 6, "middle")
        _text(d, x0 + (i + 0.5) * gw, 5, k, 5.2, "middle", MUTED)
    return d


def coverage(c0: dict, c1: dict) -> Drawing:
    """Share of live queries covered, before and after E4, against the required share."""
    d = Drawing(W / 2 - 8, 112)
    _text(d, 2, 103, "Query coverage (share of 40 live queries)", 7, bold=True)
    x0, y0, w = 78, 22, W / 2 - 110
    for i, (lab, c) in enumerate((("before E4", c0), ("after E4", c1))):
        y = 66 - i * 34
        d.add(Rect(x0, y, w * c["share"], 18, fillColor=SERIES[0], strokeColor=None))
        _text(d, x0 - 4, y + 6, f"{lab} ({c['golden_size']} Q)", 6.5, "end")
        _text(d, x0 + w * c["share"] + 4, y + 6, f"{c['share']:.1%}", 7)
    x = x0 + w * c0["min_share"]
    d.add(Line(x, y0 + 2, x, 92, strokeColor=INK, strokeWidth=0.8, strokeDashArray=[3, 2]))
    _text(d, x, 12, f"required {c0['min_share']:.0%}", 6.5, "middle")
    return d
