# Output schema — `result.json`

Every element carries a **page** (1-based) and **bbox** `[x0, y0, x1, y1]` in PDF
points, so any claim can be traced to the source page and region.

## Top level

| field | type | meaning |
|---|---|---|
| `case_id` | string\|null | echoed from the case bundle, else the file name |
| `status` | `success`\|`partial`\|`failed` | honest run status (see below) |
| `document` | object | the parsed document (see below) |
| `answers` | object\|null | present when the case poses a question — the ranked evidence passages (page + bbox) for answering it; `null`/absent otherwise |
| `evidence` | object | what the parser observed (scanned pages, headers removed, `garbage_ratio`) |
| `uncertainties` | string[] | what could **not** be determined, stated as such |
| `warnings` | string[] | non-fatal issues (missing OCR, table engine error, garbled font) |
| `provenance` | object | parser name/version, engine, OCR usage, `parse_seconds` |
| `error` | string | present only when `status = failed` |

### Status semantics

- `success` — every page had a text layer and parsed cleanly.
- `partial` — at least one limitation: a scanned page without OCR, a table-engine
  error, or a page yielding no text. Details in `warnings`/`uncertainties`.
- `failed` — no extractable text at all (e.g. encrypted, images-only, empty).

## `document`

| field | type | meaning |
|---|---|---|
| `source_file` | string | basename of the input PDF |
| `page_count` | int | number of pages |
| `page_width` | float | page width in points |
| `body_font_size` | float | median body font size (used for heading detection) |
| `title` | string\|null | largest-font block on page 1 |
| `authors` | string[] | author line heuristics on page 1 |
| `affiliations` | string[] | institute/university lines |
| `abstract` | string\|null | block beginning with "Abstract" |
| `sections` | object[] | hierarchical content (below) |
| `tables` | object[] | detected tables (below) |
| `formulas` | object[] | `{page, bbox, text, number}` |
| `references` | string[] | reference entries (after a References heading) |
| `captions` | object[] | `{page, text}` for Figure/Table/Algorithm captions |
| `footnotes` | object[] | `{page, text}` |

### `sections[]`

| field | type | meaning |
|---|---|---|
| `level` | int | 1 for top-level, 2 for `2.1`, 0 for front matter |
| `number` | string\|null | e.g. `"2.1"` parsed from the heading |
| `heading` | string | heading text |
| `page`, `bbox` | int, float[4] | where the heading is |
| `paragraphs` | object[] | `{kind, page, bbox, text}` |
| `formulas` | object[] | `{page, text}` (also mirrored in `document.formulas`) |

`kind` ∈ `body` \| `reference` \| `caption` \| `footnote` \| `ocr`.

### `tables[]`

| field | type | meaning |
|---|---|---|
| `page` | int | page the table starts on |
| `index` | int | table index within the page |
| `bbox` | float[4] | table bounds |
| `n_rows`, `n_cols` | int | grid size |
| `rows` | string[][] | cell text (merged cells appear as empty continuations) |
| `suspected_merges` | object[] | `{row, col, span}` heuristic |
| `markdown` | string | Markdown rendering |
| `html` | string | HTML rendering (`<table>`), same grid |
| `continued_on_pages` | int[] | present when a cross-page table was merged |

## Guarantees and non-guarantees

**Guaranteed**

- Reading order follows the printed columns (no cross-column interleaving).
- Running headers/footers are removed from the body stream.
- End-of-line hyphenation is repaired.
- Greek letters and sub/superscripts are preserved (no silent substitution).
- Scanned pages are reported, not silently emptied.

**Not guaranteed**

- Figures are located by caption only (no image understanding) — by design.
- Perfect reading order for exotic layouts (3+ columns with interleaved
  figures); such cases are noted in `uncertainties`.
- OCR accuracy on low-resolution scans (depends on the Tesseract install).
