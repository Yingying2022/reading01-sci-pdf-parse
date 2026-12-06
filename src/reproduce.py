#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
src/reproduce.py — one-command reproduction of the skill's evidence.

Runs the full demo flow and writes:
  execution/results/{demo.pdf, result.json, naive.json, report_skill.json,
                     report_naive.json, compare.json}
  execution/run_log.md

Usage:
  python src/reproduce.py            # from the submission root
"""
from __future__ import annotations

import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RESULTS = os.path.join(ROOT, "execution", "results")
# .md, not .log: the Skill-resource validator accepts text files with known text
# extensions only (a bare .log is rejected as an unsupported resource type).
LOG = os.path.join(ROOT, "execution", "run_log.md")

def run(cmd: list, log) -> int:
    log.write(f"\n$ {' '.join(cmd)}\n")
    log.flush()
    p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    if p.stdout:
        log.write(p.stdout)
    if p.stderr:
        log.write(p.stderr)
    log.flush()
    return p.returncode


def main() -> int:
    os.makedirs(RESULTS, exist_ok=True)
    py = sys.executable
    with open(LOG, "w", encoding="utf-8") as log:
        log.write("sci-pdf-parse :: reproduction\n")
        log.write(f"python: {py}\n")
        try:
            import fitz
            log.write(f"PyMuPDF: {fitz.VersionBind}\n")
        except Exception as exc:
            log.write(f"PyMuPDF: MISSING ({exc})\n")

        steps = [
            [py, "tests/make_demo_pdf.py"],
            [py, "scripts/sci_pdf_parser.py", "demo/demo.pdf", "-o", "execution/results/result.json"],
            [py, "tests/baseline_naive.py", "demo/demo.pdf", "-o", "execution/results/naive.json"],
            [py, "scripts/verify_against_truth.py", "execution/results/result.json",
             "demo/verification_spec.json", "-o", "execution/results/report_skill.json"],
            [py, "scripts/verify_against_truth.py", "execution/results/naive.json",
             "demo/verification_spec.json", "-o", "execution/results/report_naive.json"],
        ]
        codes = []
        for s in steps:
            codes.append(run(s, log))

        # emit the ARM-bundle side-artifacts from this real run
        codes.append(run([py, "src/make_bundle.py"], log))

        # build a compact comparison
        try:
            sk = json.load(open(os.path.join(RESULTS, "report_skill.json"), encoding="utf-8"))
            nv = json.load(open(os.path.join(RESULTS, "report_naive.json"), encoding="utf-8"))
            compare = {
                "overall": {"naive": nv["overall"], "skill": sk["overall"],
                            "delta": round(sk["overall"] - nv["overall"], 3)},
                "checks": {k: {"naive": nv["checks"][k]["score"],
                               "skill": sk["checks"][k]["score"]}
                           for k in sk["checks"]},
            }
            with open(os.path.join(RESULTS, "compare.json"), "w", encoding="utf-8") as f:
                json.dump(compare, f, ensure_ascii=False, indent=2)
            log.write("\n=== comparison ===\n")
            log.write(json.dumps(compare, ensure_ascii=False, indent=2))
        except Exception as exc:
            log.write(f"\n[reproduce] could not build comparison: {exc}\n")

        # render the comparison figure from the freshly built compare.json
        codes.append(run([py, "src/make_figure.py"], log))

        log.write(f"\nexit codes: {codes}\n")
        log.write(f"all steps ok: {all(c == 0 for c in codes)}\n")
    print(f"[reproduce] wrote {LOG} and {RESULTS}")
    return 0 if all(c == 0 for c in codes) else 1


if __name__ == "__main__":
    raise SystemExit(main())
