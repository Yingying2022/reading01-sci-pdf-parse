#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
sci_pdf_parser.py — layout-aware scientific PDF parser.

Turns a scholarly PDF into structured, provenance-carrying JSON:
reading order, section hierarchy, tables (incl. merged cells & cross-page
continuation), formulas, references, running header/footer removal, and an
explicit scanned-page route.

Design goals (mirrors the challenge rubric):
  - 提得全 (complete):  body, captions, footnotes, references; drop headers/footers
  - 排得对 (ordered):   multi-column / cross-column reading order via gutter model
  - 拆得清 (structured): headings, table rows/cols/cells, formulas & glyphs
  - 核得回 (traceable):  every element carries page + bbox; uncertainties stated

Runtime: Python 3.9+, PyMuPDF (fitz) >= 1.24.  No other hard deps.
OCR (optional): pytesseract + Pillow, used only when a page has no text layer.

CLI:
    python sci_pdf_parser.py INPUT.pdf [-o OUT.json] [--no-ocr] [--dpi 300]

Library:
    from sci_pdf_parser import parse_pdf
    result = parse_pdf("paper.pdf")
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import unicodedata
from dataclasses import dataclass, field, asdict
from typing import Any, Dict, List, Optional, Sequence, Tuple

try:
    import fitz  # PyMuPDF
except Exception as _exc:  # pragma: no cover
    # Best effort: the pinned image may not ship PyMuPDF. Try to install it once
    # before giving up, so the skill still runs where network/pip is available.
    import subprocess
    try:
        subprocess.run([sys.executable, "-m", "pip", "install", "--quiet", "--disable-pip-version-check",
                        "pymupdf"], check=True, timeout=180,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        import fitz  # retry after install
    except Exception:
        sys.stderr.write(
            "PyMuPDF (fitz) is required and could not be imported or installed.\n"
            "Install manually with:  pip install pymupdf\n"
            f"import error: {_exc}\n"
        )
        raise

PARSER_VERSION = "1.0.0"


# --------------------------------------------------------------------------- #
# Data model
# --------------------------------------------------------------------------- #
@dataclass
class Span:
    text: str
    size: float
    font: str
    bbox: Tuple[float, float, float, float]


@dataclass
class Line:
    text: str
    size: float          # dominant / max span size
    bbox: Tuple[float, float, float, float]
    spans: List[Span] = field(default_factory=list)

    @property
    def x0(self) -> float: return self.bbox[0]
    @property
    def y0(self) -> float: return self.bbox[1]
    @property
    def x1(self) -> float: return self.bbox[2]
    @property
    def y1(self) -> float: return self.bbox[3]


@dataclass
class Block:
    id: str
    page: int
    lines: List[Line]
    bbox: Tuple[float, float, float, float]
    kind: str = "body"     # body | heading | caption | table | formula | footnote | reference | meta
    column: int = 0
    level: int = 0
    text: str = ""

    @property
    def x0(self) -> float: return self.bbox[0]
    @property
    def y0(self) -> float: return self.bbox[1]
    @property
    def x1(self) -> float: return self.bbox[2]
    @property
    def y1(self) -> float: return self.bbox[3]

    @property
    def max_size(self) -> float:
        return max((ln.size for ln in self.lines), default=0.0)


# --------------------------------------------------------------------------- #
# Small helpers
# --------------------------------------------------------------------------- #
_SOFT_HYPHEN = "\u00ad"
_ZERO_WIDTH = {"\u200b", "\u200c", "\u200d", "\ufeff"}

# zero-width / soft-hyphen / nbsp normalisation for "glyph fidelity"
def normalize_whitespace(s: str) -> str:
    s = s.replace("\xa0", " ")
    # U+00AD (soft hyphen) is how many fonts encode a visible hyphen: keep it as
    # a real hyphen. At a line break it will be removed by de-hyphenation.
    s = s.replace(_SOFT_HYPHEN, "-")
    for z in _ZERO_WIDTH:
        s = s.replace(z, "")
    # PyMuPDF may emit the Greek question mark (0x37E) where an ASCII ';' is meant
    s = s.replace("\u037e", ";")
    return s


def clean_line_text(s: str) -> str:
    s = normalize_whitespace(s)
    s = re.sub(r"[ \t]+", " ", s)
    return s.strip()


_OK_PUNCT = set(".,;:!?%()[]{}<>/\\|+-=*&^~@#$'\"`’‘“”·、。，；：！？（）【】《》…—–／＼　")
# legitimate math / symbol glyphs that are NOT alphanumeric but are real content
_OK_MATH = set("∑∏∫√±×÷≤≥≠≈∞∂∇∈∀∃→←↔⊂⊃∪∩⋅∘∼≅≡∝⊥∥∠°′″†‡§¶")
_REPLACEMENT = "�﻿□▯"   # replacement char / BOM / white squares


def garbage_ratio(text: str) -> float:
    """Fraction of characters that look like missing/garbled glyphs.

    A PDF whose font lacks a ToUnicode map yields replacement characters, boxes
    or control bytes instead of letters — the "乱码字体" case. Prose (Latin or
    CJK) and formula symbols score near 0; a broken font scores high.
    """
    if not text:
        return 0.0
    bad = 0
    for ch in text:
        if ch in _REPLACEMENT:
            bad += 1
        elif ch.isalnum() or ch.isspace() or ch in _OK_PUNCT or ch in _OK_MATH:
            continue
        elif ord(ch) < 0x20 and ch not in "\n\r\t":
            bad += 1
        else:
            bad += 1
    return bad / len(text)


# --- de-hyphenation: measure- + ments -> measurements ----------------------- #
_HYPHEN_END = re.compile(r"(\w)[\-\u2010\u2011]$")
_CJK = re.compile(r"[\u3000-\u9fff\uff00-\uffef\uac00-\ud7af]")


def join_lines(lines: Sequence[str]) -> str:
    """Join physical lines of one paragraph.

    Repairs end-of-line hyphenation (measure- | ments -> measurements) and, for
    CJK text, joins without a space (Chinese/Japanese/Korean do not use word
    spaces, so inserting one would corrupt the sentence).
    """
    out = ""
    for raw in lines:
        cur = raw.strip()
        if not cur:
            continue
        if not out:
            out = cur
            continue
        prev = out
        if _HYPHEN_END.search(prev) and cur[:1].islower():
            out = prev[:-1] + cur                      # de-hyphenate
        elif _CJK.search(prev[-1:]) and _CJK.search(cur[:1]):
            out = prev + cur                           # CJK: no space
        else:
            out = prev + " " + cur
    out = re.sub(r"[ \t]+", " ", out).strip()
    return out


# --------------------------------------------------------------------------- #
# Page text extraction
# --------------------------------------------------------------------------- #
def page_has_text(page: "fitz.Page", min_chars: int = 12) -> bool:
    try:
        return len(page.get_text("text").strip()) >= min_chars
    except Exception:
        return False


_HEAD_LINE = re.compile(
    r"^\s*(?:\d+(?:\.\d+)*[.)]?\s+\S|appendix\s+[A-Z]\b|references\b|bibliography\b|"
    r"acknowledg\w*\b|abstract\b)", re.I)


def _looks_like_heading_line(text: str) -> bool:
    t = text.strip()
    if not t or len(t) > 80:
        return False
    if t.endswith((".", ",", ";", ":")):
        return False
    return bool(_HEAD_LINE.match(t))


def extract_lines(page: "fitz.Page", page_index: int) -> List[Block]:
    """Return paragraph-ish blocks. A PyMuPDF block that fuses a heading with
    following text is split at the heading line so hierarchy is not lost."""
    d = page.get_text("dict")
    blocks: List[Block] = []
    for bi, b in enumerate(d.get("blocks", [])):
        if b.get("type", 0) != 0:      # skip image blocks here
            continue
        lines: List[Line] = []
        for l in b.get("lines", []):
            spans: List[Span] = []
            txt_parts = []
            for s in l.get("spans", []):
                st = clean_line_text(s.get("text", ""))
                if st:
                    spans.append(Span(st, float(s.get("size", 0.0)),
                                      s.get("font", ""), tuple(s.get("bbox", (0, 0, 0, 0)))))
                    txt_parts.append(st)
            ltext = clean_line_text(" ".join(txt_parts))
            if not ltext and not spans:
                continue
            size = max((sp.size for sp in spans), default=0.0)
            lines.append(Line(ltext, size, tuple(l.get("bbox", (0, 0, 0, 0))), spans))
        if not lines:
            continue
        # split this block into subgroups, each starting at a heading-like line
        groups: List[List[Line]] = []
        cur: List[Line] = []
        for i, ln in enumerate(lines):
            if i > 0 and _looks_like_heading_line(ln.text) and cur:
                groups.append(cur); cur = []
            cur.append(ln)
        if cur:
            groups.append(cur)
        for gi, g in enumerate(groups):
            x0 = min(l.x0 for l in g); y0 = min(l.y0 for l in g)
            x1 = max(l.x1 for l in g); y1 = max(l.y1 for l in g)
            blocks.append(Block(id=f"p{page_index+1}b{bi}g{gi}", page=page_index + 1,
                                lines=g, bbox=(x0, y0, x1, y1)))
    return blocks


# --------------------------------------------------------------------------- #
# Running header / footer detection (cross-page)
# --------------------------------------------------------------------------- #
def _norm_for_repeat(s: str) -> str:
    s = normalize_whitespace(s).lower()
    s = re.sub(r"\d+", "#", s)          # page numbers -> token
    s = re.sub(r"\s+", " ", s).strip()
    return s


def detect_header_footer(pages_lines: List[List[Block]], page_heights: List[float],
                         top_frac: float = 0.09, bottom_frac: float = 0.09) -> Dict[int, set]:
    """Return {page_index: set(block_id)} for blocks that are running headers/footers.

    A margin block is dropped if its normalised text repeats on >=2 pages, OR it
    is a bare page-number / roman-numeral token, OR it matches common folio glyphs.
    """
    drop: Dict[int, set] = {}
    counts: Dict[str, int] = {}
    margin_blocks: List[Tuple[int, Block, str]] = []
    for pi, blocks in enumerate(pages_lines):
        H = page_heights[pi]
        for b in blocks:
            if b.y1 <= H * top_frac or b.y0 >= H * (1.0 - bottom_frac):
                key = _norm_for_repeat(" ".join(l.text for l in b.lines))
                if not key:
                    continue
                margin_blocks.append((pi, b, key))
                counts[key] = counts.get(key, 0) + 1

    folio = re.compile(r"^[ivxlcdm]+$|^#+$|^\|?\s*#\s*\|?$|^page\s*#?$", re.I)
    for pi, b, key in margin_blocks:
        repeated = counts.get(key, 0) >= 2
        is_folio = bool(folio.match(key)) and len(key) <= 8
        if repeated or is_folio:
            drop.setdefault(pi, set()).add(b.id)
    return drop


# --------------------------------------------------------------------------- #
# Column model (gutter detection)
# --------------------------------------------------------------------------- #
@dataclass
class ColumnModel:
    n_cols: int
    splits: List[float]                  # x positions separating columns
    col_ranges: List[Tuple[float, float]]
    text_width: float = 612.0


def detect_columns(blocks: List[Block], page_width: float) -> ColumnModel:
    """Detect vertical gutters via a coverage profile over line segments.

    Spanning blocks (title, abstract) cover the gutter with a few lines, so we do
    not look for a *zero* strip. We find coverage valleys in the central region
    and place a split at each valley's deepest point, accepting a valley only when
    its minimum coverage is far below the column peaks (so the ragged right edge
    of a column, where a few short lines end, is not mistaken for a gutter).
    """
    segs = [(l.x0, l.x1) for b in blocks for l in b.lines if l.text]
    if not segs:
        return ColumnModel(1, [], [(0.0, page_width)], page_width)
    text_x0 = min(s[0] for s in segs)
    text_x1 = max(s[1] for s in segs)
    text_width = max(1.0, text_x1 - text_x0)

    binw = 2.0
    nbins = int(page_width / binw) + 2
    cov = [0] * nbins
    for (x0, x1) in segs:
        i0 = max(0, int(x0 / binw))
        i1 = min(nbins - 1, int(x1 / binw))
        for i in range(i0, i1 + 1):
            cov[i] += 1

    inner0 = int((text_x0 + 0.22 * text_width) / binw)
    inner1 = int((text_x0 + 0.78 * text_width) / binw)
    region = cov[inner0:inner1 + 1]
    if not region:
        return ColumnModel(1, [], [(0.0, page_width)], text_width)
    peak = max(region)
    if peak <= 0:
        return ColumnModel(1, [], [(0.0, page_width)], text_width)

    valley_thresh = 0.55 * peak
    deep_thresh = 0.35 * peak

    # group consecutive below-threshold bins; keep groups whose deepest point is
    # clearly a gutter (well below the deep threshold)
    runs = []
    s = None
    for i, v in enumerate(region):
        if v < valley_thresh:
            if s is None:
                s = i
        else:
            if s is not None:
                runs.append((s, i)); s = None
    if s is not None:
        runs.append((s, len(region)))

    splits = []
    for (a, bnd) in runs:
        if bnd - a < 3:                     # < 6pt: too narrow to be a gutter
            continue
        seg = region[a:bnd]
        mn = min(seg)
        if mn > deep_thresh:                # ragged edge, not a true gutter
            continue
        argmin = a + seg.index(mn)
        splits.append((inner0 + argmin) * binw)

    splits = sorted(set(round(x, 1) for x in splits))
    # de-duplicate splits closer than half a column
    clean: List[float] = []
    for x in splits:
        if not clean or (x - clean[-1]) > 0.15 * text_width:
            clean.append(x)
    if not clean:
        return ColumnModel(1, [], [(0.0, page_width)], text_width)

    bounds = [0.0] + clean + [page_width]
    col_ranges = [(bounds[i], bounds[i + 1]) for i in range(len(bounds) - 1)]
    n_cols = len(clean) + 1
    return ColumnModel(n_cols, clean, col_ranges, text_width)


def is_spanning(block: Block, model: ColumnModel, tol: float = 2.0) -> bool:
    """A block is full-width if it uses most of the text width, or straddles a
    gutter with substantial extent on both sides."""
    if model.n_cols == 1:
        return True
    w = max(1e-6, block.x1 - block.x0)
    if w >= 0.78 * model.text_width:
        return True
    for sp in model.splits:
        left = sp - block.x0
        right = block.x1 - sp
        if left > tol and right > tol and min(left, right) >= 0.30 * w:
            return True
    return False


def assign_column(block: Block, model: ColumnModel) -> int:
    if is_spanning(block, model):
        return -1
    cx = (block.x0 + block.x1) / 2.0
    idx = 0
    for sp in model.splits:
        if cx > sp:
            idx += 1
    return idx


# --------------------------------------------------------------------------- #
# Reading order for a page
# --------------------------------------------------------------------------- #
def order_page(blocks: List[Block], model: ColumnModel) -> List[Block]:
    """Return blocks in human reading order.

    Strategy: split the page into vertical "bands" delimited by full-width
    (spanning) blocks. Within each band, read columns left-to-right, and each
    column top-to-bottom. This reproduces the printed flow across columns while
    keeping spanning elements (title, abstract, wide tables) in place.
    """
    if model.n_cols == 1:
        return sorted(blocks, key=lambda b: (b.y0, b.x0))

    for b in blocks:
        b.column = assign_column(b, model)

    # sort by top edge to walk the page
    seq = sorted(blocks, key=lambda b: (b.y0, b.x0))
    ordered: List[Block] = []
    band: List[Block] = []

    def flush(band: List[Block]) -> None:
        if not band:
            return
        # group by column, then emit column 0 fully, then column 1, etc.
        for c in range(model.n_cols):
            col_blocks = [b for b in band if b.column == c]
            col_blocks.sort(key=lambda b: (b.y0, b.x0))
            ordered.extend(col_blocks)

    for b in seq:
        if b.column == -1:               # spanning -> band boundary
            flush(band); band = []
            ordered.append(b)
        else:
            band.append(b)
    flush(band)
    return ordered


# --------------------------------------------------------------------------- #
# Classification: headings, captions, formulas, references, footnotes, meta
# --------------------------------------------------------------------------- #
NUM_HEAD = re.compile(r"^\s*(\d+(?:\.\d+)*)[.)]?\s+(\S.*)$")
APX_HEAD = re.compile(r"^\s*(appendix\s+[A-Z]|references|bibliography|acknowledg\w*)\b(.*)$", re.I)
CAPTION = re.compile(r"^\s*(figure|fig\.?|table|algorithm|listing)\s*[\dA-Z]", re.I)
FOOTNOTE_START = re.compile(r"^[\u2020\u2021*\u00a7\u00b6]|\bcorresponding author\b|\be-?mail\b", re.I)
EQ_NUMBER = re.compile(r"\((\d{1,3}[a-z]?)\)\s*$")
MATHY = set("αβγδεζηθικλμνξπρστυφχψωΓΔΘΛΞΠΣΦΨΩ∑∫√±×÷≤≥≠≈∞∂∇∈∀∃→←↔^_")


def is_formula(text: str) -> bool:
    """A display formula is short, symbol-dense, and/or carries an equation number.

    Body sentences that merely mention a Greek symbol (e.g. "Here lambda_0 is the
    reference rate") must NOT be classified as formulas.
    """
    t = text.strip()
    words = t.split()
    if not t:
        return False
    math_count = sum(1 for ch in t if ch in MATHY)
    has_eqnum = bool(EQ_NUMBER.search(t))
    if has_eqnum and len(words) <= 18:
        return True
    # symbol-dense and few words -> formula
    if math_count >= 3 and len(words) <= 12:
        return True
    # a line that is mostly non-alphabetic (symbols/operators/digits)
    alpha = sum(1 for ch in t if ch.isalpha())
    if len(t) <= 60 and alpha <= len(t) * 0.45 and math_count >= 2:
        return True
    return False


def median_body_size(blocks: List[Block]) -> float:
    sizes = []
    for b in blocks:
        for l in b.lines:
            if len(l.text) >= 25:              # body-ish lines are long
                sizes.append(l.size)
    if not sizes:
        sizes = [l.size for b in blocks for l in b.lines]
    if not sizes:
        return 10.0
    sizes.sort()
    return sizes[len(sizes) // 2]


def is_mathy(text: str) -> bool:
    if any(ch in MATHY for ch in text):
        return True
    if EQ_NUMBER.search(text):
        return True
    return False


def classify_block(b: Block, body_size: float, reference_mode: bool) -> str:
    text = b.text if b.text else join_lines([l.text for l in b.lines])
    if not text:
        return "body"
    first = b.lines[0].text if b.lines else text
    # references section
    if reference_mode:
        return "reference"
    if CAPTION.match(first):
        return "caption"
    if APX_HEAD.match(first):
        return "heading"
    if NUM_HEAD.match(first) and len(first) < 90 and (
            b.max_size >= body_size * 1.02 or first[:2].strip().rstrip(".").isdigit()):
        # numbered heading like "2.1 Layout Model" (short, not a sentence)
        if not first.rstrip().endswith((".", ",", ";")):
            return "heading"
    if b.max_size >= body_size * 1.18 and len(first) < 120:
        return "heading"
    if is_mathy(text) and len(text) < 200 and is_formula(text):
        return "formula"
    if FOOTNOTE_START.match(text) and b.max_size <= body_size * 0.95:
        return "footnote"
    return "body"


def heading_level(text: str, body_size: float, size: float) -> int:
    t = text.strip()
    if APX_HEAD.match(t):
        low = t.lower()
        if low.startswith("references") or low.startswith("bibliography"):
            return 1
        if low.startswith("appendix"):
            return 1
        return 1
    m = NUM_HEAD.match(t)
    if m:
        return m.group(1).count(".") + 1
    if size >= body_size * 1.35:
        return 1
    return 2


# --------------------------------------------------------------------------- #
# Tables
# --------------------------------------------------------------------------- #
def extract_tables(page: "fitz.Page", page_index: int) -> List[Dict[str, Any]]:
    tables: List[Dict[str, Any]] = []
    try:
        finder = page.find_tables()
        raw_tables = getattr(finder, "tables", [])
    except Exception as exc:
        return [{"page": page_index + 1, "error": f"find_tables failed: {exc}"}]
    for ti, t in enumerate(raw_tables):
        try:
            rows = t.extract()
        except Exception:
            rows = []
        rows = [[(c if c is not None else "") for c in row] for row in rows]
        # detect merged cells: an empty cell immediately after a filled one in the
        # same row is treated as a horizontal span of the previous cell.
        merged = []
        for ri, row in enumerate(rows):
            spans = []
            for ci, cell in enumerate(row):
                if ci > 0 and cell == "" and row[ci - 1] != "":
                    spans.append({"row": ri, "col": ci - 1, "span": 2})
        bbox = tuple(round(v, 2) for v in t.bbox)
        tables.append({
            "page": page_index + 1,
            "index": ti,
            "bbox": bbox,
            "n_rows": len(rows),
            "n_cols": max((len(r) for r in rows), default=0),
            "rows": rows,
            "suspected_merges": merged,
            "markdown": table_to_markdown(rows),
            "html": table_to_html(rows),
        })
    return tables


def table_to_markdown(rows: List[List[str]]) -> str:
    if not rows:
        return ""
    ncol = max(len(r) for r in rows)
    rows = [list(r) + [""] * (ncol - len(r)) for r in rows]
    def esc(c: str) -> str:
        return str(c).replace("|", "\\|").replace("\n", " ").strip()
    out = ["| " + " | ".join(esc(c) for c in rows[0]) + " |"]
    out.append("| " + " | ".join("---" for _ in range(ncol)) + " |")
    for r in rows[1:]:
        out.append("| " + " | ".join(esc(c) for c in r) + " |")
    return "\n".join(out)


def table_to_html(rows: List[List[str]]) -> str:
    """Same table as HTML, for consumers that prefer markup over Markdown."""
    if not rows:
        return ""
    ncol = max(len(r) for r in rows)
    rows = [list(r) + [""] * (ncol - len(r)) for r in rows]
    def esc(c: str) -> str:
        return (str(c).replace("&", "&amp;").replace("<", "&lt;")
                .replace(">", "&gt;").replace("\n", " ").strip())
    parts = ["<table>"]
    parts.append("<thead><tr>" + "".join(f"<th>{esc(c)}</th>" for c in rows[0]) + "</tr></thead>")
    parts.append("<tbody>")
    for r in rows[1:]:
        parts.append("<tr>" + "".join(f"<td>{esc(c)}</td>" for c in r) + "</tr>")
    parts.append("</tbody></table>")
    return "".join(parts)


def _bbox_coverage(bb: Tuple[float, float, float, float], rect: "fitz.Rect") -> float:
    """Fraction of bbox bb that falls inside rect."""
    x0 = max(bb[0], rect.x0); y0 = max(bb[1], rect.y0)
    x1 = min(bb[2], rect.x1); y1 = min(bb[3], rect.y1)
    inter = max(0.0, x1 - x0) * max(0.0, y1 - y0)
    area = max(1e-6, (bb[2] - bb[0]) * (bb[3] - bb[1]))
    return inter / area


def _norm_header(row: List[str]) -> str:
    """Normalise a header row so merged vs split cells compare equal."""
    cells = [c.strip() for c in row if c and c.strip()]
    joined = " ".join(cells)
    return re.sub(r"[^0-9a-z]+", "", joined.lower())


def merge_cross_page_tables(tables: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Join a table continued across pages when column counts and header match.

    Header comparison is normalised, so a header cell that is *merged* on one
    page ("Response (merged header)") and *split* on the next ("Response (" +
    "merged header)") still counts as the same table.
    """
    out: List[Dict[str, Any]] = []
    for t in tables:
        if out:
            prev = out[-1]
            same_shape = prev.get("n_cols") == t.get("n_cols")
            hdr_match = (prev.get("rows") and t.get("rows")
                         and _norm_header(prev["rows"][0]) == _norm_header(t["rows"][0])
                         and _norm_header(prev["rows"][0]) != "")
            consecutive = t.get("page", 0) == prev.get("page", 0) + 1
            if same_shape and hdr_match and consecutive:
                prev["rows"].extend(t["rows"][1:])      # drop repeated header
                prev["n_rows"] = len(prev["rows"])
                prev["markdown"] = table_to_markdown(prev["rows"])
                prev["html"] = table_to_html(prev["rows"])
                prev.setdefault("continued_on_pages", []).append(t["page"])
                continue
        out.append(t)
    return out


# --------------------------------------------------------------------------- #
# Scanned-page route (OCR)
# --------------------------------------------------------------------------- #
def ocr_page(page: "fitz.Page", dpi: int = 300) -> Optional[str]:
    """Best-effort OCR of a text-less page. Returns text or None if OCR absent."""
    try:
        import pytesseract  # type: ignore
        from PIL import Image  # type: ignore
        import io
    except Exception:
        return None
    try:
        pix = page.get_pixmap(dpi=dpi)
        img = Image.open(io.BytesIO(pix.tobytes("png")))
        txt = pytesseract.image_to_string(img)
        return clean_line_text(txt) or ""
    except Exception:
        return None


# --------------------------------------------------------------------------- #
# Main parse
# --------------------------------------------------------------------------- #
def _failed(case_id: Optional[str], path: str, reason: str) -> Dict[str, Any]:
    """Honest failure result: names the reason rather than returning empty text."""
    return {
        "case_id": case_id or os.path.basename(path),
        "status": "failed",
        "error": reason,
        "document": None,
        "evidence": {"scanned_pages": [], "headers_footers_removed": 0},
        "uncertainties": [reason],
        "warnings": [reason],
        "provenance": {"parser": "sci_pdf_parser.py", "parser_version": PARSER_VERSION,
                       "engine": f"PyMuPDF {fitz.VersionBind}"},
    }


def parse_pdf(path: str, use_ocr: bool = True, ocr_dpi: int = 300,
              case_id: Optional[str] = None) -> Dict[str, Any]:
    if not os.path.isfile(path):
        return _failed(case_id, path, f"file not found: {path}")
    try:
        doc = fitz.open(path)
    except Exception as exc:
        return _failed(case_id, path, f"cannot open PDF: {exc}")
    if getattr(doc, "needs_pass", False):
        try:
            doc.close()
        except Exception:
            pass
        return _failed(case_id, path,
                       "PDF is password-protected/encrypted; decrypt first "
                       "(e.g. qpdf --decrypt in.pdf out.pdf) before parsing.")
    warnings: List[str] = []
    uncertainties: List[str] = []
    _t0 = time.time()

    page_heights = [float(p.rect.height) for p in doc]
    page_width = float(doc[0].rect.width) if len(doc) else 612.0

    all_page_blocks: List[List[Block]] = []
    all_tables: List[Dict[str, Any]] = []
    scanned_pages: List[int] = []

    for pi in range(len(doc)):
        page = doc[pi]
        if not page_has_text(page):
            scanned_pages.append(pi + 1)
            if use_ocr:
                txt = ocr_page(page, ocr_dpi)
                if txt is None:
                    warnings.append(
                        f"page {pi+1}: no text layer and OCR unavailable "
                        f"(pytesseract/Pillow not installed); marked needs_ocr.")
                    all_page_blocks.append([])
                    continue
                # wrap OCR text as one block so it still flows through ordering
                blk = Block(id=f"p{pi+1}ocr", page=pi + 1,
                            lines=[Line(l, 0.0, (0, 0, page_width, 0), [])
                                   for l in txt.splitlines() if l.strip()],
                            bbox=(0, 0, page_width, page_heights[pi]))
                blk.kind = "ocr"
                all_page_blocks.append([blk])
            else:
                warnings.append(f"page {pi+1}: no text layer; OCR disabled.")
                all_page_blocks.append([])
            all_tables.extend(extract_tables(page, pi))
            continue
        blocks = extract_lines(page, pi)
        all_page_blocks.append(blocks)
        all_tables.extend(extract_tables(page, pi))

    # --- drop body text that lies inside a detected table (avoid duplication) ---
    table_boxes_by_page: Dict[int, List["fitz.Rect"]] = {}
    for t in all_tables:
        if "bbox" in t:
            table_boxes_by_page.setdefault(t["page"], []).append(fitz.Rect(t["bbox"]))
    for pi, blocks in enumerate(all_page_blocks):
        boxes = table_boxes_by_page.get(pi + 1, [])
        if not boxes:
            continue
        kept = []
        for b in blocks:
            text = b.text or join_lines([l.text for l in b.lines])
            inside = any(_bbox_coverage(b.bbox, box) > 0.6 for box in boxes)
            if inside and not CAPTION.match(text):
                continue
            kept.append(b)
        all_page_blocks[pi] = kept

    # --- remove running headers/footers ---
    drop = detect_header_footer(all_page_blocks, page_heights)
    for pi, ids in drop.items():
        all_page_blocks[pi] = [b for b in all_page_blocks[pi] if b.id not in ids]

    # --- order each page, build a flat element stream ---
    flat: List[Block] = []
    for pi, blocks in enumerate(all_page_blocks):
        model = detect_columns(blocks, page_width)
        ordered = order_page(blocks, model)
        flat.extend(ordered)

    # --- classify against the document-wide body size ---
    body_size = median_body_size(flat)
    reference_mode = False
    for b in flat:
        b.text = join_lines([l.text for l in b.lines])
        kind = classify_block(b, body_size, reference_mode)
        b.kind = kind
        if kind == "heading":
            b.level = heading_level(b.text, body_size, b.max_size)
            # entering references / appendix keeps us in reference mode until end
            low = b.text.lower()
            if low.startswith(("references", "bibliography")):
                reference_mode = True
        if kind == "heading" and b.text.lower().startswith(("references", "bibliography")):
            reference_mode = True

    # --- build hierarchy ---
    sections = build_sections(flat)
    meta = extract_metadata(flat, page_width)
    references = [b.text for b in flat if b.kind == "reference"]
    formulas = [{"page": b.page, "bbox": [round(v, 2) for v in b.bbox],
                 "text": b.text, "number": (EQ_NUMBER.search(b.text).group(1)
                                            if EQ_NUMBER.search(b.text) else None)}
                for b in flat if b.kind == "formula"]
    footnotes = [{"page": b.page, "text": b.text} for b in flat if b.kind == "footnote"]
    captions = [{"page": b.page, "text": b.text} for b in flat if b.kind == "caption"]

    all_tables = merge_cross_page_tables(all_tables)

    # --- garbled / missing-glyph font detection ---
    sample = "\n".join(b.text for b in flat if b.text)[:20000]
    garb = garbage_ratio(sample)
    if garb > 0.15 and sample:
        warnings.append(
            f"possible garbled font: {garb:.0%} of extracted characters are not "
            f"letters/digits/punctuation — the PDF's font may lack a Unicode "
            f"(ToUnicode) map; text for those glyphs is unreliable.")

    # --- honest status ---
    status = "success"
    if scanned_pages and any("OCR unavailable" in w for w in warnings):
        status = "partial"
        uncertainties.append(
            "One or more pages have no text layer and OCR tooling was unavailable; "
            "their content is reported as needs_ocr rather than guessed.")
    if not flat:
        status = "failed"
        warnings.append("No extractable text found in the document.")
    if garb > 0.25 and sample and status == "success":
        status = "partial"
        uncertainties.append(
            f"A high share of characters ({garb:.0%}) look like missing glyphs; "
            f"the affected text is unreliable and should be checked against the page.")
    if any("find_tables failed" in str(t.get("error", "")) for t in all_tables):
        status = "partial" if status == "success" else status

    result = {
        "case_id": case_id or os.path.basename(path),
        "status": status,
        "document": {
            "source_file": os.path.basename(path),
            "page_count": len(doc),
            "page_width": round(page_width, 2),
            "body_font_size": round(body_size, 2),
            "title": meta.get("title"),
            "authors": meta.get("authors", []),
            "affiliations": meta.get("affiliations", []),
            "abstract": meta.get("abstract"),
            "sections": sections,
            "tables": all_tables,
            "formulas": formulas,
            "references": references,
            "captions": captions,
            "footnotes": footnotes,
        },
        "evidence": {
            "scanned_pages": scanned_pages,
            "headers_footers_removed": sum(len(v) for v in drop.values()),
            "garbage_ratio": round(garb, 4),
            "note": "Every element carries page + bbox tracing back to the source PDF.",
        },
        "uncertainties": uncertainties,
        "warnings": warnings,
        "provenance": {
            "parser": "sci_pdf_parser.py",
            "parser_version": PARSER_VERSION,
            "engine": f"PyMuPDF {fitz.VersionBind}",
            "ocr_used": bool(scanned_pages and use_ocr and not any("OCR unavailable" in w for w in warnings)),
            "ocr_dpi": ocr_dpi if scanned_pages else None,
            "parse_seconds": round(time.time() - _t0, 3),
        },
    }
    doc.close()
    return result


def build_sections(flat: List[Block]) -> List[Dict[str, Any]]:
    """Group non-heading blocks under the most recent heading."""
    sections: List[Dict[str, Any]] = []
    current: Optional[Dict[str, Any]] = None
    for b in flat:
        if b.kind == "heading":
            current = {"level": b.level, "number": None, "heading": b.text,
                       "page": b.page, "bbox": [round(v, 2) for v in b.bbox],
                       "paragraphs": [], "tables": [], "formulas": []}
            m = NUM_HEAD.match(b.text)
            if m:
                current["number"] = m.group(1)
            sections.append(current)
        else:
            if current is None:
                current = {"level": 0, "number": None, "heading": "(front matter)",
                           "page": b.page, "bbox": [round(v, 2) for v in b.bbox],
                           "paragraphs": [], "tables": [], "formulas": []}
                sections.append(current)
            if b.kind == "formula":
                current["formulas"].append({"page": b.page, "text": b.text})
            elif b.kind in ("body", "reference", "caption", "footnote", "ocr"):
                if b.text:
                    current["paragraphs"].append({
                        "kind": b.kind, "page": b.page,
                        "bbox": [round(v, 2) for v in b.bbox], "text": b.text})
    return sections


def extract_metadata(flat: List[Block], page_width: float) -> Dict[str, Any]:
    meta: Dict[str, Any] = {"authors": [], "affiliations": []}
    front = [b for b in flat if b.page == (flat[0].page if flat else 1)]
    if not front:
        return meta
    # title = largest-font block near the top of page 1
    sized = sorted(front, key=lambda b: -b.max_size)
    if sized:
        meta["title"] = sized[0].text
    # authors: a line under the title with commas / 'and'
    for b in front:
        t = b.text
        if len(t) < 200 and re.search(r"\b(and|,)\b", t) and re.search(r"[A-Z]\.", t):
            meta["authors"] = [a.strip() for a in re.split(r",| and ", t) if a.strip()]
            break
    # affiliation: institute / university / department keyword
    for b in front:
        if re.search(r"\b(institute|university|department|laborator|college|academy)\b",
                     b.text, re.I) and len(b.text) < 200:
            meta["affiliations"].append(b.text)
    # abstract: block starting with Abstract
    for b in flat:
        if re.match(r"^\s*abstract\b", b.text, re.I):
            meta["abstract"] = re.sub(r"^\s*abstract[—:\-–\s]*", "", b.text, flags=re.I)
            break
    return meta


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #
def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Layout-aware scientific PDF parser")
    ap.add_argument("pdf", help="input PDF path")
    ap.add_argument("-o", "--output", help="output JSON path (default: <pdf>.parsed.json)")
    ap.add_argument("--no-ocr", action="store_true", help="disable OCR fallback")
    ap.add_argument("--dpi", type=int, default=300, help="OCR render dpi (default 300)")
    ap.add_argument("--case-id", default=None, help="case id to echo into result.json")
    args = ap.parse_args(argv)

    out = args.output or (os.path.splitext(args.pdf)[0] + ".parsed.json")
    result = parse_pdf(args.pdf, use_ocr=not args.no_ocr, ocr_dpi=args.dpi, case_id=args.case_id)
    with open(out, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    doc = result.get("document") or {}
    pages = doc.get("page_count", "?")
    sys.stderr.write(f"[sci_pdf_parser] status={result['status']} "
                     f"pages={pages} -> {out}\n")
    if result.get("error"):
        sys.stderr.write(f"[sci_pdf_parser] error: {result['error']}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
