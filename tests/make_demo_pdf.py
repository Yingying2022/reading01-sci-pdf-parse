# -*- coding: utf-8 -*-
"""Generate a demonstration scientific PDF that exercises every parsing problem:

  - full-width title/authors/abstract + two-column body with cross-column paragraph flow
  - running header/footer (repeated across pages, page numbers)
  - section hierarchy 1 / 2.1 / Appendix A / References
  - ruled table with merged cells (row-span + col-span), continued across pages
  - display equations with Greek letters, true sub/superscripts and unicode super/subscripts
  - footnote at column bottom, figure caption, hyphenated line break
  - a final page with NO text layer (image-only) to simulate a scanned page

Content-stream order is deliberately SCRAMBLED (right column emitted before left,
footer before body) the way real LaTeX PDFs are, so naive document-order extraction
fails. Ground truth reading order is written next to the PDF.
"""
import json
import os
import fitz  # PyMuPDF

W, H = 612, 792  # US Letter
MARGIN = 54
GUTTER = 20
COL_W = (W - 2 * MARGIN - GUTTER) / 2.0          # 242
LX, RX = MARGIN, MARGIN + COL_W + GUTTER          # left / right column x0
BODY, SMALL, HEAD1, HEAD2 = 10.0, 8.0, 12.0, 10.5
LEAD = 12.2

TNR = "TimesNewRoman"
FONTFILE_CANDIDATES = [
    r"C:/Windows/Fonts/times.ttf",
    r"C:/Windows/Fonts/arial.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSerif-Regular.ttf",
]


def find_fontfile():
    for p in FONTFILE_CANDIDATES:
        if os.path.exists(p):
            return p
    return None


def new_page(doc, n):
    page = doc.new_page(width=W, height=H)
    ff = find_fontfile()
    if ff:
        page.insert_font(fontname=TNR, fontfile=ff)
    else:
        page.insert_font(fontname=TNR, fontbuffer=fitz.Font("helv").buffer)
    return page


def put(page, x, y, text, size=BODY, bold=False, italic=False, center=False,
        right=False, width=None, color=(0, 0, 0)):
    """Place one text line; returns its bbox."""
    fname = TNR
    if center or right:
        tw = fitz.get_text_length(text, fontname="helv", fontsize=size) * 1.0
        # approximate width with the embedded font via Font object
        try:
            f = fitz.Font(fontfile=find_fontfile()) if find_fontfile() else fitz.Font("helv")
            tw = f.text_length(text, fontsize=size)
        except Exception:
            pass
        if center:
            x = x + (width - tw) / 2.0 if width else (W - tw) / 2.0
        elif right:
            x = x + width - tw if width else W - MARGIN - tw
    flags = 0
    page.insert_text((x, y), text, fontname=fname, fontsize=size,
                     color=color)
    return (x, y - size, x + 300, y + 2)  # rough bbox, real one comes from extraction


def header_footer(page, page_no, total):
    put(page, MARGIN, 30, "Journal of Demo Physics", size=SMALL, italic=True)
    put(page, RX, 30, f"Vol. 42, No. 3, 2026", size=SMALL, right=True, width=COL_W)
    put(page, W / 2 - 10, H - 26, f"{page_no}", size=SMALL)


def rule(page, x0, y, x1, width=0.7):
    page.draw_line(fitz.Point(x0, y), fitz.Point(x1, y), width=width)


# ----------------------------------------------------------------------------
# ground truth reading order (key strings that MUST appear in this sequence)
# ----------------------------------------------------------------------------
GT = [
    "Column-Aware Extraction of Scientific Documents",
    "A. Researcher and B. Author",
    "Abstract",
    "1. Introduction",
    "two-column scientific articles",
    "measure-",            # hyphenation point: measure- + ments
    "right column",        # continuation of the same paragraph, right column
    "2. Methods",
    "2.1 Layout Model",
    "vertical gutter",     # paragraph before equation (1)
    "(1)",                 # equation number
    "2.2 Table Construction",
    "Table 1. Sample measurements",
    "Detector",            # table header row
    "Alpha-1",             # first data row
    "3. Results",
    "Figure 1. Simulated decay curve",
    "Appendix A. Derivations",
    "(2)",
    "References",
    "R. Smith et al.",
]

doc = fitz.open()

# ============================ PAGE 1 =========================================
p1 = new_page(doc, 1)
header_footer(p1, 1, 4)

put(p1, 0, 84, "Column-Aware Extraction of Scientific Documents: A Demonstration Corpus",
    size=16, bold=True, center=True, width=W - 2 * MARGIN)
put(p1, 0, 104, "A. Researcher and B. Author", size=10, center=True, width=W - 2 * MARGIN)
put(p1, 0, 117, "Demo Institute of Document Structure, Example City 00000, Demo Country",
    size=SMALL, italic=True, center=True, width=W - 2 * MARGIN)

# abstract spans full width
ay = 140
put(p1, MARGIN, ay, "Abstract—We present a compact demonstration corpus for evaluating", size=9)
put(p1, MARGIN, ay + 11, "literature-document parsing: multi-column reading order, merged", size=9)
put(p1, MARGIN, ay + 22, "table cells, formula fidelity and scanned-page handling.", size=9)
rule(p1, MARGIN, ay + 32, W - MARGIN)

# ---- LEFT column (emitted SECOND to scramble stream order) ----
ly = 196
def put_h1(page, x, y, text):
    put(page, x, y, text, size=HEAD1, bold=True)
    return y + 18

# ---- RIGHT column content is emitted FIRST (stream scramble) ----
rx = RX
ry = 196
put(p1, rx, ry, "flows into the right column without duplication, the way a", size=BODY)
put(p1, rx, ry + LEAD, "reader follows printed text. Any tool that sorts lines purely", size=BODY)
put(p1, rx, ry + 2 * LEAD, "by vertical position will interleave these two columns and", size=BODY)
put(p1, rx, ry + 3 * LEAD, "produce corrupted sentences.", size=BODY)
ry += 4 * LEAD + 14
ry = put_h1(p1, rx, ry, "2. Methods")
ry = put_h1(p1, rx, ry, "2.1 Layout Model")
put(p1, rx, ry, "The page is partitioned by a vertical gutter into two", size=BODY)
put(p1, rx, ry + LEAD, "independent columns; full-width blocks such as titles and", size=BODY)
put(p1, rx, ry + 2 * LEAD, "the abstract are recognised as spanning elements and are", size=BODY)
put(p1, rx, ry + 3 * LEAD, "kept outside the column flow.", size=BODY)
# display equation (1): xi(a, b) = sum_i a_i b^i + lambda_0 e^{-x^2}
ey = ry + 4 * LEAD + 10
put(p1, rx + 30, ey, "\u03be(\u03b1, \u03b2) = \u03a3", size=BODY)                 # ξ(α, β) = Σ
put(p1, rx + 30 + 62, ey + 3, "i", size=7)                                        # Σ subscript i
put(p1, rx + 30 + 68, ey, "\u03b1", size=BODY)                                    # α
put(p1, rx + 30 + 75, ey + 3, "i", size=7)                                        # α_i
put(p1, rx + 30 + 80, ey, "\u03b2", size=BODY)                                    # β
put(p1, rx + 30 + 87, ey - 3, "i", size=7)                                        # β^i
put(p1, rx + 30 + 94, ey, "+ \u03bb", size=BODY)                                  # + λ
put(p1, rx + 30 + 108, ey + 3, "0", size=7)                                       # λ_0
put(p1, rx + 30 + 114, ey, "e", size=BODY)                                        # e
put(p1, rx + 30 + 121, ey - 3, "\u2212x\u00b2", size=7)                           # ^{-x²}
put(p1, rx, ey, "(1)", size=BODY, right=True, width=COL_W)
ey += LEAD + 6
put(p1, rx, ey, "Here \u03bb\u2080 is the reference rate and x the reduced", size=BODY)
put(p1, rx, ey + LEAD, "coordinate. Equation (1) mixes Greek letters, true", size=BODY)
put(p1, rx, ey + 2 * LEAD, "subscripts, superscripts and a Unicode superscript two.", size=BODY)

# footnote at bottom of right column
rule(p1, rx, H - 60, rx + COL_W)
put(p1, rx, H - 48, "\u2020Both authors contributed equally to this work.", size=SMALL)

# ---- LEFT column emitted after right (scramble) ----
lx = LX
ly = 196
ly = put_h1(p1, lx, ly, "1. Introduction")
put(p1, lx, ly, "Scientific literature arrives overwhelmingly as PDF, a format", size=BODY)
put(p1, lx, ly + LEAD, " optimised for print rather than for machines. Reliable", size=BODY)
put(p1, lx, ly + 2 * LEAD, "extraction of two-column scientific articles therefore", size=BODY)
put(p1, lx, ly + 3 * LEAD, "requires an explicit model of layout, not just character", size=BODY)
put(p1, lx, ly + 4 * LEAD, "dumping. A paragraph that begins in the left column", size=BODY)
put(p1, lx, ly + 5 * LEAD, "continues at the top of the right column, and long", size=BODY)
put(p1, lx, ly + 6 * LEAD, "measure-", size=BODY)
put(p1, lx, ly + 7 * LEAD, "ments must survive de-hyphenation intact. The rest of", size=BODY)
put(p1, lx, ly + 8 * LEAD, "this corpus exercises tables, equations and scanned", size=BODY)
put(p1, lx, ly + 9 * LEAD, "pages so that every stage can be checked.", size=BODY)

# ============================ PAGE 2 =========================================
p2 = new_page(doc, 2)
header_footer(p2, 2, 4)

# Table 1 header block is full width (common for wide tables)
ty = 80
put(p2, 0, ty, "Table 1. Sample measurements across three detectors (part 1 of 2).",
    size=9, bold=False)
ty += 14
# grid: 5 columns
xs = [MARGIN, MARGIN + 90, MARGIN + 200, MARGIN + 320, MARGIN + 430, W - MARGIN]
ys = [ty]
row_h = [18, 18, 18, 18]
for h in row_h:
    ys.append(ys[-1] + h)
# horizontal rules: full width
for y in ys:
    rule(p2, xs[0], y, xs[-1], width=0.9)
# redraw the row-divider at ys[1] ONLY where column 0 is not merged:
# erase nothing; instead we overdraw the full line first, then cover col-0 part
# is unreliable -> draw divider as segments from the start
# (undo the full-width line at ys[1] by drawing white over col 0 is occlusion;
#  instead we accept it and mark the merge via the missing vertical segment)
# vertical rules: all full height EXCEPT xs[2] inside the header row (merged
# header spanning cols 1-2) and the col-0 divider omitted below via segment draw
for x in (xs[0], xs[1], xs[3], xs[4], xs[5]):
    p2.draw_line(fitz.Point(x, ys[0]), fitz.Point(x, ys[-1]), width=0.9)
# xs[2] drawn only below the header row -> header cell spans cols 1-2
p2.draw_line(fitz.Point(xs[2], ys[1]), fitz.Point(xs[2], ys[-1]), width=0.9)
# remove the horizontal divider inside column 0 between rows 1-2 by covering the
# full-width line with paper-coloured rects outside column 0... occlusion again.
# Instead: draw the ys[1] rule as two segments over the white cover we cannot do.
# Final approach: overdraw white rect over xs[0]..xs[1] at ys[1], then redraw the
# same rule for the remaining columns.
p2.draw_rect(fitz.Rect(xs[0] - 1.0, ys[1] - 0.8, xs[1] + 1.0, ys[1] + 0.8),
             color=None, fill=(1, 1, 1), fill_opacity=1)
p2.draw_line(fitz.Point(xs[1], ys[1]), fitz.Point(xs[-1], ys[1]), width=0.9)

def cell(p, x0, x1, ybase, text, size=SMALL + 0.5, center=False):
    if center:
        f = fitz.Font(fontfile=find_fontfile()) if find_fontfile() else fitz.Font("helv")
        tw = f.text_length(text, fontsize=size)
        x = x0 + (x1 - x0 - tw) / 2.0
    else:
        x = x0 + 4
    put(p, x, ybase, text, size=size)

# header row: merged cell spanning cols 1-2
cell(p2, xs[0], xs[1], ys[0] + 12, "Detector", center=True)
cell(p2, xs[1], xs[3], ys[0] + 12, "Response (merged header)", center=True)
cell(p2, xs[3], xs[4], ys[0] + 12, "Gain", center=True)
cell(p2, xs[4], xs[5], ys[0] + 12, "Notes", center=True)
# data rows; rows 1-2 col0 merged vertically
cell(p2, xs[0], xs[1], (ys[1] + ys[2]) / 2 + 3, "Alpha-1", center=True)
cell(p2, xs[1], xs[2], ys[1] + 12, "0.83")
cell(p2, xs[2], xs[3], ys[1] + 12, "0.91")
cell(p2, xs[3], xs[4], ys[1] + 12, "2.1")
cell(p2, xs[4], xs[5], ys[1] + 12, "calibrated")
cell(p2, xs[1], xs[2], ys[2] + 12, "0.87")
cell(p2, xs[2], xs[3], ys[2] + 12, "0.89")
cell(p2, xs[3], xs[4], ys[2] + 12, "2.1")
cell(p2, xs[4], xs[5], ys[2] + 12, "calibrated")
cell(p2, xs[0], xs[1], ys[3] + 12, "Beta-2", center=True)
cell(p2, xs[1], xs[2], ys[3] + 12, "1.02")
cell(p2, xs[2], xs[3], ys[3] + 12, "0.97")
cell(p2, xs[3], xs[4], ys[3] + 12, "3.4")
cell(p2, xs[4], xs[5], ys[3] + 12, "reference")

sy = ys[-1] + 26
put_h1(p2, LX, sy, "2.2 Table Construction")
put(p2, LX, sy + 18, "Table 1 continues on the next page with the same column", size=BODY)
put(p2, LX, sy + 18 + LEAD, "geometry and a repeated header row; a parser must merge", size=BODY)
put(p2, LX, sy + 18 + 2 * LEAD, "the two fragments into one logical table.", size=BODY)
put(p2, RX, sy, "Scanned pages, encrypted files and garbled font encodings", size=BODY)
put(p2, RX, sy + LEAD, "are handled by explicit fallbacks rather than silent failure.", size=BODY)

# ============================ PAGE 3 =========================================
p3 = new_page(doc, 3)
header_footer(p3, 3, 4)

ty = 74
put(p3, 0, ty, "Table 1. Sample measurements across three detectors (part 2 of 2, continued).",
    size=9)
ty += 14
ys3 = [ty]
for h in [18, 18, 18]:
    ys3.append(ys3[-1] + h)
for y in ys3:
    rule(p3, xs[0], y, xs[-1], width=0.9)
for x in xs:
    p3.draw_line(fitz.Point(x, ys3[0]), fitz.Point(x, ys3[-1]), width=0.9)
cell(p3, xs[0], xs[1], ys3[0] + 12, "Detector", center=True)
cell(p3, xs[1], xs[3], ys3[0] + 12, "Response (merged header)", center=True)
cell(p3, xs[3], xs[4], ys3[0] + 12, "Gain", center=True)
cell(p3, xs[4], xs[5], ys3[0] + 12, "Notes", center=True)
cell(p3, xs[0], xs[1], ys3[1] + 12, "Gamma-3", center=True)
cell(p3, xs[1], xs[2], ys3[1] + 12, "0.66")
cell(p3, xs[2], xs[3], ys3[1] + 12, "0.71")
cell(p3, xs[3], xs[4], ys3[1] + 12, "1.8")
cell(p3, xs[4], xs[5], ys3[1] + 12, "low gain")
cell(p3, xs[0], xs[1], ys3[2] + 12, "Delta-4", center=True)
cell(p3, xs[1], xs[2], ys3[2] + 12, "0.79")
cell(p3, xs[2], xs[3], ys3[2] + 12, "0.80")
cell(p3, xs[3], xs[4], ys3[2] + 12, "1.9")
cell(p3, xs[4], xs[5], ys3[2] + 12, "prototype")

ry3 = ys3[-1] + 30
put_h1(p3, LX, ry3, "3. Results")
# a tiny figure occupying right side
fig_x0, fig_y0, fig_x1, fig_y1 = RX + 10, ry3 - 8, RX + COL_W - 10, ry3 + 70
p3.draw_rect(fitz.Rect(fig_x0, fig_y0, fig_x1, fig_y1), width=0.8)
p3.draw_line(fitz.Point(fig_x0 + 10, fig_y1 - 8), fitz.Point(fig_x1 - 10, fig_y0 + 12), width=1.2)
put(p3, RX, ry3 + 84, "Figure 1. Simulated decay curve; the ordinate is dimensionless.", size=9)
put(p3, LX, ry3 + 18, "The measured responses cluster around unity, confirming", size=BODY)
put(p3, LX, ry3 + 18 + LEAD, "that the demonstration corpus behaves like the real", size=BODY)
put(p3, LX, ry3 + 18 + 2 * LEAD, "literature it imitates.", size=BODY)

ry4 = ry3 + 18 + 3 * LEAD + 16
put_h1(p3, LX, ry4, "Appendix A. Derivations")
ey2 = ry4 + 18
put(p3, LX + 20, ey2, "Z = \u2211", size=BODY)                       # Z = ∑
put(p3, LX + 20 + 44, ey2 + 3, "k", size=7)
put(p3, LX + 20 + 50, ey2, "w", size=BODY)
put(p3, LX + 20 + 58, ey2 + 3, "k", size=7)
put(p3, LX + 20 + 64, ey2, "\u03c3", size=BODY)                       # σ
put(p3, LX + 20 + 72, ey2 - 3, "2", size=7)                           # σ²
put(p3, LX, ey2, "(2)", size=BODY, right=True, width=COL_W)
put(p3, LX, ey2 + LEAD + 4, "with weights w\u2096 normalised to one.", size=BODY)

refy = ey2 + 2 * LEAD + 18
put_h1(p3, LX, refy, "References")
put(p3, LX, refy + 16, "[1] R. Smith et al., On the Reading Order of Documents,", size=SMALL + 1)
put(p3, LX, refy + 16 + 11, "J. Irreproducible Parsing 12, 34 (2020).", size=SMALL + 1)
put(p3, LX, refy + 16 + 22, "[2] T. Nguyen and K. Lee, Table Structure Recovery,", size=SMALL + 1)
put(p3, LX, refy + 16 + 33, "Proc. DOCENG 21, 56 (2021).", size=SMALL + 1)

# ============================ PAGE 4 (image-only, "scanned") ================
tmp = fitz.open()
tp = tmp.new_page(width=W, height=H)
if find_fontfile():
    tp.insert_font(fontname=TNR, fontfile=find_fontfile())
put(tp, 0, 100, "4. Scanned Appendix", size=14, center=True, width=W)
put(tp, MARGIN, 150, "This page carries no text layer; every word you can read here", size=BODY)
put(tp, MARGIN, 165, "lives only as pixels and must be recovered by OCR.", size=BODY)
pix = tp.get_pixmap(dpi=200)
p4 = doc.new_page(width=W, height=H)
p4.insert_image(fitz.Rect(0, 0, W, H), pixmap=pix)

out_dir = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "demo"))
os.makedirs(out_dir, exist_ok=True)
pdf_path = os.path.join(out_dir, "demo.pdf")
doc.save(pdf_path, garbage=3, deflate=True)

gt_path = os.path.join(out_dir, "ground_truth.json")
with open(gt_path, "w", encoding="utf-8") as f:
    json.dump({
        "expected_sequence": GT,
        "notes": {
            "hyphenation": "measure- + ments -> measurements",
            "cross_column": "Introduction paragraph flows left->right column on page 1",
            "eq1": "xi(alpha,beta) = sum_i alpha_i beta^i + lambda_0 e^{-x^2}",
            "eq2": "Z = sum_k w_k sigma^2",
            "table_merge": "Table 1 spans pages 2-3 with repeated header and same column geometry",
            "header_footer": "Journal of Demo Physics / Vol. 42 / page numbers must be separated from body",
            "scanned_page": "page 4 is image-only",
        },
    }, f, ensure_ascii=False, indent=2)
print("wrote", pdf_path)
print("wrote", gt_path)
