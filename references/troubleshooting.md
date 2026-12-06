# Troubleshooting & limits

## Known failure modes and what the parser does

| Symptom | Cause | Behaviour / fix |
|---|---|---|
| `status: failed`, `"no extractable text"` | PDF is a scan, or encrypted | Reports failure with reason. For scans, install OCR (below). For encryption, decrypt first (`qpdf --decrypt`). |
| `warnings: "page N: no text layer and OCR unavailable"` | scanned page, no Tesseract | Page flagged `needs_ocr`; other pages still parsed. `status: partial`. Install OCR to fix. |
| Body text contains "Journal of …" / page numbers | header/footer repeats too little (only 1 page) to be detected | Lower the repeat threshold, or the header is genuinely single-page content — check `evidence.headers_footers_removed`. |
| Columns interleaved | layout is 3+ columns, or a full-width figure splits the page oddly | Parser targets 1–2 columns robustly; 3-column output may need a manual split. Noted in `uncertainties`. |
| Table rows shifted by one column | merged cells read as empty continuations | Check `tables[].suspected_merges`; merged cells appear as `""` after the spanning cell. |
| Greek letters show as `?` or missing | the PDF font has no Unicode mapping | Reported in `glyph_fidelity` terms; the raw glyph may be unrecoverable (a scan would need OCR). |
| Text is boxes / replacement characters (乱码) | font lacks a ToUnicode map | Detected automatically: `evidence.garbage_ratio` rises, a `warnings` entry names it, and `status` becomes `partial`. The affected text is flagged unreliable rather than silently passed on. |
| `find_tables failed: …` | malformed vector grid | Table is skipped with an error entry; body text is unaffected. `status: partial`. |

## Installing OCR (for scanned pages)

```bash
pip install pytesseract Pillow
# plus a Tesseract binary on PATH:
#   Windows : https://github.com/UB-Mannheim/tesseract/wiki
#   Debian  : apt-get install tesseract-ocr
#   macOS   : brew install tesseract
```

Verify: `python -c "import pytesseract; print(pytesseract.get_tesseract_version())"`.

If OCR is absent the parser still runs and honestly marks scanned pages — it
never fabricates their text.

## Tuning

- **OCR resolution** — `--dpi 300` by default; raise to 400 for small print, lower
  for speed.
- **Column split wrong** — the gutter is chosen from a coverage valley. A page
  whose columns are separated by a rule line rather than whitespace may defeat it;
  such a page is treated as single-column (safe: no interleaving, order by y).
- **Disable OCR** — `--no-ocr` to keep runs fast and deterministic.

## What this skill does NOT do

- **Understand figures.** Captions are located; image content is not interpreted
  (by design — the task treats figures as structural elements).
- **Guarantee perfect reading order on exotic layouts.** Two-column and
  spanning-element layouts are handled; complex multi-panel pages are best-effort
  and flagged.
- **Recover unrecoverable glyphs.** A glyph that has no Unicode mapping in the
  font cannot be reconstructed (short of OCR).

## Self-check after a run

1. `status` — is it `success`, and if `partial` do the `warnings` explain why?
2. `evidence.headers_footers_removed` > 0 — did header/footer removal fire?
3. `document.sections` — does the hierarchy look like the paper's?
4. `document.tables[].continued_on_pages` — were cross-page tables merged?
5. Spot-check one paragraph against the PDF page named in its `page`/`bbox`.
