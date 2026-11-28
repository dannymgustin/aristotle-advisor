#!/usr/bin/env python3
"""Check every quotation in the outputs against the sources.

    python -m study.source_fidelity --runs runs/study1

Finds passages of six or more words inside quotation marks in each output
and checks whether each appears in the knowledge base or in the case text.
A quotation found in neither is listed as unmatched: it may be fabricated,
or quoted from a real source the knowledge base does not hold. Each one
needs a human look before it is called a fabrication.

Writes source_fidelity.csv (one row per quotation) and prints a summary
per condition. The spec forbids fabricated quotations, so B should have
none unmatched; A is measured the same way for comparison.
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from collections import Counter
from pathlib import Path

from knowledge_base.loader import load_all
from study.common import quote_in_text

ROOT = Path(__file__).resolve().parent.parent
QUOTE_RE = re.compile(r'["“]([^"“”]{20,600})["”]')


def quotations(text: str):
    return [q.strip() for q in QUOTE_RE.findall(text) if len(q.split()) >= 6]


def classify(quote: str, kb_texts, case_text: str) -> str:
    if any(quote_in_text(quote, t) for t in kb_texts):
        return "knowledge_base"
    if quote_in_text(quote, case_text):
        return "case_text"
    return "unmatched"


def check_runs(run_dir, cases_dir):
    run_dir = Path(run_dir)
    kb_texts = [e.text for e in load_all()]
    rows = []
    for case_dir in sorted(p for p in run_dir.iterdir() if p.is_dir() and p.name not in ("judgments", "human_check")):
        case_path = Path(cases_dir) / f"{case_dir.name}.txt"
        case_text = case_path.read_text(encoding="utf-8") if case_path.exists() else ""
        sources = {"A": case_dir / "A_baseline.txt", "B": case_dir / "B_aristotle.json"}
        for condition, path in sources.items():
            if not path.exists():
                continue
            raw = path.read_text(encoding="utf-8")
            if condition == "B":
                raw = "\n".join(s["body"] for s in json.loads(raw)["sections"])
            for q in quotations(raw):
                rows.append({"case_id": case_dir.name, "condition": condition,
                             "match": classify(q, kb_texts, case_text), "quotation": q})
    with (run_dir / "source_fidelity.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=["case_id", "condition", "match", "quotation"])
        w.writeheader()
        w.writerows(rows)
    return rows


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--runs", required=True)
    parser.add_argument("--cases", default=str(ROOT / "cases_clean"))
    args = parser.parse_args()
    rows = check_runs(args.runs, args.cases)
    for condition in ("A", "B"):
        c = Counter(r["match"] for r in rows if r["condition"] == condition)
        print(f"Condition {condition}: {sum(c.values())} quotations; "
              f"{c['knowledge_base']} from the knowledge base, {c['case_text']} from the case, "
              f"{c['unmatched']} unmatched (check by hand).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
