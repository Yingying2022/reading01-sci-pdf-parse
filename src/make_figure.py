#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
src/make_figure.py — render execution/results/compare.json as an SVG bar chart
(naive vs skill per check). Pure-Python, no plotting deps.
"""
from __future__ import annotations
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RES = os.path.join(ROOT, "execution", "results")

LABELS = {
    "reading_order": "reading order",
    "dehyphenation": "de-hyphenation",
    "no_header_footer": "header/footer removed",
    "glyph_fidelity": "glyph fidelity",
    "table_merge": "cross-page table merge",
    "section_hierarchy": "section hierarchy",
}


def bar(x, y, w, h, fill, r=3):
    return (f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" '
            f'rx="{r}" fill="{fill}"/>')


def main() -> int:
    data = json.load(open(os.path.join(RES, "compare.json"), encoding="utf-8"))
    checks = data["checks"]
    W, H = 760, 60 + 42 * len(checks) + 90
    left, top = 210, 60
    barw, gap = 300, 42
    row_h = 26
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" '
             f'font-family="Segoe UI, PingFang SC, sans-serif">',
             f'<rect width="{W}" height="{H}" fill="#fbfbfd"/>',
             f'<text x="{left}" y="30" font-size="19" font-weight="700" fill="#1b1b1f">'
             f'sci-pdf-parse vs naive get_text() — ground-truth score</text>',
             f'<text x="{left}" y="48" font-size="12" fill="#6b6b76">'
             f'blue = skill, grey = naive baseline (0..1, higher is better)</text>']
    y = top
    for key, vals in checks.items():
        nv, sk = vals.get("naive", 0), vals.get("skill", 0)
        parts.append(f'<text x="{left-12}" y="{y+16}" font-size="13" text-anchor="end" '
                     f'fill="#333">{LABELS.get(key, key)}</text>')
        parts.append(bar(left, y, barw, row_h, "#e6e6ec", 4))
        parts.append(bar(left, y, max(2, barw * nv), row_h, "#b8b8c2", 4))
        parts.append(bar(left, y + row_h + 2, barw, row_h, "#e6e6ec", 4))
        parts.append(bar(left, y + row_h + 2, max(2, barw * sk), row_h, "#2b6cb0", 4))
        parts.append(f'<text x="{left+barw+10}" y="{y+17}" font-size="12" fill="#6b6b76">{nv:.2f}</text>')
        parts.append(f'<text x="{left+barw+10}" y="{y+row_h+19}" font-size="12" font-weight="700" fill="#2b6cb0">{sk:.2f}</text>')
        y += row_h * 2 + 10 + 6
    ov = data["overall"]
    parts.append(f'<line x1="{left}" y1="{y+4}" x2="{left+barw+60}" y2="{y+4}" stroke="#e6e6ec"/>')
    parts.append(f'<text x="{left-12}" y="{y+30}" font-size="15" font-weight="800" '
                 f'text-anchor="end" fill="#1b1b1f">OVERALL</text>')
    parts.append(f'<text x="{left}" y="{y+30}" font-size="15" fill="#6b6b76">'
                 f'naive {ov["naive"]:.3f}  &#8594;  skill </text>')
    parts.append(f'<text x="{left+128}" y="{y+30}" font-size="15" font-weight="800" fill="#2b6cb0">'
                 f'{ov["skill"]:.3f}  (+{ov["delta"]:.3f})</text>')
    parts.append('</svg>')
    out = os.path.join(RES, "comparison.svg")
    with open(out, "w", encoding="utf-8") as f:
        f.write("\n".join(parts))
    print(f"[make_figure] wrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
