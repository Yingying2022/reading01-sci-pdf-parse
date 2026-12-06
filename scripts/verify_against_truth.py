#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
verify_against_truth.py — score a parse result against a ground-truth spec.

Checks (each reported as a 0..1 sub-score with explicit evidence):
  1. reading_order     : key strings appear in the expected sequence
  2. dehyphenation     : hyphenation artefacts absent, joined words present
  3. no_header_footer  : running header/footer text not in the body stream
  4. glyph_fidelity    : Greek/sub-superscript/unicode-superscript preserved
  5. table_merge       : a table continued across pages is merged into one
  6. section_hierarchy : expected headings present with correct levels

Usage:
    python verify_against_truth.py RESULT.json GROUND_TRUTH.json [-o REPORT.json]
"""
from __future__ import annotations
import argparse
import json
import re
import sys
from typing import Any, Dict, List


def flatten_text(result: Dict[str, Any]) -> str:
    doc = result.get("document", {})
    parts: List[str] = []
    for s in doc.get("sections", []):
        parts.append(s.get("heading", ""))
        for f in s.get("formulas", []):
            parts.append(f.get("text", ""))
        for p in s.get("paragraphs", []):
            parts.append(p.get("text", ""))
    for f in doc.get("formulas", []):
        parts.append(f.get("text", ""))
    parts.append(doc.get("abstract") or "")
    parts.append(doc.get("title") or "")
    text = "\n".join(parts)
    # normalise non-breaking spaces / soft hyphens so probes match real content
    text = text.replace("\xa0", " ").replace("­", "-")
    text = re.sub(r"[ \t]+", " ", text)
    return text


def check_reading_order(text: str, seq: List[str]) -> Dict[str, Any]:
    pos = 0
    hits, misses = [], []
    for key in seq:
        i = text.find(key, pos)
        if i >= 0:
            hits.append(key)
            pos = i + len(key)
        else:
            # allow the key anywhere (fallback) but then it is out of order
            j = text.find(key)
            if j >= 0:
                misses.append({"key": key, "reason": "found but out of expected order"})
            else:
                misses.append({"key": key, "reason": "not found"})
    score = len(hits) / max(1, len(seq))
    return {"score": round(score, 3), "hits": hits, "issues": misses}


def check_dehyphenation(text: str, probes: Dict[str, Any]) -> Dict[str, Any]:
    must_have = probes.get("joined", [])
    must_not = probes.get("broken", [])
    ok = [w for w in must_have if w in text]
    bad = [w for w in must_not if w in text]
    total = len(must_have) + len(must_not)
    good = len(ok) + (len(must_not) - len(bad))
    score = good / max(1, total)
    return {"score": round(score, 3), "joined_ok": ok, "artifacts_present": bad}


def check_no_header_footer(text: str, probes: Dict[str, Any]) -> Dict[str, Any]:
    forbidden = probes.get("must_not_appear", [])
    present = [t for t in forbidden if t in text]
    score = 1.0 if not present else max(0.0, 1.0 - len(present) / len(forbidden))
    return {"score": round(score, 3), "leaked": present}


def check_glyphs(text: str, probes: Dict[str, Any]) -> Dict[str, Any]:
    want = probes.get("must_appear", [])
    present = [g for g in want if g in text]
    score = len(present) / max(1, len(want))
    return {"score": round(score, 3), "present": present,
            "missing": [g for g in want if g not in text]}


def check_table_merge(result: Dict[str, Any], probes: Dict[str, Any]) -> Dict[str, Any]:
    tables = result.get("document", {}).get("tables", [])
    merged = [t for t in tables if t.get("continued_on_pages")]
    want_merge = probes.get("expect_cross_page_merge", False)
    if not want_merge:
        return {"score": 1.0, "note": "no cross-page merge expected"}
    if merged:
        t = merged[0]
        return {"score": 1.0, "merged_table_page": t.get("page"),
                "continued_on": t.get("continued_on_pages"),
                "rows_after_merge": t.get("n_rows")}
    return {"score": 0.0, "note": "expected a merged cross-page table, found none"}


def check_hierarchy(result: Dict[str, Any], probes: Dict[str, Any]) -> Dict[str, Any]:
    want = probes.get("headings", [])   # [{"text":..., "level":...}, ...]
    got = {s.get("heading", "").strip(): s.get("level") for s in
           result.get("document", {}).get("sections", [])}
    ok, miss = [], []
    for h in want:
        t = h["text"]
        match = next((k for k in got if k == t or k.startswith(t)), None)
        if match and (h.get("level") is None or got[match] == h["level"]):
            ok.append(t)
        else:
            miss.append({"text": t, "expected_level": h.get("level"),
                         "found": match, "found_level": got.get(match) if match else None})
    score = len(ok) / max(1, len(want))
    return {"score": round(score, 3), "ok": ok, "issues": miss}


def verify(result: Dict[str, Any], gt: Dict[str, Any]) -> Dict[str, Any]:
    text = flatten_text(result)
    checks = {
        "reading_order": check_reading_order(text, gt.get("expected_sequence", [])),
        "dehyphenation": check_dehyphenation(text, gt.get("dehyphenation", {})),
        "no_header_footer": check_no_header_footer(text, gt.get("header_footer", {})),
        "glyph_fidelity": check_glyphs(text, gt.get("glyphs", {})),
        "table_merge": check_table_merge(result, gt.get("tables", {})),
        "section_hierarchy": check_hierarchy(result, gt.get("hierarchy", {})),
    }
    weights = gt.get("weights", {k: 1.0 for k in checks})
    total_w = sum(weights.get(k, 1.0) for k in checks)
    total = sum(checks[k]["score"] * weights.get(k, 1.0) for k in checks) / max(1e-9, total_w)
    return {"overall": round(total, 3), "checks": checks,
            "result_status": result.get("status")}


def main(argv=None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")  # Windows consoles default to GBK
    except Exception:
        pass
    ap = argparse.ArgumentParser()
    ap.add_argument("result")
    ap.add_argument("ground_truth")
    ap.add_argument("-o", "--output", default=None)
    args = ap.parse_args(argv)
    result = json.load(open(args.result, encoding="utf-8"))
    gt = json.load(open(args.ground_truth, encoding="utf-8"))
    report = verify(result, gt)
    txt = json.dumps(report, ensure_ascii=False, indent=2)
    if args.output:
        with open(args.output, "w", encoding="utf-8") as f:
            f.write(txt)
    try:
        print(txt)
    except UnicodeEncodeError:
        print(txt.encode("utf-8", "replace").decode("ascii", "replace"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
