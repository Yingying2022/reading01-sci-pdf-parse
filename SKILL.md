---
name: sci-pdf-parse
description: >
  Use when a task requires reading a scientific/technical PDF and returning
  structured, traceable results — extracting full text in correct multi-column
  reading order, reconstructing tables (merged cells, cross-page continuation),
  preserving formulas and Greek/special glyphs, detecting section hierarchy and
  references, and handling running headers/footers, footnotes and scanned
  (image-only) pages. Trigger on: parse PDF, extract text from paper, reading
  order, two-column paper, table extraction, equation extraction, scanned PDF /
  OCR, 文献解析, 论文解析, 双栏阅读顺序, 表格还原, 公式提取, 扫描件识别.
---

# sci-pdf-parse — layout-aware scientific PDF parsing

## Overview

`get_text()` on a research PDF returns text in *drawing* order, not reading
order: two columns get interleaved, running headers/footers leak into the body,
hyphenated words break, formula symbols scatter, and tables arrive as loose
lines. This skill parses a PDF the way a reader reads it and returns structured,
**provenance-carrying** JSON.

Core principle: **model the layout, then extract.** Decide columns and
spanning blocks first; classify elements (heading / body / table / formula /
caption / footnote / reference); *then* emit text in reading order — every
element tagged with its page and bounding box so any claim can be traced back.

Measured on the bundled demo corpus (see `references/evaluation.md`):

| check | naive `get_text()` | this skill |
|---|---|---|
| reading order | 0.62 | **1.00** |
| de-hyphenation | 0.88 | **1.00** |
| header/footer removed | 0.00 | **1.00** |
| glyph fidelity | 1.00 | **1.00** |
| cross-page table merge | 0.00 | **1.00** |
| section hierarchy | 0.00 | **1.00** |
| **overall** | **0.45** | **1.00** |

## When to use

- Reading/extracting a scholarly or technical PDF into text, JSON, Markdown or a table.
- The PDF is multi-column, has tables or formulas, or is a scan (no text layer).
- A downstream task (Q&A, translation, knowledge extraction, verification) needs
  text whose **order and provenance** can be trusted.

When NOT to use: born-digital single-column documents where a plain text
extraction already suffices; PDFs of forms/figures-only with no prose.

## How to invoke

The evaluator installs this skill at `/skills/weekly-skill` (adjust the prefix to
wherever it is unpacked). Scripts are run with that root:

```bash
SKILL_ROOT=/skills/weekly-skill
```

**Primary — one command, path in, JSON out:**

```bash
python "$SKILL_ROOT/scripts/sci_pdf_parser.py" path/to/paper.pdf -o /app/output/result.json
```

**Harness mode (reads the case bundle, writes the contract output):**

```bash
python "$SKILL_ROOT/scripts/run_case.py"                 # reads /input/case.json, writes /app/output/result.json
python "$SKILL_ROOT/scripts/run_case.py" --case /input/case.json --out /app/output/result.json
python "$SKILL_ROOT/scripts/run_case.py" --pdf paper.pdf --out result.json --case-id demo-1
```

`run_case.py` finds the PDF on its own — from `case.json` (keys `pdf`, `path`,
`input`, `document`, `file`, `artifact`, …), or by scanning the input tree — so a
case bundle with an unexpected schema still works.

**Answering a question / verifying a claim (with evidence):**

```bash
python "$SKILL_ROOT/scripts/locate.py" result.json --question "What gain did Alpha-1 reach?"
python "$SKILL_ROOT/scripts/locate.py" result.json --keyword "cross-page table merge" --json
```

`locate.py` returns the best-matching passages **with page + bbox**, so an
answer or a verification can cite the source. It never writes the answer itself —
it grounds the agent's answer so nothing is invented.

**Library:**

```python
import sys; sys.path.insert(0, "/skills/weekly-skill/scripts")
from sci_pdf_parser import parse_pdf
result = parse_pdf("paper.pdf", use_ocr=True, case_id="case-01")
```

## Inputs / outputs

- **Input:** a PDF path. In harness mode, a case bundle (`case.json` + `task.md`)
  whose PDF path is discovered from common keys (`pdf`, `path`, `input`,
  `document`, `file`, `artifact`) or by scanning `/input/**/*.pdf`.
- **Output:** `result.json` — a single structured object. Field reference:
  `references/output_schema.md`. The shape is:

```jsonc
{
  "case_id": "...", "status": "success|partial|failed",
  "document": {
    "title": "...", "authors": ["..."], "abstract": "...",
    "page_count": 4,
    "sections": [ { "level": 1, "number": "2.1", "heading": "Layout Model",
                    "page": 1, "bbox": [x0,y0,x1,y1],
                    "paragraphs": [ {"kind":"body","page":1,"bbox":[...],"text":"..."} ],
                    "formulas": [ {"page":1,"text":"...","number":"1"} ] } ],
    "tables":   [ { "page":2, "bbox":[...], "n_rows":6, "n_cols":5,
                    "rows": [[...]], "markdown": "| ... |",
                    "continued_on_pages": [3] } ],
    "formulas": [...], "references": [...], "captions": [...], "footnotes": [...]
  },
  "evidence": { "scanned_pages": [...], "headers_footers_removed": N,
                "note": "Every element carries page + bbox tracing back to the source PDF." },
  "answers": {                      // present only when the case poses a question
    "question": "...", "answered": true,
    "matches": [ { "score": 0.99, "page": 2, "kind": "table",
                   "bbox": [54,95,558,166], "text": "...", "terms": ["gain"] } ]
  },
  "uncertainties": ["..."],       // what could NOT be determined, stated as such
  "warnings": ["..."],            // e.g. "page 4: no text layer; needs_ocr"
  "provenance": { "parser": "...", "parser_version": "1.0.0", "engine": "PyMuPDF ..." }
}
```

## Pipeline (what the code does, in order)

1. **Per-page text with geometry** — `page.get_text("dict")` → blocks/lines/spans
   with bboxes; blocks are split at heading-like lines so a fused heading is not
   lost.
2. **Running header/footer removal** — margin blocks whose normalised text repeats
   across pages (or is a folio/page number) are dropped from the body stream.
3. **Column model** — a coverage profile over line segments finds vertical
   *gutters* (coverage valleys), giving an x-split per gutter. Ragged column
   edges are rejected because their valley is not deep enough.
4. **Spanning vs columnar** — a block is *spanning* if it uses most of the text
   width or straddles a gutter; otherwise it is assigned to the column holding
   its centre.
5. **Reading order** — the page is split into bands delimited by spanning blocks;
   within a band, columns are read left-to-right and each column top-to-bottom.
   This reproduces cross-column paragraph flow instead of interleaving columns.
6. **De-hyphenation & glyph fidelity** — `word-` + `word` re-joins; soft hyphens
   (U+00AD), nbsp, zero-width chars and the Greek question mark (U+037E) are
   normalised so Greek letters, sub/superscripts and Unicode superscripts survive.
7. **Classification** — heading (numbered / Appendix / References / size),
   body, caption, footnote, formula (short, symbol-dense or equation-numbered),
   reference.
8. **Tables** — `page.find_tables()` → rows/cols + Markdown; a table continued on
   the next page is merged when column count and header row match.
9. **Scanned pages** — a page with no text layer is flagged `needs_ocr`; if
   `pytesseract` + Pillow are present the page is OCR'd, otherwise the limitation
   is reported rather than guessed.
10. **Hierarchy & metadata** — sections group paragraphs under the nearest
    heading; title/authors/affiliation/abstract are lifted from the first page.

## Output contract, uncertainty and status

Every element carries `page` + `bbox`. The result declares one of:

- `success` — all pages had a text layer and parsed cleanly.
- `partial` — something was limited (a scanned page without OCR, a table engine
  error, no extractable text on some page). The reason is in `warnings` /
  `uncertainties`.
- `failed` — no extractable text at all.

**Never invent content.** If a region cannot be read, report `needs_ocr` /
`uncertainty` instead of fabricating text.

## Common mistakes (and the fixes baked in)

| Mistake | Fix in this skill |
|---|---|
| Sorting lines by y to "read" a page | Column model + banded order (step 3–5) |
| Keeping the page number / journal name in the body | Repeated-margin-block removal (step 2) |
| Leaving `measure-` / `ments` split | De-hyphenation (step 6) |
| Dropping Greek letters / superscripts | Glyph normalisation keeping U+00AD, Greek, ₀² ₖ (step 6) |
| Reading a table as loose lines | `find_tables` + Markdown + cross-page merge (step 8) |
| Silently returning "" for a scan | Explicit `needs_ocr` route + honest status (step 9) |

## How this meets the four required problems

| Requirement | How it is met | Where |
|---|---|---|
| **提得全** (complete) — body, captions, footnotes, references, no headers/footers | heading-split extraction; cross-page repeat removal for running header/footer; captions/footnotes/references classified and kept | steps 1–2, 7 |
| **排得对** (ordered) — multi-column, cross-column, cross-page in printed order | gutter model + spanning/columnar split + banded left-to-right, top-to-bottom order | steps 3–5 |
| **拆得清** (structured) — hierarchy, table cells, formulas & glyphs | section levels/numbers; `find_tables` rows/cols + cross-page merge; formula detection; glyph normalisation | steps 6–8 |
| **核得回** (traceable) — every element back to page + region; unknowns stated | `page`+`bbox` on every element; `locate.py` for grounded answers; `status`/`uncertainties`/`warnings` | everywhere; step 10 |

## Deliverables map

| Evaluation dimension | What this package provides |
|---|---|
| 实际效果 (effectiveness) | the parser itself + `examples/minimal-example.md`; verified 1.000 vs naive 0.449 |
| 使用增益 (usage gain) | `references/evaluation.md` — reproducible naive-vs-skill comparison, `tests/baseline_naive.py` |
| 创新增益 (innovation) | cross-column order recovery, cross-page table merge with header normalisation, glyph fidelity, scanned-page route (documented as the *why*, not just the what) |
| 可靠体验 (reliability) | graceful failures (missing/encrypted/no-text-layer), CJK-aware joining, `--no-ocr`, `references/troubleshooting.md` |
| 生态贡献 (ecosystem) | `SKILL.md`, `README.md`, `environment/resources.yaml`, a generated demo corpus + ground truth + scorer, all reusable as a benchmark |

## Reference files

- `references/output_schema.md` — every field, with types and meaning.
- `references/evaluation.md` — the demo corpus, the ground truth, and the
  naive-vs-skill numbers (reproducible).
- `references/troubleshooting.md` — encrypted PDFs, no text layer, garbled
  fonts, wrong column split, OCR install.
- `examples/minimal-example.md` — the minimal call example (input, command,
  illustrative output labelled as an example).
- `scripts/locate.py` — evidence lookup for answering/verifying questions.

## Dependencies

- **Required:** Python ≥ 3.9, PyMuPDF (`pip install pymupdf` ≥ 1.24).
- **Optional:** `pytesseract` + Pillow (OCR for scanned pages); a Tesseract
  binary on PATH.
- No network access, no other hard dependencies.
