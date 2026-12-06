# Minimal call example

> The output below is an **abridged, illustrative example** (marked `EXAMPLE`), not
> the result of any official case. It shows the interface and the shape of the
> output; it is not a submitted answer.

## One input, one call, one output

**Input** — any scientific PDF. (This example uses the bundled demo, which
`tests/make_demo_pdf.py` generates.)

**Call:**

```bash
python scripts/sci_pdf_parser.py demo/demo.pdf -o result.json
```

**Illustrative output** (`result.json`, abridged — `EXAMPLE`):

```jsonc
{
  "case_id": "demo.pdf",
  "status": "partial",
  "document": {
    "source_file": "demo.pdf",
    "page_count": 4,
    "title": "Column-Aware Extraction of Scientific Documents: A Demonstration Corpus",
    "authors": ["A. Researcher", "B. Author"],
    "abstract": "We present a compact demonstration corpus for evaluating …",
    "sections": [
      {
        "level": 1, "number": "1", "heading": "1. Introduction", "page": 1,
        "bbox": [54, 178, 125, 190],
        "paragraphs": [
          { "kind": "body", "page": 1, "bbox": [54, 198, 299, 316],
            "text": "Scientific literature arrives overwhelmingly as PDF … the left column continues at the top of the right column, and long measurements must survive de-hyphenation intact." }
        ],
        "formulas": []
      },
      {
        "level": 2, "number": "2.1", "heading": "2.1 Layout Model", "page": 1,
        "bbox": [316, 260, 402, 272],
        "paragraphs": [
          { "kind": "body", "page": 1, "bbox": [316, 280, 545, 322],
            "text": "The page is partitioned by a vertical gutter into two independent columns …" }
        ],
        "formulas": [ { "page": 1, "text": "ξ(α, β) = Σ i α i β i + λ 0 e −x² (1)", "number": "1" } ]
      }
    ],
    "tables": [
      { "page": 2, "bbox": [54, 95, 558, 166], "n_rows": 6, "n_cols": 5,
        "rows": [["Detector","Response (merged header)","Gain","Notes"],
                 ["Alpha-1","0.83","2.1","calibrated"]],
        "markdown": "| Detector | Response (merged header) | Gain | Notes |\n|---|---|---|---|\n| Alpha-1 | 0.83 | 2.1 | calibrated |",
        "continued_on_pages": [3] }
    ],
    "formulas": [ { "page": 1, "text": "ξ(α, β) = Σ i α i β i + λ 0 e −x² (1)", "number": "1" } ],
    "references": ["[1] R. Smith et al., On the Reading Order of Documents, J. Irreproducible Parsing 12, 34 (2020)."]
  },
  "evidence": { "scanned_pages": [4], "headers_footers_removed": 6,
                "note": "Every element carries page + bbox tracing back to the source PDF." },
  "uncertainties": ["One or more pages have no text layer and OCR tooling was unavailable; their content is reported as needs_ocr rather than guessed."],
  "warnings": ["page 4: no text layer and OCR unavailable (pytesseract/Pillow not installed); marked needs_ocr."],
  "provenance": { "parser": "sci_pdf_parser.py", "parser_version": "1.0.0", "engine": "PyMuPDF 1.27.2.3", "ocr_used": false }
}
```

## Same input, answering a question with evidence

**Call:**

```bash
python scripts/locate.py result.json --question "What gain did Alpha-1 reach?"
```

**Illustrative output** (`EXAMPLE`):

```
query: What gain did Alpha-1 reach?
answered: True

[1] score=0.71 p.2 kind=table section=''
    | Detector | Response (merged header) | Gain | Notes |
    | Alpha-1 | 0.83 | 2.1 | calibrated |

Passages are ranked by term overlap; each carries page + bbox. The caller must
write the answer and cite these; this tool never fabricates content.
```

The correct answer — "Alpha-1's gain is 2.1, from Table 1 on page 2" — is written
by the agent using this evidence, so the number traces back to a page and a cell.
