#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
baseline_naive.py — the "do nothing special" baseline.

Emits the same result.json shape as sci_pdf_parser, but fills it with plain
`page.get_text()` in document order and no structure. Used to quantify the
skill's improvement (see references/evaluation.md).

Usage:  python baseline_naive.py demo/demo.pdf -o demo/naive.json
"""
import argparse
import json
import os
import sys

import fitz


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("pdf")
    ap.add_argument("-o", "--output", default=None)
    args = ap.parse_args(argv)

    doc = fitz.open(args.pdf)
    text = "\n".join(p.get_text() for p in doc)
    result = {
        "case_id": os.path.basename(args.pdf),
        "status": "success",
        "document": {
            "source_file": os.path.basename(args.pdf),
            "page_count": len(doc),
            "title": None,
            "authors": [],
            "abstract": None,
            "sections": [{"level": 0, "number": None, "heading": "(naive full text)",
                          "page": 1, "bbox": [0, 0, 0, 0],
                          "paragraphs": [{"kind": "body", "page": 1,
                                          "bbox": [0, 0, 0, 0], "text": text}],
                          "formulas": []}],
            "tables": [],
            "formulas": [],
            "references": [],
            "captions": [],
            "footnotes": [],
        },
        "evidence": {"scanned_pages": [], "headers_footers_removed": 0,
                     "note": "naive baseline: document-order get_text(), no layout model"},
        "uncertainties": [],
        "warnings": [],
        "provenance": {"parser": "baseline_naive.py", "engine": f"PyMuPDF {fitz.VersionBind}"},
    }
    out = args.output or (os.path.splitext(args.pdf)[0] + ".naive.json")
    with open(out, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    sys.stderr.write(f"[baseline_naive] wrote {out}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
