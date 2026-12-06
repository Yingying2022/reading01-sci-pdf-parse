sci-pdf-parse :: reproduction
python: C:\Users\A\miniconda3\python.exe
PyMuPDF: 1.27.2.3

$ C:\Users\A\miniconda3\python.exe tests/make_demo_pdf.py
wrote E:\tools\reading\work\submission\demo\demo.pdf
wrote E:\tools\reading\work\submission\demo\ground_truth.json

$ C:\Users\A\miniconda3\python.exe scripts/sci_pdf_parser.py demo/demo.pdf -o execution/results/result.json
Consider using the pymupdf_layout package for a greatly improved page layout analysis.
[sci_pdf_parser] status=partial pages=4 -> execution/results/result.json

$ C:\Users\A\miniconda3\python.exe tests/baseline_naive.py demo/demo.pdf -o execution/results/naive.json
[baseline_naive] wrote execution/results/naive.json

$ C:\Users\A\miniconda3\python.exe scripts/verify_against_truth.py execution/results/result.json demo/verification_spec.json -o execution/results/report_skill.json
{
  "overall": 1.0,
  "checks": {
    "reading_order": {
      "score": 1.0,
      "hits": [
        "Column-Aware Extraction of Scientific Documents",
        "1. Introduction",
        "Scientific literature arrives overwhelmingly as PDF",
        "measurements must survive de-hyphenation intact",
        "flows into the right column without duplication",
        "2. Methods",
        "2.1 Layout Model",
        "vertical gutter into two",
        "2.2 Table Construction",
        "3. Results",
        "Appendix A. Derivations",
        "References",
        "R. Smith et al."
      ],
      "issues": []
    },
    "dehyphenation": {
      "score": 1.0,
      "joined_ok": [
        "measurements",
        "literature-document",
        "two-column",
        "multi-column",
        "full-width"
      ],
      "artifacts_present": []
    },
    "no_header_footer": {
      "score": 1.0,
      "leaked": []
    },
    "glyph_fidelity": {
      "score": 1.0,
      "present": [
        "ξ",
        "α",
        "β",
        "λ",
        "Σ",
        "σ",
        "λ₀",
        "x²",
        "wₖ"
      ],
      "missing": []
    },
    "table_merge": {
      "score": 1.0,
      "merged_table_page": 2,
      "continued_on": [
        3
      ],
      "rows_after_merge": 6
    },
    "section_hierarchy": {
      "score": 1.0,
      "ok": [
        "1. Introduction",
        "2. Methods",
        "2.1 Layout Model",
        "2.2 Table Construction",
        "3. Results",
        "Appendix A. Derivations",
        "References"
      ],
      "issues": []
    }
  },
  "result_status": "partial"
}

$ C:\Users\A\miniconda3\python.exe scripts/verify_against_truth.py execution/results/naive.json demo/verification_spec.json -o execution/results/report_naive.json
{
  "overall": 0.449,
  "checks": {
    "reading_order": {
      "score": 0.615,
      "hits": [
        "Column-Aware Extraction of Scientific Documents",
        "1. Introduction",
        "Scientific literature arrives overwhelmingly as PDF",
        "2.2 Table Construction",
        "3. Results",
        "Appendix A. Derivations",
        "References",
        "R. Smith et al."
      ],
      "issues": [
        {
          "key": "measurements must survive de-hyphenation intact",
          "reason": "not found"
        },
        {
          "key": "flows into the right column without duplication",
          "reason": "found but out of expected order"
        },
        {
          "key": "2. Methods",
          "reason": "found but out of expected order"
        },
        {
          "key": "2.1 Layout Model",
          "reason": "found but out of expected order"
        },
        {
          "key": "vertical gutter into two",
          "reason": "found but out of expected order"
        }
      ]
    },
    "dehyphenation": {
      "score": 0.875,
      "joined_ok": [
        "measurements",
        "literature-document",
        "two-column",
        "multi-column",
        "full-width"
      ],
      "artifacts_present": [
        "measure-\n"
      ]
    },
    "no_header_footer": {
      "score": 0.0,
      "leaked": [
        "Journal of Demo Physics",
        "Vol. 42, No. 3, 2026"
      ]
    },
    "glyph_fidelity": {
      "score": 1.0,
      "present": [
        "ξ",
        "α",
        "β",
        "λ",
        "Σ",
        "σ",
        "λ₀",
        "x²",
        "wₖ"
      ],
      "missing": []
    },
    "table_merge": {
      "score": 0.0,
      "note": "expected a merged cross-page table, found none"
    },
    "section_hierarchy": {
      "score": 0.0,
      "ok": [],
      "issues": [
        {
          "text": "1. Introduction",
          "expected_level": 1,
          "found": null,
          "found_level": null
        },
        {
          "text": "2. Methods",
          "expected_level": 1,
          "found": null,
          "found_level": null
        },
        {
          "text": "2.1 Layout Model",
          "expected_level": 2,
          "found": null,
          "found_level": null
        },
        {
          "text": "2.2 Table Construction",
          "expected_level": 2,
          "found": null,
          "found_level": null
        },
        {
          "text": "3. Results",
          "expected_level": 1,
          "found": null,
          "found_level": null
        },
        {
          "text": "Appendix A. Derivations",
          "expected_level": 1,
          "found": null,
          "found_level": null
        },
        {
          "text": "References",
          "expected_level": 1,
          "found": null,
          "found_level": null
        }
      ]
    }
  },
  "result_status": "success"
}

$ C:\Users\A\miniconda3\python.exe src/make_bundle.py
[make_bundle] wrote trace/trace.jsonl, characterization.json, arm_manifest.json
E:\tools\reading\work\submission\src\make_bundle.py:23: DeprecationWarning: datetime.datetime.utcnow() is deprecated and scheduled for removal in a future version. Use timezone-aware objects to represent datetimes in UTC: datetime.datetime.now(datetime.UTC).
  now = dt.datetime.utcnow()

=== comparison ===
{
  "overall": {
    "naive": 0.449,
    "skill": 1.0,
    "delta": 0.551
  },
  "checks": {
    "reading_order": {
      "naive": 0.615,
      "skill": 1.0
    },
    "dehyphenation": {
      "naive": 0.875,
      "skill": 1.0
    },
    "no_header_footer": {
      "naive": 0.0,
      "skill": 1.0
    },
    "glyph_fidelity": {
      "naive": 1.0,
      "skill": 1.0
    },
    "table_merge": {
      "naive": 0.0,
      "skill": 1.0
    },
    "section_hierarchy": {
      "naive": 0.0,
      "skill": 1.0
    }
  }
}
$ C:\Users\A\miniconda3\python.exe src/make_figure.py
[make_figure] wrote E:\tools\reading\work\submission\execution\results\comparison.svg

exit codes: [0, 0, 0, 0, 0, 0, 0]
all steps ok: True
