# Evaluation — demo corpus and naive-vs-skill numbers

This skill is verified against a **bundled synthetic corpus** whose ground truth
is known exactly, so every claim is reproducible on your machine.

## Bundled demo

The demo corpus is **generated**, not shipped (the package is text-only): step 1
below writes `demo/demo.pdf` from `tests/make_demo_pdf.py`. It has 4 pages and
deliberately contains every hard case:

- full-width title/authors/abstract + **two-column** body with a paragraph that
  flows from the left into the right column;
- **running header/footer** ("Journal of Demo Physics", "Vol. 42", page numbers)
  repeated on every page;
- a **ruled table** with merged cells that **continues across pages 2→3** with a
  repeated header row;
- **display equations** with Greek letters, true sub/superscripts and a Unicode
  superscript two;
- a **footnote**, a **figure caption**, and a **hyphenated line break**;
- a final **image-only page** (no text layer) simulating a scanned page.

Its content stream is written in *scrambled* order (right column emitted before
left, footer before body) — exactly how real LaTeX PDFs behave — so naive
extraction fails visibly.

## Reproduce

```bash
# 1. make the corpus
python tests/make_demo_pdf.py

# 2. parse with the skill
python scripts/sci_pdf_parser.py demo/demo.pdf -o demo/result.json

# 3. build the naive baseline (plain get_text, document order)
python tests/baseline_naive.py demo/demo.pdf -o demo/naive.json

# 4. score both against ground truth
python scripts/verify_against_truth.py demo/result.json demo/verification_spec.json -o demo/report_skill.json
python scripts/verify_against_truth.py demo/naive.json  demo/verification_spec.json -o demo/report_naive.json
```

## Results

| check | weight | naive `get_text()` | sci-pdf-parse |
|---|---|---|---|
| reading_order | 2.0 | 0.62 | **1.00** |
| dehyphenation | 1.5 | 0.88 | **1.00** |
| no_header_footer | 1.0 | 0.00 | **1.00** |
| glyph_fidelity | 1.5 | 1.00 | **1.00** |
| table_merge | 1.5 | 0.00 | **1.00** |
| section_hierarchy | 1.5 | 0.00 | **1.00** |
| **overall** | | **0.45** | **1.00** |

The gap is concentrated exactly where the task says it matters: reading order,
header/footer separation, table structure and hierarchy — the things a naive
character dump cannot recover.

## What each check means

- **reading_order** — a fixed list of key strings must appear in the expected
  sequence; out-of-order or missing keys are penalised.
- **dehyphenation** — joined words must be present (`measurements`) and broken
  artefacts absent (`measure-`).
- **no_header_footer** — running header/footer strings must not appear in the
  body stream.
- **glyph_fidelity** — required Greek/sub/superscript glyphs must survive.
- **table_merge** — a cross-page table must be merged into one object.
- **section_hierarchy** — expected headings must be present with the right level.

## Scope and honesty

This corpus is synthetic and small: it validates *behaviour*, not breadth. It does
not stand in for a real-paper benchmark. Real-world accuracy depends on layout
diversity the demo does not cover — see `troubleshooting.md` for the known limits.
