#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
locate.py — answer a question from a parsed document, with evidence.

The parsing engine (sci_pdf_parser.py) turns a PDF into structured text that
carries page + bbox. This tool uses that structure so an agent can *answer* and
*cite*: given a question or keyword set, it returns the best-matching passages
with their page and bounding box — the "回到原文证据" requirement.

It is deliberately retrieval-based (no model call): the calling agent writes the
final prose; this tool supplies the grounded evidence and refuses to invent any.

Usage:
    python locate.py result.json --question "What accuracy did Alpha-1 reach?"
    python locate.py result.json --keyword "cross-page table merge"
    python locate.py result.json --question "..." --top 5 --json

Output (default human, --json for machine):
    {"query": "...", "matches": [{"score":0.83,"page":2,"kind":"body",
                                  "bbox":[...],"text":"...","terms":[...]}, ...],
     "answered": true, "note": "..."}
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
from typing import Any, Dict, List

STOP = set("""a an the of to in on at for and or is are was were be been being with by as from
that this these those it its into over under between within without about which who whom whose
what when where why how do does did done can could should would may might will shall not no nor
we our you your they their he she his her them us i me my""".split())


def _tokens(text: str) -> List[str]:
    text = text.lower()
    words = re.findall(r"[a-z0-9][a-z0-9\-_.]{1,}", text)
    words = [w for w in words if w not in STOP]
    # CJK: bigrams (no whitespace word boundaries)
    cjk = re.findall(r"[一-鿿]", text)
    for i in range(len(cjk) - 1):
        words.append(cjk[i] + cjk[i + 1])
    return words


def _units(result: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Flatten the parsed document into retrievable units, each with provenance."""
    doc = result.get("document", {}) or {}
    out: List[Dict[str, Any]] = []
    for s in doc.get("sections", []) or []:
        head = s.get("heading", "")
        for p in s.get("paragraphs", []) or []:
            out.append({"text": p.get("text", ""), "page": p.get("page"),
                        "bbox": p.get("bbox"), "kind": p.get("kind", "body"),
                        "section": head})
        for f in s.get("formulas", []) or []:
            out.append({"text": f.get("text", ""), "page": f.get("page"),
                        "bbox": None, "kind": "formula", "section": head})
    for t in doc.get("tables", []) or []:
        md = t.get("markdown") or ""
        if md:
            out.append({"text": md, "page": t.get("page"), "bbox": t.get("bbox"),
                        "kind": "table", "section": t.get("caption", "")})
    for c in doc.get("captions", []) or []:
        out.append({"text": c.get("text", ""), "page": c.get("page"), "bbox": None,
                    "kind": "caption", "section": ""})
    for r in doc.get("references", []) or []:
        out.append({"text": r, "page": None, "bbox": None, "kind": "reference",
                    "section": "References"})
    if doc.get("abstract"):
        out.append({"text": doc["abstract"], "page": 1, "bbox": None,
                    "kind": "abstract", "section": "Abstract"})
    return [u for u in out if u["text"]]


def locate(result: Dict[str, Any], query: str, top: int = 5) -> Dict[str, Any]:
    units = _units(result)
    if not units:
        return {"query": query, "matches": [], "answered": False,
                "note": "no extractable text units in the parse result"}
    q = _tokens(query)
    if not q:
        return {"query": query, "matches": [], "answered": False,
                "note": "empty query after tokenisation"}
    qset = set(q)

    # document frequency for a light IDF
    df: Dict[str, int] = {}
    unit_toks = []
    for u in units:
        toks = _tokens(u["text"])
        unit_toks.append(toks)
        for t in set(toks):
            df[t] = df.get(t, 0) + 1
    N = len(units)

    scored = []
    for u, toks in zip(units, unit_toks):
        if not toks:
            continue
        tf: Dict[str, int] = {}
        for t in toks:
            tf[t] = tf.get(t, 0) + 1
        score = 0.0
        hit_terms = []
        for term in qset:
            if term in tf:
                idf = math.log(1 + N / (1 + df.get(term, 0)))
                score += (1 + math.log(tf[term])) * idf
                hit_terms.append(term)
        if score > 0:
            # normalise by length so long tables don't dominate
            score = score / (1 + math.log(1 + len(toks)))
            scored.append((score, hit_terms, u))
    scored.sort(key=lambda x: -x[0])
    matches = []
    for score, terms, u in scored[:top]:
        matches.append({"score": round(score, 4), "page": u.get("page"),
                        "kind": u.get("kind"), "section": u.get("section"),
                        "bbox": u.get("bbox"),
                        "text": u["text"][:800], "terms": sorted(terms)[:12]})
    return {
        "query": query,
        "answered": bool(matches),
        "matches": matches,
        "note": "Passages are ranked by term overlap; each carries page + bbox. "
                "The caller must write the answer and cite these; this tool never "
                "fabricates content.",
    }


def main(argv=None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    ap = argparse.ArgumentParser(description="Locate evidence for a question in a parse result")
    ap.add_argument("result", help="result.json from sci_pdf_parser.py / run_case.py")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--question", help="a natural-language question")
    g.add_argument("--keyword", help="a keyword phrase")
    ap.add_argument("--top", type=int, default=5)
    ap.add_argument("--json", action="store_true", help="machine-readable output")
    args = ap.parse_args(argv)

    result = json.load(open(args.result, encoding="utf-8"))
    out = locate(result, args.question or args.keyword, top=args.top)
    if args.json:
        txt = json.dumps(out, ensure_ascii=False, indent=2)
    else:
        lines = [f"query: {out['query']}", f"answered: {out['answered']}"]
        for i, m in enumerate(out["matches"], 1):
            loc = f"p.{m['page']}" if m.get("page") else "n/a"
            lines.append(f"\n[{i}] score={m['score']} {loc} kind={m['kind']} "
                         f"section={m['section']!r}")
            lines.append("    " + m["text"].replace("\n", " ")[:300])
        lines.append("\n" + out["note"])
        txt = "\n".join(lines)
    try:
        print(txt)
    except UnicodeEncodeError:
        print(txt.encode("utf-8", "replace").decode("ascii", "replace"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
