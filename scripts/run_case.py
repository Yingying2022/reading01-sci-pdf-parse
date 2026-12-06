#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
run_case.py — harness entry point for the sci-pdf-parse skill.

Reads a case bundle (case.json + optional task.md), locates the source PDF,
runs the parser, and writes a result.json that satisfies the output contract.

Robust by design: the exact case.json schema is not assumed. The PDF path is
taken from common keys, from a nested location, or by scanning the input tree.

Usage:
    python run_case.py                     # /input/case.json -> /app/output/result.json
    python run_case.py --case C.json --out R.json
    python run_case.py --pdf P.pdf --case-id demo --out R.json
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from typing import Any, Dict, List, Optional

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sci_pdf_parser import parse_pdf, PARSER_VERSION  # noqa: E402

PDF_KEYS = ("pdf", "pdf_path", "path", "file", "input", "document", "doc",
            "material", "artifact", "source", "src", "url", "pdf_file")
DEFAULT_INPUT_CASE = "/input/case.json"
DEFAULT_OUTPUT = "/app/output/result.json"


def _walk_strings(obj: Any):
    if isinstance(obj, str):
        yield obj
    elif isinstance(obj, dict):
        for v in obj.values():
            yield from _walk_strings(v)
    elif isinstance(obj, (list, tuple)):
        for v in obj:
            yield from _walk_strings(v)


def _looks_like_pdf(s: str) -> bool:
    return s.lower().endswith(".pdf") or (os.path.isfile(s) and s.lower().endswith(".pdf"))


def find_pdf_in_case(case: Dict[str, Any], base: str = ".") -> Optional[str]:
    # 1) explicit common keys
    for k in PDF_KEYS:
        v = case.get(k)
        if isinstance(v, str) and _looks_like_pdf(v):
            p = v if os.path.isabs(v) else os.path.join(base, v)
            if os.path.isfile(p):
                return p
    # 2) any string in the object that ends in .pdf
    for s in _walk_strings(case):
        if s.lower().endswith(".pdf"):
            p = s if os.path.isabs(s) else os.path.join(base, s)
            if os.path.isfile(p):
                return p
    return None


def scan_for_pdf(root: str) -> Optional[str]:
    if not os.path.isdir(root):
        return None
    hits: List[str] = []
    for dirpath, _dirs, files in os.walk(root):
        for f in files:
            if f.lower().endswith(".pdf"):
                hits.append(os.path.join(dirpath, f))
    hits.sort()
    return hits[0] if hits else None


def load_task_text(case_path: str) -> Optional[str]:
    d = os.path.dirname(os.path.abspath(case_path))
    for name in ("task.md", "TASK.md", "task.txt", "README.md"):
        p = os.path.join(d, name)
        if os.path.isfile(p):
            try:
                return open(p, encoding="utf-8", errors="replace").read()
            except Exception:
                return None
    return None


_QUESTION_RE = re.compile(r"[^\n?？]{4,200}[?？]")


def first_question(text: Optional[str]) -> Optional[str]:
    """Pull the first question out of a task description, if it poses one."""
    if not text:
        return None
    m = _QUESTION_RE.search(text)
    return m.group(0).strip() if m else None


def case_question(case: Dict[str, Any], task: Optional[str]) -> Optional[str]:
    for k in ("question", "query", "prompt", "ask", "task", "instruction"):
        v = case.get(k)
        if isinstance(v, str) and v.strip():
            v = v.strip()
            # a short string ending in ? is a question; otherwise keep it as-is
            return v
    return first_question(task)


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Run sci-pdf-parse on a case bundle.")
    ap.add_argument("--case", default=DEFAULT_INPUT_CASE, help="path to case.json")
    ap.add_argument("--out", default=DEFAULT_OUTPUT, help="path to result.json")
    ap.add_argument("--pdf", default=None, help="explicit PDF path (overrides case discovery)")
    ap.add_argument("--case-id", default=None)
    ap.add_argument("--no-ocr", action="store_true")
    ap.add_argument("--dpi", type=int, default=300)
    args = ap.parse_args(argv)

    case: Dict[str, Any] = {}
    case_path = args.case
    if os.path.isfile(case_path):
        try:
            case = json.load(open(case_path, encoding="utf-8"))
        except Exception as exc:
            sys.stderr.write(f"[run_case] could not read {case_path}: {exc}\n")
            case = {}
    base = os.path.dirname(os.path.abspath(case_path)) if os.path.isfile(case_path) else "."

    pdf_path = args.pdf or find_pdf_in_case(case, base)
    if not pdf_path and case_path != DEFAULT_INPUT_CASE:
        pdf_path = scan_for_pdf(base)
    if not pdf_path and os.path.isdir("/input"):
        pdf_path = scan_for_pdf("/input")
    case_id = args.case_id or case.get("case_id") or case.get("id")

    if not pdf_path:
        result = {
            "case_id": case_id,
            "status": "failed",
            "error": "No PDF found in the case bundle or input tree.",
            "searched": {"case": case_path, "base": base},
            "document": None,
            "uncertainties": ["Source PDF could not be located; nothing was parsed."],
            "provenance": {"parser": "run_case.py", "parser_version": PARSER_VERSION},
        }
    else:
        result = parse_pdf(pdf_path, use_ocr=not args.no_ocr, ocr_dpi=args.dpi,
                           case_id=case_id)
        task = load_task_text(case_path) if os.path.isfile(case_path) else None
        if task:
            result.setdefault("case", {})["task_chars"] = len(task)
            # surface a short task echo for traceability (not an answer)
            result["case"]["task_head"] = task.strip().splitlines()[0][:200] if task.strip() else ""

        # Answer any question the case poses, with page+bbox evidence — the
        # challenge's "回答问题，也给出依据". Retrieval only: the caller writes
        # the prose; this grounds it so nothing is invented.
        q = case_question(case, task)
        if q and result.get("document"):
            try:
                from locate import locate as _locate
                ans = _locate(result, q, top=5)
                ans["question"] = q
                result["answers"] = ans
            except Exception as exc:
                result["answers"] = {"question": q, "answered": False,
                                     "note": f"locate unavailable: {exc}"}

    out_dir = os.path.dirname(os.path.abspath(args.out))
    if out_dir and not os.path.isdir(out_dir):
        try:
            os.makedirs(out_dir, exist_ok=True)
        except Exception:
            pass
    try:
        with open(args.out, "w", encoding="utf-8") as f:
            json.dump(result, f, ensure_ascii=False, indent=2)
        sys.stderr.write(f"[run_case] status={result['status']} -> {args.out}\n")
    except Exception as exc:
        sys.stderr.write(f"[run_case] could not write {args.out}: {exc}\n")
        # fall back to CWD so a result is still produced
        fallback = os.path.join(os.getcwd(), "result.json")
        with open(fallback, "w", encoding="utf-8") as f:
            json.dump(result, f, ensure_ascii=False, indent=2)
        sys.stderr.write(f"[run_case] wrote fallback {fallback}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
